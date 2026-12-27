"""Exercise the published baseline and exact candidate in a disposable Windows install.

No install path is accepted from the operator. Media, projects, caches, activation
and recovery paths are owned by this test and live under one temporary directory.
"""
import argparse
from io import BytesIO
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile, BadZipFile

from package_check import build, NAME, ROOT
from release_policy import check, digest

BASELINE = "4fe085a817ec561f2ab9da0b65e2d811c45893c4ec7cb6511538386862f0d2d7"


def frozen(path, expected):
    data=path.read_bytes()
    check(digest(data)==expected,"Archive fingerprint mismatch before installation")
    return ZipFile(BytesIO(data))


def hashes(folder):
    return {f.relative_to(folder).as_posix():digest(f.read_bytes()) for f in folder.rglob("*")
            if f.is_file()}


def version(folder):
    return json.loads((folder/"package.json").read_text(encoding="utf-8"))["version"]


def move(root,source,destination):
    check(not source.is_symlink() and source.resolve().is_relative_to(root) and
          destination.resolve().is_relative_to(root) and source.is_dir() and
          not destination.exists() and not destination.is_symlink(), "Unsafe rehearsal destination")
    source.rename(destination)


def validate_output(folder):
    video=folder/"video.mp4"
    raw=subprocess.check_output(["ffprobe","-v","error","-show_streams","-of","json",video],timeout=45)
    streams=json.loads(raw)["streams"]
    check({s["codec_name"] for s in streams}=={"h264","aac"} and
          all(abs(float(s["duration"])-4)<.07 for s in streams),"Invalid rehearsal media")
    process=subprocess.run(["ffmpeg","-nostdin","-hide_banner","-i",video,"-af","volumedetect",
                            "-f","null","-"],check=True,capture_output=True,timeout=45)
    volume=re.search(rb"max_volume:\s*(-?[\d.]+)",process.stderr)
    check(volume and float(volume[1])>-60,"Missing rehearsal audio")
    check("آزمایش" in (folder/"captions.srt").read_text(encoding="utf-8-sig"),"Persian caption lost")
    for name in ("timeline.json","edit.json","checks.json","review.html"):
        check((folder/name).stat().st_size>0,"Incomplete render")


def exercise(root,baseline,products):
    manifest=json.loads((products["skill"].parent/"release-manifest.json").read_text(encoding="utf-8"))
    candidate=products["skill"]
    expected=manifest["archives"][candidate.name]["sha256"]
    active=root/"skills"/NAME
    new=root/"staging"/NAME
    backup=root/"backup"/NAME
    backup.parent.mkdir()
    with frozen(baseline,BASELINE) as z:
        z.extractall(active.parent)
    with frozen(candidate,expected) as z:
        z.extractall(new.parent)
    check(version(active)=="0.1.0" and version(new)==manifest["version"],"Unexpected versions")
    npm=shutil.which("npm.cmd" if os.name=="nt" else "npm")
    check(npm,"npm required")
    env=dict(os.environ,PYTHONUTF8="1",PYTHONDONTWRITEBYTECODE="1",PYTHONNOUSERSITE="1")
    for key in ("PYTHONPATH","PYTHONHOME","VIRTUAL_ENV","NODE_PATH","PYTHONOPTIMIZE","PVE_TEST_SHEET"):
        env.pop(key,None)
    subprocess.run([sys.executable,"-I","-m","venv",root/"venv"],check=True,env=env,timeout=100)
    py=root/"venv"/("Scripts/python.exe" if os.name=="nt" else "bin/python")

    def cli(where,*args,fail=False):
        result=subprocess.run([py,"-B","-X","utf8","scripts/pve.py",*map(str,args)],
                              cwd=where,env=env,capture_output=True,timeout=150)
        if fail:
            check(result.returncode!=0 and b"Traceback" not in result.stderr
                  and b"Persian Video Editor" in result.stderr,"Damaged activation accepted")
        else:
            check(result.returncode==0,result.stderr[-700:].decode("utf8",errors="replace"))
        return result.stdout.decode("utf8").strip()

    for install in (active,new):
        subprocess.run([npm,"ci","--ignore-scripts","--no-audit","--no-fund","--cache",root/"cache"],
                       check=True,cwd=install,env=env,timeout=170)
        cli(install,"doctor")

    # An authentic old project is created by the public binary's CLI, never by
    # constructing an approximation of its JSON or by touching a real workspace.
    source=root/"source.mp4"
    words=root/"words.json"
    old=root/"پروژه قدیمی"
    working=root/"نسخه کاری"
    restored=root/"پروژه بازیابی"
    subprocess.run(["ffmpeg","-nostdin","-v","error","-f","lavfi","-i",
                    "color=c=0x203446:s=360x640:r=30","-f","lavfi","-i",
                    "sine=frequency=440:sample_rate=48000","-t","4","-c:v","libx264","-c:a","aac",
                    source],check=True,timeout=50)
    words.write_text(json.dumps([dict(text=w,start=i*.72+.2,end=i*.72+.8)
                                 for i,w in enumerate("این آزمایش فارسی است.".split())]),encoding="utf8")
    cli(active,"plan",source,old,"--words",words)
    def render(project):
        out=Path(cli(active,"render",project,"--width",360))
        check(out.parent==project/"renders","Render escaped rehearsal project")
        validate_output(out)
        return out
    render(old)
    (active/"local-user-note.txt").write_text("preserve local edits",encoding="utf8")
    installed=hashes(active)
    original=hashes(old)
    raw=digest(source.read_bytes())
    original_input=digest(words.read_bytes())
    shutil.copytree(old,working)
    shutil.copytree(old,backup.parent/"project")
    check(hashes(backup.parent/"project")==original,"Project backup mismatch")
    print("PASS: verified public 0.1.0 install, reference render and project backup",flush=True)

    def verify_old():
        check(version(active)=="0.1.0" and hashes(active)==installed,
              "Old installation changed or lost custom files")
        check(hashes(old)==hashes(backup.parent/"project")==original and
              digest(source.read_bytes())==raw and digest(words.read_bytes())==original_input,
              "Old project or source changed")
        cli(active,"doctor")

    # Deliberately break a duplicate of the staged candidate and recover after
    # activation failure. The known-good candidate and old install stay separate.
    bad=root/"bad"
    shutil.copytree(new,bad)
    (bad/"assets/Vazirmatn-VF.woff2").write_bytes(b"corrupt test font")
    move(root,active,backup)
    move(root,bad,active)
    cli(active,"doctor",fail=True)
    move(root,active,root/"quarantine")
    move(root,backup,active)
    verify_old()
    print("PASS: damaged activation rejected and old installation fully restored",flush=True)

    move(root,active,backup)
    move(root,new,active)
    check(version(active)==manifest["version"] and not (active/"local-user-note.txt").exists(),
          "Candidate was installed by merging folders")
    cli(active,"doctor")
    rendered=render(working)
    check(json.loads((rendered/"checks.json").read_text(encoding="utf8"))["audio"]["track"]==0,
          "Audio migration failed")
    retained=hashes(working)
    check(all(retained.get(k)==v for k,v in original.items()),"Candidate rewrote old files")
    check(hashes(backup)==installed,"Upgrade changed the backup")
    print("PASS: upgrade to",version(active),"and old project render on an independent copy",flush=True)
    move(root,active,root/"retained-candidate")
    move(root,backup,active)
    verify_old()
    shutil.copytree(backup.parent/"project",restored)
    render(restored)
    verify_old()
    check(hashes(working)==retained and version(root/"retained-candidate")==manifest["version"],
          "Rollback lost the newer work")
    print("PASS: rollback to 0.1.0, repeated render and preservation of both project versions",
          len(installed),"installed files and",len(original),"project files",flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True,help="Existing verified release directory")
    parser.add_argument("--baseline",type=Path,required=True,help="Original published skill ZIP")
    args=parser.parse_args()
    out=args.out.resolve()
    check(not out.is_relative_to(ROOT),"Use an external release directory")
    products=build(out,verify_only=True)
    with tempfile.TemporaryDirectory(prefix="pve-rc-") as tmp:
        exercise(Path(tmp).resolve(),args.baseline.resolve(),products)


if __name__=="__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, BadZipFile, subprocess.SubprocessError) as err:
        sys.exit(f"Recovery test failed: {err}")
