"""Source-bound, declarative edit settings. Browser data is never a command or a path."""
import hashlib
import json
import math
from pathlib import Path
import re
import secrets
import unicodedata

from looks import BOOK, resolve
from timeline import FPS, keep_map, norm, require

SCHEMA = "pve-brief/1"
LIMIT = 32768
GOALS = {"explain":"educational", "howto":"workshop", "talk":"minimal"}
DEFAULTS = dict(goal="explain", viewer="general", destination="reel", requested_takeaway="",
                approval="preview", composition="adaptive", speaker_percent=50,
                speaker_position="top", orientation="portrait", notes="", embedded_captions="unknown",
                preserve_pauses=True, sound_effects=True, allow_zoom=True, style="auto",
                captions="synced", duration_policy="preserve", target_seconds=None,
                reference_intent="none", direction="semantic", phrases=[])
OPTIONS = dict(goal=GOALS, viewer=("basic","general","advanced"), destination=("reel","course","web"),
               approval=("preview","auto"), composition=("adaptive","single"),
               embedded_captions=("unknown","present","none"), style=(*BOOK,"auto"),
               captions=("synced","simple","sidecar","none"), duration_policy=("preserve","trim","target"),
               reference_intent=("none","pace","captions","framing"), direction=("semantic","restricted"),
               orientation=("portrait","landscape"))


def decode(raw):
    def unique(pairs):
        record = {}
        for key,value in pairs:
            require(key not in record,"فیلد تکراری در تنظیمات.")
            record[key] = value
        return record
    require(len(raw)<=LIMIT,"حجم تنظیمات بیش از حد مجاز است.")
    try:
        return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique)
    except (UnicodeError,json.JSONDecodeError,RecursionError) as error:
        raise ValueError("پروندهٔ تنظیمات خوانا نیست.") from error


def load(path):
    with Path(path).open("rb") as stream:
        return decode(stream.read(LIMIT+1))


def fingerprint(obj):
    raw = json.dumps(obj,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(",",":"))
    return hashlib.sha256(raw.encode("utf8")).hexdigest()


def text(value,limit):
    require(isinstance(value,str) and len(value)<=limit and not re.search(
            r"[\x00-\x08\x0b-\x1f\ud800-\udfff\u202a-\u202e\u2066-\u2069]",value),
            "متن طولانی یا دارای نویسهٔ نامعتبر است.")
    return value.strip()


def question_key(value):
    # Keep meaningful punctuation, e.g. C and C++, while comparing Persian spelling variants.
    value=unicodedata.normalize("NFC",value).casefold().replace("ي","ی").replace("ى","ی").replace("ك","ک")
    value=re.sub(r"[\u064b-\u065f\u200b-\u200f\ufeff]","",value)
    value=re.sub(r"[۰-۹٠-٩]",lambda m:str(int(m[0])),value)
    return " ".join(value.split())


def validate_questions(rows):
    require(isinstance(rows,list) and len(rows)<=20,"در هر درس حداکثر ۲۰ پرسش بگذارید.")
    result=[]
    used=set()
    for row in rows:
        require(isinstance(row,dict) and set(row)=={"after","prompt","options","answer","correct","incorrect"},
                "فیلدهای پرسش را بررسی کنید.")
        after=text(row["after"],96)
        require(after and after==row["after"] and after not in used,
                "برای هر پرسش یک واژهٔ پایان جداگانه انتخاب کنید.")
        used.add(after)
        options=row["options"]
        require(isinstance(options,list) and 2<=len(options)<=4,"هر پرسش به ۲ تا ۴ گزینه نیاز دارد.")
        options=[text(item,120) for item in options]
        keys=[question_key(item) for item in options]
        require(all(keys) and len(keys)==len(set(keys)),"گزینه‌ها باید متفاوت و غیرخالی باشند.")
        require(type(row["answer"]) is int and 1<=row["answer"]<=len(options),
                "شمارهٔ گزینهٔ درست را از یک تا تعداد گزینه‌ها انتخاب کنید.")
        clean=dict(row,options=options)
        for key in ("prompt","correct","incorrect"):
            clean[key]=text(row[key],240)
            require(question_key(clean[key]),"متن پرسش و بازخورد هر دو پاسخ را بنویسید.")
        result.append(clean)
    return result


def validate(raw):
    require(isinstance(raw,dict) and set(raw)-{"group_panels","panel_ranges","questions"}==set(DEFAULTS),"فیلدهای فرم کامل یا معتبر نیستند.")
    x = dict(raw)
    require(type(x.get("group_panels",False)) is bool and
            (not x.get("group_panels") or x["composition"]=="adaptive"),"نمای پیوسته به قاب دونیمه نیاز دارد.")
    for key,allowed in OPTIONS.items():
        require(isinstance(x[key],str) and x[key] in allowed, "گزینهٔ نامعتبر در "+key)
    if "panel_ranges" in x:
        from panels import validate_ranges
        require(not x.get("group_panels") and x["composition"]=="adaptive","فقط یک روش تنظیم بازه را انتخاب کنید.")
        validate_ranges(x["panel_ranges"],None,x["orientation"])
    if "questions" in x:
        require(x["destination"]=="web","برای پرسش تعاملی، مقصد را روی درس مرورگری بگذارید.")
        x["questions"]=validate_questions(x["questions"])
    for key in ("sound_effects","allow_zoom","preserve_pauses"):
        require(type(x[key]) is bool, "انتخاب نامعتبر در "+key)
    for key,size in (("notes",360),("requested_takeaway",160)):
        x[key]=text(x[key],size)
    if x["composition"]=="adaptive":
        share=x["speaker_percent"]
        require(type(share) is int and 40<=share<=60,"سهم گوینده باید عددی صحیح از ۴۰ تا ۶۰ باشد.")
        sides=("top","bottom") if x["orientation"]=="portrait" else ("top","bottom","left","right")
        require(x["speaker_position"] in sides,"جایگاه گوینده با جهت تصویر هماهنگ نیست.")
    else:
        require(x["speaker_percent"] is None and x["speaker_position"] is None,
                "در نمای کامل، سهم و جایگاه گوینده را خالی بگذارید.")
    target=x["target_seconds"]
    if x["duration_policy"]=="target":
        require(type(target) is int and 0<target<=99999, "مدت دلخواه را به ثانیه وارد کنید.")
    else:
        require(target is None,"مدت دلخواه فقط برای هدف زمانی معتبر است.")
    require((x["duration_policy"]=="preserve")==x["preserve_pauses"],
            "برای کوتاه‌سازی، اجازهٔ حذف سکوت را مشخص کنید یا حفظ زمان را انتخاب کنید.")
    require(isinstance(x["phrases"],list) and len(x["phrases"])<=20, "حداکثر ۲۰ عبارت انتخاب کنید.")
    phrases = [text(p,35) for p in x["phrases"]]
    require(all(norm(p) for p in phrases) and len(set(map(norm,phrases)))==len(phrases),
            "عبارت خالی یا تکراری است.")
    require(bool(phrases)==(x["direction"]=="restricted"),"عبارت‌های دقیق گفتار را برای انتخاب محدود تعیین کنید.")
    x["phrases"]=phrases
    if "panel_ranges" in x or "questions" in x:
        saved=dict(schema=SCHEMA,source_sha256="0"*64,settings=x)
        require(len(json.dumps(saved,ensure_ascii=False,indent=2).replace("\n","\r\n").encode("utf8"))+2<=LIMIT,
                "حجم تنظیمات زیاد است. از تعداد پرسش‌ها یا بازه‌ها کم کنید.")
    return x


def document(settings, digest):
    require(isinstance(digest,str) and re.fullmatch("[0-9a-f]{64}",digest),"شناسهٔ منبع معتبر نیست.")
    return dict(schema=SCHEMA,source_sha256=digest,settings=validate(settings))


def unpack(doc,digest):
    require(isinstance(doc,dict) and set(doc)=={"schema","source_sha256","settings"}
            and doc["schema"]==SCHEMA,"نسخهٔ تنظیمات پشتیبانی نمی‌شود. از فرم همراه مهارت استفاده کنید.")
    require(doc["source_sha256"]==digest,"این تنظیمات برای ویدیوی دیگری ثبت شده‌اند.")
    return document(doc["settings"],digest)["settings"]


def atomic_save(path,obj):
    tmp=path.with_name(".brief-"+secrets.token_hex(12)+".tmp")
    try:
        with tmp.open("x",encoding="utf8") as handle:
            json.dump(obj,handle,ensure_ascii=False,indent=2,allow_nan=False)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def defaults(info, project=None):
    """Use display dimensions for a fresh source and preserve an existing project's layout."""
    w,h=info["width"],info["height"]
    if not project and info.get("rotation",0)%180:
        w,h=h,w
    landscape=w>h if not project else project.get("orientation")=="landscape"
    panel=project.get("composition",{}) if project else {"enabled":True}
    split=panel.get("enabled",False)
    return validate(dict(DEFAULTS,orientation="landscape" if landscape else "portrait",
                         style=project["style"] if project else "auto",
                         composition="adaptive" if split else "single",
                         speaker_position=panel.get("speaker_position","right" if landscape else "top") if split else None,
                         speaker_percent=panel.get("speaker_percent",50) if split else None))


def options(settings):
    x=validate(settings)
    split=x["composition"]=="adaptive"
    style=GOALS[x["goal"]] if x["style"]=="auto" else x["style"]
    return dict(style=style,orientation=x["orientation"],split=split,
                speaker_percent=x["speaker_percent"],speaker_position=x["speaker_position"])


def select_cuts(data,x):
    """Only take source-verified quiet gaps. Existing manual joins are never silently undone."""
    cuts=[dict(c) for c in data["cuts"]]
    for cut in cuts:
        if "quiet_window" in cut:
            cut["start"],cut["end"]=cut["quiet_window"]
    length=data["source"]["duration"]
    for c in cuts:
        if c.get("reason")=="quiet gap":
            c["enabled"]=False
    _,retained,base=keep_map(cuts,data["words"],length)
    policy=x["duration_policy"]
    if policy=="preserve":
        require(base==math.ceil(length*FPS-1e-6),"برش دستی با حفظ زمان اصلی ناسازگار است. ابتدا طرح را بررسی کنید.")
        return cuts
    target=x["target_seconds"]
    if target:
        require(target*FPS<=base,"از مدت گفتار نمی‌توان فراتر رفت. زمان کوتاه‌تری انتخاب کنید.")
    remaining=base-target*FPS if target else base
    manual=[(round(c["start"]*FPS),round(c["end"]*FPS)) for c in cuts if c.get("enabled",True)]
    for c in cuts:
        if not remaining or c.get("reason")!="quiet gap":
            continue
        a,b=math.ceil(c["start"]*FPS),math.floor(c["end"]*FPS)
        if b<=a or any(a<stop and b>start for start,stop in manual):
            continue
        take=min(remaining,b-a)
        start=a+(b-a-take)//2
        c.update(quiet_window=[c["start"],c["end"]],start=start/FPS,end=(start+take)/FPS,enabled=True)
        remaining-=take
    _,after,actual=keep_map(cuts,data["words"],length)
    require([w["id"] for w in after]==[w["id"] for w in retained],
            "برش پیشنهادی شامل گفتار است. زمان واژه‌ها و مکث‌ها را بررسی کنید.")
    if target:
        require(actual==target*FPS,f"حذف سکوت کافی نیست. کوتاه‌ترین زمان امن حدود {math.ceil(actual/FPS)} ثانیه است.")
    return cuts


def apply(data,settings):
    """Create a working copy for this invocation. Never mutate the saved manual timeline."""
    x=validate(settings)
    opts=options(x)
    intent=x["reference_intent"]
    profile=data.get("reference",{})
    require(intent=="none" or profile,"برای این انتخاب ویدیوی مرجع یا پروندهٔ تحلیل آن لازم است.")
    look=resolve(opts["style"],profile if intent=="captions" else {})
    pace=profile["cue_spacing"] if intent=="pace" else BOOK[look["style"]]["spacing"]
    pace*=dict(basic=1.2,general=1.,advanced=.9)[x["viewer"]]
    pace*=dict(reel=1.,course=1.12,web=1.12)[x["destination"]]
    if x["goal"]=="talk":
        pace*=1.3
    initial=data.get("initial_frame") or {k:data[k] for k in ("fit","orientation","layout","caption_position") if k in data}
    data={**data,**initial,"initial_frame":initial}
    settings_changed=data.get("orientation","portrait")!=opts["orientation"]
    result=dict(data,**look,orientation=opts["orientation"],require_direction=True,settings=x,cue_spacing=max(1.,min(30.,round(pace,3))),
                cuts=select_cuts(data,x),composition=dict(enabled=opts["split"]))
    old=data.get("composition",{})
    if "ranges" in old and "panel_ranges" not in data.get("settings",{}):
        require(not x.get("group_panels") and "panel_ranges" not in x,
                "بازه‌های ثابت پروژه را پیش از تغییر از تنظیمات قاب اصلی بررسی کنید.")
        result["composition"]["ranges"]=old["ranges"]
    elif "panel_ranges" in x:
        result["composition"]["ranges"]=x["panel_ranges"]
    elif x.get("group_panels",False):
        result["composition"]["grouped"]=True
    if opts["split"]:
        result["composition"].update(speaker_percent=opts["speaker_percent"],speaker_position=opts["speaker_position"])
    if settings_changed:
        require(not data.get("tracking"),"جهت ویدیوی ردیابی‌شده به طرح تازه نیاز دارد.")
        result.update(fit="contain",layout="classic")
    if intent=="framing":
        ref=data.get("reference_aspect")
        require(ref,"برای قاب‌بندی باید خود ویدیوی مرجع معرفی شود.")
        require(not data.get("tracking"),"ردیابی قبلی با قاب مرجع ناسازگار است.")
        target=16/9 if opts["orientation"]=="landscape" else 9/16
        source=data["source"]
        result["fit"]="crop" if abs(ref/target-1)<.05 and abs(source["width"]/source["height"]/target-1)<.05 else "contain"
    if x["embedded_captions"]=="present" and x["captions"] in ("synced","simple"):
        result.update(caption_position="top",layout="classic")
    if x["captions"] in ("sidecar","none"):
        result["layout"]="classic"
    return result

def triggers(captions,phrases):
    """Match corrected, displayed tokens without crossing cuts or treating input as patterns."""
    if not phrases:
        return {}
    stream=[(norm(token),w["ids"][0],w["segment"]) for line in captions
            for w in line["words"] for token in w["text"].split()]
    matches={}
    for phrase in sorted(phrases,key=len,reverse=True):
        tokens=[norm(t) for t in phrase.split()]
        for i in range(len(stream)-len(tokens)+1):
            segment=stream[i:i+len(tokens)]
            if [r[0] for r in segment]==tokens and segment[0][2]==segment[-1][2]:
                matches.setdefault(segment[0][1],phrase)
    return matches


def audit(plan,x,preview=False):
    """The resolved timeline, rather than a UI checkbox, is the source of execution evidence."""
    opts=options(x)
    cfg=plan["composition"]
    require(plan["style"]==opts["style"] and plan["orientation"]==opts["orientation"]
            and cfg["enabled"]==opts["split"] and (not opts["split"] or
            (cfg["speaker_position"]==opts["speaker_position"] and cfg["speaker_percent"]==opts["speaker_percent"])),
            "سبک یا تنظیم قاب با درخواست ثبت‌شده هم‌خوان نیست.")
    require(plan["caption_mode"]==x["captions"],"شیوهٔ زیرنویس تغییر کرده است.")
    require(x["sound_effects"] or not any(e.get("sound") for e in plan["events"]),"افکت صوتی مجاز نیست.")
    require(x["allow_zoom"] or not any(e["kind"]=="zoom" for e in plan["events"]),"نمای نزدیک مجاز نیست.")
    if not preview and x["target_seconds"]:
        require(plan["frames"]==x["target_seconds"]*FPS,"مدت ویدیو با درخواست ثبت‌شده هم‌خوان نیست.")
    if x["direction"]=="restricted" and not plan.get("preview"):
        hits=triggers(plan["captions"],x["phrases"])
        visuals=[e for e in plan["events"] if e["kind"] not in ("zoom","subject")]
        require(all(e["anchor"] in hits for e in visuals),"تصویر خارج از عبارت‌های انتخابی است.")
        pending=set(x["phrases"])-{hits[e["anchor"]] for e in visuals}
        if pending:
            message="این عبارت‌ها نیاز به بازبینی یا زمان بیشتر دارند — "+"، ".join(sorted(pending))
            require(preview,message)
            if message not in plan["warnings"]:
                plan["warnings"].append(message)
    return dict(style=plan["style"],duration=plan["frames"]/FPS,orientation=plan["orientation"],
                captions=plan["caption_mode"],sound_count=sum(bool(e.get("sound")) for e in plan["events"]),
                zoom_count=sum(e["kind"]=="zoom" for e in plan["events"]),
                panel_count=len(plan["panels"]) if "panels" in plan else sum("panel" in e for e in plan["events"]),
                panel_cues=sum("panel" in e for e in plan["events"]),reference=x["reference_intent"],
                destination=x["destination"],cue_spacing=plan["cue_spacing"])

def current(root,data):
    path=root/"edit-brief.json"
    if not path.exists():
        require("settings" not in data,"تنظیمات این پروژه پیدا نشد. پروندهٔ اصلی را بازیابی کنید.")
        return None
    # The Windows temp directory can use an 8.3 alias even when resolve() expands it.
    require(not path.is_symlink() and path.resolve().parent==root.resolve(),"مسیر تنظیمات نامعتبر است.")
    return unpack(load(path),data["source"]["sha256"])


def check_options(args):
    require(not (getattr(args,"director",None) or getattr(args,"panels",None) or getattr(args,"group_panels",False) or args.orientation or args.style or args.speaker_position or args.speaker_percent is not None
                 or args.split is not None or any(getattr(args,k,None) for k in
                 ("motion","accent","apply_quiet_cuts","auto_cues","layout"))),
            "سبک، صدا، برش و چیدمان را فقط در فرم انتخاب کنید.")


def approval_key(root,data,plan,args):
    from media_tools import file_id
    assets=root/"assets.json"
    flags={name:getattr(args,name,None) for name in ("width","cutout","subject_effect","allow_silent")}
    if args.portrait_model:
        flags["model"]=file_id(args.portrait_model)
    return fingerprint(dict(data=data,timeline=plan,options=flags,
                            assets=file_id(assets) if assets.exists() else None))


def verify_preview(root,name,key,lesson_hash=None):
    from media_tools import file_id
    require(isinstance(name,str) and re.fullmatch(r"[a-z]+-[a-f0-9]{8}",name),"شناسهٔ پیش‌نمایش نامعتبر است.")
    path=root/"preview"/name
    require(path.resolve().parent==root.resolve()/"preview","مسیر پیش‌نمایش نامعتبر است.")
    require((path/"approval.json").is_file(),"این نمونه کامل نیست. پیش‌نمایش کامل را دوباره بسازید.")
    proof=load(path/"approval.json")
    if lesson_hash is not None:
        lesson=path/"lesson.html"
        require(lesson.is_file() and not lesson.is_symlink() and file_id(lesson)==lesson_hash,
                "صفحهٔ پرسش‌ها تغییر کرده است. پیش‌نمایش تازه بسازید.")
    require(isinstance(proof,dict) and proof.get("key")==key and proof.get("video")==file_id(path/"video.mp4"),
            "طرح یا پیش‌نمایش تغییر کرده است. یک نمونهٔ تازه را بررسی کنید.")
