"""Local, explicitly licensed insert files. Verify and stage before composition."""
import json
from pathlib import Path, PureWindowsPath
import re
import shutil
import tempfile

from media_tools import file_id, run
from timeline import FPS, number, require
from vision import window


STILLS = {".png": "png", ".jpg": "mjpeg", ".jpeg": "mjpeg", ".webp": "webp"}


def local_file(root, name):
    rel = PureWindowsPath(name)
    require(not rel.anchor and ":" not in name and ".." not in rel.parts,
            "مسیر تصویر مکمل باید داخل پروژه باشد.")
    key = rel.as_posix()
    path = (root/key).resolve(strict=True)
    require(path.is_relative_to(root) and path.is_file() and
            path.suffix.lower() in (*STILLS, ".mov", ".mp4", ".webm"),
            "فایل مکمل محلی نامعتبر است.")
    return key, path


def inspect(path):
    suffix = path.suffix.lower()
    streams = json.loads(run(["ffprobe","-v","error","-select_streams","V:0",
        "-show_entries","stream=codec_name,duration,width,height","-of","json",str(path)]).stdout)["streams"]
    require(streams and streams[0].get("width") and streams[0].get("height"),
            "تصویر قابل خواندن نیست.")
    stream = streams[0]
    # Count decoded video on the actual output clock. Audio/container duration
    # can outlive a video, especially inside WebM and screen recordings.
    progress = run(["ffmpeg","-v","error","-nostdin","-xerror","-i",str(path),
                    "-map","0:V:0","-vf","setpts=PTS-STARTPTS"+("" if suffix in STILLS else f",fps={FPS}"),
                    "-progress","pipe:1","-f","null","-"]).stdout
    frames = re.findall(rb"(?m)^frame=(\d+)",progress)
    require(frames and int(frames[-1]) > 0, "فایل مکمل بدون قاب است.")
    count = int(frames[-1])
    if suffix in STILLS:
        require(stream["codec_name"] == STILLS[suffix] and count == 1, "یک تصویر ثابت انتخاب کنید.")
        return dict(kind="still",duration=None)
    duration = min(float(stream.get("duration", count/FPS)),count/FPS)
    require(number(duration) and duration > 0, "مدت تصویر مکمل نامعتبر است.")
    return dict(kind="video",duration=duration,frames=count)


def manifest(root):
    path = root/"assets.json"
    require(path.is_file() and path.resolve().parent == root,
            "پیش از خروجی، فایل‌های مکمل و مجوزشان را با فرمان assets ثبت کنید.")
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    require(isinstance(data,dict) and data.get("schema")==1 and isinstance(data.get("files"),dict),
            "ساختار assets.json نامعتبر است.")
    return data


def register(root, names, license_note):
    require((root/"edit.json").is_file(), "پروژهٔ تدوین پیدا نشد.")
    require(license_note.strip(), "شرح مجوز استفاده لازم است.")
    dest = root/"assets.json"
    data = manifest(root) if dest.exists() else dict(schema=1,files={})
    for name in names:
        key, path = local_file(root, name)
        sha = file_id(path)
        old = data["files"].get(key)
        if old is not None:
            require(old.get("sha256")==sha, f"محتوای {key} تغییر کرده است. از نام تازه استفاده کنید.")
            require(old.get("license")==license_note.strip(), f"مجوز {key} قبلاً ثبت شده است.")
            continue
        row = inspect(path)
        require(sha == file_id(path), f"فایل {key} هنگام بررسی تغییر کرد.")
        data["files"][key] = dict(row,sha256=sha,license=license_note.strip())
    with tempfile.TemporaryDirectory(dir=root) as temp:
        draft = Path(temp)/"assets.json"
        draft.write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf8")
        draft.replace(dest)
    return dest


def stage(root, plan, work):
    """Use the exact bytes verified here, even if the original changes mid-render."""
    inserts = [e for e in plan["events"] if e["kind"] in ("focus","inset")]
    plan["assets"] = []
    if not inserts:
        return {}
    files = manifest(root)["files"]
    staged = {}
    for e in inserts:
        key, path = local_file(root,e["file"])
        row = files.get(key)
        require(isinstance(row,dict), f"فایل {key} را با فرمان assets ثبت کنید.")
        require(isinstance(row.get("license"),str) and row["license"].strip(),f"license برای {key} لازم است.")
        if key not in staged:
            copy = work/f"insert-{len(staged)}{path.suffix.lower()}"
            shutil.copyfile(path,copy)
            require(file_id(copy)==row.get("sha256"),f"محتوای {key} تغییر کرده است. sha256 متفاوت است.")
            meta = inspect(copy)
            require(all(row.get(k)==v and type(row.get(k)) is type(v) and k in row
                        for k,v in meta.items()),f"مشخصات یا duration فایل {key} تغییر کرده است.")
            staged[key] = copy
        offset = e.get("offset",0)
        end = e["full_end"] if plan.get("preview") else e["end"]
        start=e.get("full_start",e["start"])
        first, stop = window(dict(e,start=start,end=end))
        length = end-start
        if row["kind"]=="still":
            require(offset==0,"offset برای عکس ثابت قابل استفاده نیست.")
        else:
            require(offset+length<=row["duration"]+1e-6 and
                    round(offset*FPS)+stop-first<=row["frames"],
                    f"ویدیوی مکمل {key} برای بازهٔ درخواستی کوتاه است. زمان یا فایل را اصلاح کنید.")
        plan["assets"].append(dict(file=key,sha256=row["sha256"],license=row["license"],
                                   duration=row["duration"],kind=row["kind"],anchor=e["anchor"],
                                   offset=offset,start=e["start"],end=e["end"]))
    return staged
