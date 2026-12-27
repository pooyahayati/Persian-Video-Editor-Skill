"""Build from Git objects, verify archives and test one fresh install on Windows."""
import argparse
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path, PureWindowsPath
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
from zipfile import BadZipFile, ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
NAME = "persian-video-editor"
SKILL = "skills/"+NAME+"/"
SOURCE_DIR = "Persian-Video-Editor-source"
TRIAL_DIR = "Persian-Video-Trial"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def git(*args):
    return subprocess.check_output(["git",*args],cwd=ROOT)


def snapshot(commit):
    """Read blobs directly, independent of autocrlf and ignored development files."""
    files = {}
    for entry in git("ls-tree","-rz",commit).split(b"\0"):
        if not entry:
            continue
        meta, name = entry.decode("utf8").split("\t",1)
        mode, kind, oid = meta.split()
        path = PureWindowsPath(name)
        check(kind=="blob" and mode in ("100644","100755") and not path.anchor and
              ".." not in path.parts and ":" not in name and "\\" not in name, "Unsafe entry: "+name)
        check(not set(path.parts) & {"node_modules","__pycache__",".venv",".env",".git"} and
              path.suffix.lower() not in (".pyc",".mp4",".mov",".wav",".onnx",".bin",".zip"),
              "Do not ship generated or private content: "+name)
        files[name] = git("cat-file","blob",oid)
    check(len(set(k.casefold() for k in files))==len(files),"Windows filename collision")
    return files


def validate(files):
    def skill(name):
        return files[SKILL+name]
    meta = json.loads(skill("package.json"))
    lock = json.loads(skill("package-lock.json"))
    version = meta["version"]
    header = skill("SKILL.md").decode().split("---\n")
    check(len(header)>=3 and not header[0],"Bad skill header")
    check(meta["name"]==lock["name"]==NAME and f"name: {NAME}" in header[1].splitlines(),
          "Skill name mismatch")
    description = re.search(r"^description: (.+)$",header[1],re.M)
    check(description and 1<=len(description[1])<=1024 and not re.search("[<>]",description[1]),
          "Bad skill description")
    check(re.fullmatch(r"\d+\.\d+\.\d+(?:-[a-zA-Z0-9.-]+)?",version) and
          version==lock["version"]==lock["packages"][""]["version"] and
          f'  version: "{version}"' in header[1].splitlines() and
          meta["dependencies"]==lock["packages"][""]["dependencies"],"Version or lock mismatch")
    check(skill("assets/Vazirmatn-VF.woff2").startswith(b"wOF2") and
          b"$persian-video-editor" in skill("agents/openai.yaml"),"Missing font or invocation")
    for name, body in files.items():
        if not name.endswith(".md"):
            continue
        for href in re.findall(r"\]\(([^)]+)\)",body.decode()):
            link = href.split("#",1)[0]
            if not link or "://" in link:
                continue
            target = posixpath.normpath(posixpath.join(posixpath.dirname(name),link))
            check(target in files and (not name.startswith(SKILL) or target.startswith(SKILL)),
                  f"Broken local link in {name}: {link}")
    return version


def archive(entries):
    data = BytesIO()
    with ZipFile(data,"w") as z:
        for name, body in sorted(entries.items()):
            info = ZipInfo(name)  # fixed timestamp for repeatable builds
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info,body,compress_type=ZIP_DEFLATED,compresslevel=9)
    return data.getvalue()


def verify(path, expected):
    with ZipFile(path) as z:
        check(sorted(z.namelist())==sorted(expected),"Archive file list mismatch")
        for name, body in expected.items():
            check(z.read(name)==body,"Archive content mismatch: "+name)


def trial_files(files, skill):
    """Ship only blank templates and the protocol, never trial results or local projects."""
    base = "tests/field/"
    kit = dict(skill)
    for name in ("START.md","field.py","measure.py"):
        kit[name] = files[base+name]
    for name, recipients in (("master",["master"]),("reference",["reference"]),
                             ("votes",["votes-a","votes-b"]),("novice",["novice-a","novice-b"])):
        path = "templates/"+name+".xlsx"
        kit[path] = files[base+path]
        for copy in recipients:
            kit["trial/forms/"+copy+".xlsx"] = kit[path]
    for name, note in (("media","محل ضبط‌های مجاز با شناسهٔ هر ضبط"),
                       ("projects","محل پروژه‌های محلی و بازبینی خروجی‌ها"),
                       ("records","ثبت خودکار سنجش‌ها، بدون ویرایش دستی")):
        kit["trial/"+name+"/README.txt"] = (note+"\n").encode()
    return {TRIAL_DIR+"/"+name:body for name,body in kit.items()}


def build(out):
    check(not git("status","--porcelain"),"Commit the intended clean source tree before packaging")
    commit = git("rev-parse","HEAD").decode().strip()
    files = snapshot(commit)
    version = validate(files)
    out.mkdir(parents=True,exist_ok=False)
    products = {
        "skill": (f"{NAME}-{version}.zip",
                  {k.removeprefix("skills/"):v for k,v in files.items() if k.startswith(SKILL)}),
        "source": (f"Persian-Video-Editor-{version}-source.zip",
                   {SOURCE_DIR+"/"+k:v for k,v in files.items()})}
    products["trial"] = (f"Persian-Video-Editor-{version}-trial.zip",trial_files(files,products["skill"][1]))
    result = {}
    print("Source",commit,flush=True)
    for route,(name, entries) in products.items():
        path = out/name
        path.write_bytes(archive(entries))
        verify(path,entries)
        result[route] = path
        print("Verified",name,len(entries),hashlib.sha256(path.read_bytes()).hexdigest(),flush=True)
    return result


def install(products, route, target):
    """Each run starts with a new environment and an empty npm cache."""
    # All archives may be unpacked in the same Downloads folder on Windows.
    unpacked = target/"unpacked"
    check(len({n.casefold() for n in (NAME,SOURCE_DIR,TRIAL_DIR)})==3,"Archive roots collide on Windows")
    for path in products.values():
        with ZipFile(path) as z:
            z.extractall(unpacked)
    source = unpacked/SOURCE_DIR
    check({d.name for d in unpacked.iterdir()}=={NAME,SOURCE_DIR,TRIAL_DIR},"Unexpected extraction layout")
    kit = unpacked/TRIAL_DIR
    for file in (unpacked/NAME).rglob("*"):
        if file.is_file():
            other = source/SKILL/file.relative_to(unpacked/NAME)
            check(other.read_bytes()==file.read_bytes()==(kit/file.relative_to(unpacked)).read_bytes(),
                  "Skill contents differ across packages")
    root = source
    if route=="skill":
        root = target/"نصب مستقل"
        shutil.copytree(unpacked/NAME,root/SKILL)
        shutil.copytree(source/"tests",root/"tests")
    skill = root/SKILL
    env = dict(os.environ,PYTHONUTF8="1",PYTHONNOUSERSITE="1",PYTHONDONTWRITEBYTECODE="1")
    for key in ("PYTHONPATH","PYTHONHOME","VIRTUAL_ENV","NODE_PATH","PYTHONOPTIMIZE","PVE_TEST_SHEET"):
        env.pop(key,None)

    def call(*args, cwd=root):
        subprocess.run(list(map(str,args)),check=True,cwd=cwd,env=env,timeout=420)

    call(sys.executable,"-I","-m","venv",target/"venv")
    py = target/"venv"/("Scripts/python.exe" if os.name=="nt" else "bin/python")
    npm = shutil.which("npm.cmd" if os.name=="nt" else "npm")
    check(npm and not (skill/"node_modules").exists() and not (target/"npm").exists(),
          "Need npm and empty installation directories")
    call(npm,"ci","--ignore-scripts","--no-audit","--no-fund","--cache",target/"npm",cwd=skill)
    call(py,"-c","from importlib.util import find_spec; assert not any(map(find_spec,"
         "['numpy','onnxruntime','faster_whisper']))")
    call(py,"scripts/pve.py","doctor",cwd=skill)
    call(py,"-m","unittest","discover","-s","tests","-p","test_*.py")
    blank = subprocess.run([py,"field.py","report","trial"],cwd=kit,env=env,capture_output=True,timeout=60)
    check(blank.returncode==2 and json.loads(blank.stdout)["recordings"]==0 and
          json.loads(blank.stdout)["status"]=="pending","Field kit must start empty and pending")
    call(npm,"ci","--ignore-scripts","--offline","--no-audit","--no-fund","--cache",target/"npm",cwd=kit/NAME)
    call(py,"field.py","practice",target/"practice",cwd=kit)
    print("PASS: standalone beta kit, blank report and practice render",flush=True)
    for test in ("release_061.py","release_070.py","release_beta.py","smoke.py"):
        call(py,"tests/"+test)
    # Only the optional geometric mask fixture needs numpy.
    numpy = next(line for line in (skill/"requirements-vision.txt").read_text().splitlines()
                 if line.startswith("numpy=="))
    call(py,"-m","pip","--disable-pip-version-check","install","--only-binary=:all:","--timeout","60","--no-cache-dir",numpy)
    call(py,"tests/features.py")
    # Only the disposable install is altered. The archives remain untouched.
    (skill/"assets/Vazirmatn-VF.woff2").write_bytes(b"corrupt test font")
    result = subprocess.run([py,"scripts/pve.py","doctor"],cwd=skill,env=env,
                            capture_output=True,timeout=90)
    check(result.returncode!=0 and b"Traceback" not in result.stderr and
          b"Persian Video Editor" in result.stderr,"Corrupt font was not rejected cleanly")
    print("PASS: clean install, all tests and bad font rejection from",route,flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True,help="New directory outside the checkout")
    parser.add_argument("--route",choices=["source","skill"],required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    check(not out.is_relative_to(ROOT),"Save test builds outside the checkout")
    products = build(out)
    with tempfile.TemporaryDirectory(prefix="pve-") as tmp:
        install(products,args.route,Path(tmp))


if __name__=="__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, BadZipFile, subprocess.SubprocessError) as error:
        sys.exit(f"Package verification failed: {error}")
