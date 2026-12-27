"""Persian Video Editor field kit. No remote calls, participant names or uploads."""
import argparse
import importlib.metadata
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from zipfile import BadZipFile

from measure import (HERE, SKILL, VERSION, FORMS, DEV, FINAL, IDS, GOOD, checks, file_id, fingerprint,
                     judge, load_forms, measure, motion_coverage, novice, p95, phone_count, read_book, reference, require)
from media import probe
from pve import read, write


def init(root):
    root.mkdir(parents=True,exist_ok=False)
    for name in ("forms","projects","media","records"):
        (root/name).mkdir()
    for name,template in FORMS.items():
        shutil.copyfile(HERE/"templates"/(template+".xlsx"),root/"forms"/(name+".xlsx"))
    print(root)


def call(*args):
    p = subprocess.run([sys.executable,"-B","-X","utf8",str(SKILL/"scripts/pve.py"),*map(str,args)],
                       capture_output=True,encoding="utf8",errors="replace",timeout=3600)
    require(p.returncode==0,p.stderr[-900:])
    return p.stdout.strip()


def practice(root,phone):
    """Controlled color pattern only. Neither route writes a field record."""
    root.mkdir(parents=True,exist_ok=False)
    texts = ([r[1] for r in read_book(HERE/"templates/master.xlsx")["عبارت‌ها"][1:]] if phone
             else ["گام اول پوشه را باز کن.","با Python 3.12 کار کن.","آزمون نصب تمام شد."])
    length=3*len(texts)
    source=root/"pattern.mp4"
    sound = "anullsrc=r=48000:cl=mono" if phone else "sine=frequency=440:sample_rate=48000"
    subprocess.run(["ffmpeg","-v","error","-nostdin","-f","lavfi","-i",
                    "color=c=0x203446:s=360x640:r=30","-f","lavfi","-i",sound,"-t",str(length),
                    "-c:v","libx264","-c:a","aac",source],check=True,timeout=100)
    words,phrases=[],[]
    for i,text in enumerate(texts):
        ids=[]
        for j,t in enumerate(text.split()):
            step=2.7/len(text.split())
            words.append(dict(w=t,s=i*3+j*step,e=i*3+(j+1)*step))
            ids.append(f"w{len(words)}")
        phrases.append(ids)
    write(root/"words.json",dict(words=words,phrases=phrases))
    options=["--allow-silent"] if phone else []
    output=Path(call("edit",source,root/"example","--words",root/"words.json",
                     "--width",360,"--motion","color","--phone",*options).splitlines()[-1])
    plan=read(output/"timeline.json")
    require([" ".join(w["text"] for w in c["words"]) for c in plan["captions"]]==texts,
            "زیرنویس با متن نمونه مطابق نیست.")
    require(read(output/"checks.json")["phone"]["captions"]==len(texts),"تعداد زیرنویس صحیح نیست.")
    print(output/"video.mp4")


def seal_data(root):
    return {c:file_id(root/"records"/(c+".json")) for c in DEV}


def access(root,code):
    seal=root/"sealed.json"
    if code in FINAL:
        require(seal.is_file() and read(seal)==seal_data(root),
                "چهار ضبط پایانی تا تثبیت نتایج هشت ضبط اول بسته‌اند.")
    else:
        require(not seal.exists(),"مرحلهٔ اول بسته شده است. برای نوبت جدید از پوشهٔ تازه استفاده کنید.")


def original(root,code):
    files=[f for f in (root/"media").iterdir()
           if f.stem==code and f.suffix.lower() in (".mp4",".mov",".webm",".mkv") and f.is_file()]
    require(len(files)==1,f"{code} یک فایل محلی هم‌نام ضبط لازم است.")
    require(files[0].resolve().parent==(root/"media").resolve(),"پیوند به فایل خارج از پوشه مجاز نیست.")
    return files[0]


def model_info(path):
    names=["config.json","model.bin","tokenizer.json","vocabulary.txt","preprocessor_config.json"]
    require(all((path/n).is_file() for n in names[:3]),"پوشهٔ مدل کامل نیست.")
    return dict(model_digest=fingerprint({n:file_id(path/n) for n in names if (path/n).is_file()}),
                recognizer=importlib.metadata.version("faster-whisper"),
                engine=importlib.metadata.version("ctranslate2"),
                hardware=platform.processor() or platform.machine(),compute="CPU int8",
                platform=platform.system(),python=platform.python_version(),version=VERSION)


def plan(args,root):
    code=args.clip
    access(root,code)
    forms=load_forms(root)
    # Verify permissions before opening a recording or loading a model.
    reference(forms,code,90)
    source=original(root,code)
    duration=probe(source)["duration"]
    require(30<=duration<=90,"مدت ضبط باید ۳۰ تا ۹۰ ثانیه باشد.")
    ref=reference(forms,code,duration)
    digest=file_id(source)
    for item in (root/"records").glob("*.baseline.json"):
        require(digest!=read(item)["media"],"ضبط تکراری است.")
    stamp=model_info(args.model)
    options=[]
    if args.audio_track is not None:
        options.extend(["--audio-track",args.audio_track])
    if args.face_model:
        options.extend(["--face-model",args.face_model])
        stamp["face"]=file_id(args.face_model)
    if args.follow:
        options.append("--follow")
    project=root/"projects"/code
    start=time.monotonic()
    call("plan",source,project,"--model",args.model,*options)
    edit=read(project/"edit.json")
    require(edit["source"]["sha256"]==digest,"فایل ضبط در حین اجرا تغییر کرد.")
    baseline=dict(media=digest,reference=fingerprint(ref),duration=duration,environment=stamp,
                  track=edit["audio"]["track"],words=fingerprint(edit["words"]),
                  plan_seconds=round(time.monotonic()-start,3),timing=measure(ref,edit["words"]))
    write(root/"records"/(code+".baseline.json"),baseline)
    print(project/"edit.json")


def automatic(code,timeline):
    choices={}
    for e in timeline["events"]:
        if e.get("origin") in ("director","auto-cues") and e.get("basis"):
            uid=code+"-"+e["anchor"]
            require(uid not in choices,"انتخاب تکراری")
            choices[uid]=dict(at=e["start"],kind=e["kind"])
    return choices


def snapshot_id(folder):
    return fingerprint({name:file_id(folder/name) for name in ("timeline.json","edit.json","checks.json")})


def render(args,root):
    code=args.clip
    access(root,code)
    project=root/"projects"/code
    base=read(root/"records"/(code+".baseline.json"))
    require(not (root/"records"/(code+".json")).exists(),"این خروجی قبلاً ثبت شده است.")
    ref=reference(load_forms(root),code,base["duration"])
    require(fingerprint(ref)==base["reference"],"مرجع پس از اندازه‌گیری تغییر کرده است.")
    edit=read(project/"edit.json")
    require(Path(edit["source"]["path"]).resolve()==original(root,code).resolve() and
            edit["source"]["sha256"]==base["media"] and fingerprint(edit["words"])==base["words"]
            and edit["audio"]["track"]==base["track"],"صدای مبنا یا واژه‌ها تغییر کرده‌اند. از corrections استفاده کنید.")
    require(not edit.get("events"),"در این آزمون، انتخاب‌ها را پیش از ثبت دستی تغییر ندهید.")
    opts=["--reviewed-auto"] if args.reviewed_auto else []
    if args.portrait_model:
        opts.extend(["--portrait-model",args.portrait_model])
    if args.subject_effect:
        opts.extend(["--subject-effect",args.subject_effect])
    start=time.monotonic()
    folder=Path(call("render",project,"--phone","--width",args.width,*opts))
    seconds=round(time.monotonic()-start,3)
    timeline=read(folder/"timeline.json")
    info=read(folder/"checks.json")
    require(not timeline.get("preview") and info["audio"]["track"]==base["track"],
            "پیش‌نمایش یا صدای متفاوت قابل پذیرش نیست.")
    choices=automatic(code,timeline)
    record=dict(base=fingerprint(base),seconds=seconds,choices=choices,output=folder.name,snapshot=snapshot_id(folder),
                sha256=file_id(folder/"video.mp4"),experimental=info["experimental"],
                warnings=len(info["warnings"]),phone_flags=len(info["phone"]["flags"]))
    if args.portrait_model:
        record["portrait"]=file_id(args.portrait_model)
    write(root/"records"/(code+".json"),record)
    print(folder/"video.mp4")


def validate_record(root,forms,code):
    base=read(root/"records"/(code+".baseline.json"))
    item=read(root/"records"/(code+".json"))
    require(item["base"]==fingerprint(base) and base["environment"]["version"]==VERSION,
            "مبنای آزمایش یا نسخه تغییر کرده است.")
    ref=reference(forms,code,base["duration"])
    require(fingerprint(ref)==base["reference"],"مرجع تغییر کرده است.")
    require(file_id(original(root,code))==base["media"],"ضبط اصلی تغییر کرده است.")
    folder=root/"projects"/code/"renders"
    require((folder/item["output"]).resolve().parent==folder.resolve(),"پوشهٔ خروجی نادرست است.")
    require(file_id(folder/item["output"]/"video.mp4")==item["sha256"],"خروجی تغییر کرده است.")
    snapshot=folder/item["output"]
    require(item["snapshot"]==snapshot_id(snapshot),"خروجی ثبت‌شده تغییر کرده است.")
    words=read(snapshot/"edit.json")["words"]
    timeline=read(snapshot/"timeline.json")
    require(fingerprint(words)==base["words"] and measure(ref,words)==base["timing"]
            and not timeline.get("preview") and item["choices"]==automatic(code,timeline),
            "متن، اندازه‌گیری یا انتخاب‌ها با خروجی تطبیق ندارد.")
    return base,item,ref


def assess(root,forms,final=False):
    """Report each failure. Never treat missing data as a zero error."""
    problems=[]
    clips={}
    people=set()
    seen=set()
    edges=[]
    cues={}
    if final:
        access(root,"E04")
    for code in IDS if final else DEV:
        details=clips[code]={}
        try:
            base,item,ref=validate_record(root,forms,code)
            require(base["media"] not in seen and 30<=base["duration"]<=90,"ضبط تکراری یا خارج از محدوده است.")
            seen.add(base["media"])
            people.add(ref["speaker"])
            timing=base["timing"]
            values=timing["errors_ms"]
            edges.extend(values)
            details.update(duration=base["duration"],p95_ms=p95(values),measured=len(values),
                           missing=len(timing["unmatched"]),word_errors=timing["word_edits"],
                           word_error_rate=timing["word_error_rate"],plan_seconds=base["plan_seconds"],
                           render_seconds=item["seconds"],environment=base["environment"],
                           track=base["track"],warnings=item["warnings"],phone_flags=item["phone_flags"],
                           experimental=item["experimental"],portrait=item.get("portrait"))
            cues.update(item["choices"])
            if len(values)<20 or timing["unmatched"] or p95(values)>150:
                problems.append(code+" مرز نامطابق، ناکافی یا خطای زمانی زیاد")
            motion=any(f in item["experimental"] for f in ("follow","subject"))
            details.update(checks(forms,code,motion))
        except FileNotFoundError:
            problems.append(code+" ضبط یا خروجی ثبت نشده است")
        except ValueError as err:
            # Do not echo arbitrary strings or private input paths in public summaries.
            note=str(err) if str(err).startswith(("ثبت ","مکث ","بازبین ","شماره ","نوع ","مرز ","ترتیب ",
                      "خطاها ","معنی ","بازبینی ","تطابق ","سوژه ","مبنای ","مرجع ","ضبط ","خروجی ","متن، ")) else "ورودی نامعتبر"
            problems.append(code+" "+note)
        except (TypeError,KeyError,IndexError):
            problems.append(code+" پرونده، مرجع یا بازبینی ناقص یا مردود است")
    result=dict(version=VERSION,phase="final" if final else "development",clips=clips,recordings=len(seen),
                speakers=len(people),boundaries=len(edges),p95_ms=p95(edges),automatic=cues,issues=problems)
    if not final:
        result["status"]="pending"
        return result
    if len(people)<4 or len(seen)!=12 or len(edges)<240 or p95(edges)>150:
        problems.append("پوشش ضبط، گوینده، مرزها یا صدک خطا کافی نیست.")
    result["motion_cases"]=motion_coverage(forms)
    if not all(result["motion_cases"].values()):
        problems.append("پوشش وضعیت‌های سوژه، حرکت و تخته ناقص است.")
    for key,fn in [("novices",lambda:novice(forms)),("ratings",lambda:judge(forms,set(cues))),
                   ("phone_examples",lambda:phone_count(forms))]:
        try:
            result[key]=fn()
        except (ValueError,TypeError,IndexError):
            problems.append(key+" فرم‌ها ناقص یا مردودند")
    if result.get("phone_examples",0)<30:
        problems.append("کمتر از ۳۰ عبارت روی گوشی بررسی شده است.")
    if not result.get("ratings",{}).get("passed"):
        problems.append("حداقل ۳۰ انتخاب، ۸۰ درصد مفید و صفر رأی گمراه‌کننده لازم است.")
    result["status"]="needs-review" if problems else "field-criteria-met"
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    subs=parser.add_subparsers(dest="action",required=True)
    for name in ("init","practice","phone","plan","render","seal","report"):
        cmd=subs.add_parser(name)
        cmd.add_argument("directory",type=Path)
        if name in ("plan","render"):
            cmd.add_argument("clip",choices=IDS)
        if name=="plan":
            cmd.add_argument("--model",type=Path,required=True)
            cmd.add_argument("--audio-track",type=int)
            cmd.add_argument("--follow",action="store_true")
            cmd.add_argument("--face-model",type=Path)
        if name=="render":
            cmd.add_argument("--width",type=int,choices=[360,540,720,1080],default=1080)
            cmd.add_argument("--reviewed-auto",action="store_true")
            cmd.add_argument("--portrait-model",type=Path)
            cmd.add_argument("--subject-effect")
        if name=="report":
            cmd.add_argument("--final",action="store_true")
            cmd.add_argument("--output",type=Path)
    args=parser.parse_args()
    root=args.directory.resolve()
    if args.action=="init":
        init(root)
    elif args.action in ("practice","phone"):
        practice(root,args.action=="phone")
    elif args.action=="plan":
        plan(args,root)
    elif args.action=="render":
        render(args,root)
    elif args.action=="seal":
        forms=load_forms(root)
        for code in DEV:
            validate_record(root,forms,code)
        write(root/"sealed.json",seal_data(root))
        print("نتایج هشت ضبط اولیه تثبیت شد.")
    else:
        report=assess(root,load_forms(root),args.final)
        if args.output:
            write(args.output,report)
        print(json.dumps(report,indent=2,ensure_ascii=False,allow_nan=False))
        return 0 if report["status"]=="field-criteria-met" else 2
    return 0


if __name__=="__main__":
    sys.stdout.reconfigure(encoding="utf8")
    sys.stderr.reconfigure(encoding="utf8")
    try:
        sys.exit(main())
    except (ValueError,OSError,KeyError,TypeError,IndexError,ET.ParseError,BadZipFile,
            subprocess.SubprocessError,importlib.metadata.PackageNotFoundError) as err:
        sys.exit(f"آزمون میدانی اجرا نشد. {err}")
