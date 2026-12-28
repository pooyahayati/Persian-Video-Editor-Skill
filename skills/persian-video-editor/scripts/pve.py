"""Persian Video Editor. All media stays in the caller's project directory."""
import argparse
import hashlib
import html
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import uuid

import brief
import lesson
from excerpt import around, preview
from direction import direct_project, legacy_cues, resolve_project
from looks import BOOK, MOTIONS, checked_profile, color, resolve
from media import (HERE, SILENCE_DB, analyze_reference, choose_audio, extract, file_id,
                   inspect_video, peak_db, probe, recognize, render, run)
from timing import compare, quiet_intervals, refine
from vision import face_profile
from timeline import FPS, STYLES, composition, SUBJECT_FX, number, require, speech_review, srt, suggest, transcript


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path, data):
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")


def framing_options(parser):
    parser.add_argument("--orientation", choices=["portrait","landscape"])
    parser.add_argument("--split",action=argparse.BooleanOptionalAction,default=None,
                        help="Split the frame during educational graphics only")
    parser.add_argument("--speaker-percent",type=int,metavar="40..60")
    parser.add_argument("--speaker-position",choices=["top","bottom","left","right"])
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--panels",type=Path,help="JSON array of word-anchored teaching intervals")
    mode.add_argument("--group-panels",action="store_true",help="Keep nearby teaching cues in one split view")


def apply_framing(data,args):
    result = dict(data)
    if args.orientation:
        if data.get("orientation","portrait") != args.orientation:
            require(not data.get("tracking"),"Make a fresh plan when changing tracked footage to landscape")
            result.update(fit="contain",layout="classic")
        result["orientation"]=args.orientation
    settings = dict(data.get("composition",{}))
    if args.orientation and args.orientation!=data.get("orientation","portrait"):
        settings.pop("speaker_position",None)
    if args.split is not None:
        settings["enabled"]=args.split
    if getattr(args,"panels",None) or getattr(args,"group_panels",False):
        require(args.split is not False,"Panel options conflict with --no-split")
        settings["enabled"]=True
        if args.panels:
            settings.pop("grouped",None)
            settings["ranges"]=read(args.panels)
        else:
            settings.pop("ranges",None)
            settings["grouped"]=True
    if args.speaker_position or args.speaker_percent is not None:
        require(args.split is not False,"Speaker settings conflict with --no-split")
        settings["enabled"]=True
        if args.speaker_position:
            settings["speaker_position"]=args.speaker_position
        if args.speaker_percent is not None:
            settings["speaker_percent"]=args.speaker_percent
    result["composition"]=settings
    result["orientation"],result["composition"]=composition(result)
    return result


def prepare(args):
    folder, source = args.project.resolve(), args.video.resolve(strict=True)
    settings=getattr(args,"settings",None)
    if settings:
        args=argparse.Namespace(**{**vars(args),**brief.options(settings)})
        args.director=args.director or ("auto" if args.reviewed else "suggest")
    elif not args.style:
        args.style=STYLES[0]
    require(source.is_file(), "Expected an input video")
    require(not folder.exists(), "Use a new project directory. Reuse an existing one with render.")
    require(not args.dialogue or args.model, "--dialogue requires --model for local alignment")
    require(not (args.auto_cues and args.director), "Choose --director or --auto-cues")
    require(not args.follow or args.face_model, "--follow requires --face-model")
    require(not args.reviewed or args.words or args.dialogue, "--reviewed requires --words or checked --dialogue")
    geometry = apply_framing({},args)
    landscape = geometry["orientation"]=="landscape"
    require(not landscape or not (args.face_model or args.follow or args.layout=="lower"),
            "Landscape uses stable framing. Omit portrait tracking and lower layout.")
    profile = (analyze_reference(args.reference) if args.reference else
               checked_profile(read(args.profile)) if args.profile else {})
    look = resolve(args.style, {} if settings else profile, args.motion, args.accent)
    style = look["style"]
    info = probe(source)
    audio = choose_audio(source, info, args.audio_track)
    info["audio_seconds"] = audio["duration"]
    if audio["peak_db"] <= SILENCE_DB:
        require(args.words, "سکوت در مسیر انتخابی. پیش از رونویسی --audio-track را بررسی کنید.")
        print("هشدار: سکوت در صدای ورودی. خروجی عادی متوقف خواهد شد.", file=sys.stderr)
    with tempfile.TemporaryDirectory() as d:
        wav = Path(d) / "audio.wav"
        silence = extract(source, wav, audio["track"])
        if args.words:
            raw = read(args.words)
            phrases = raw.get("phrases") if isinstance(raw, dict) else None
        else:
            raw, issues, phrases = recognize(wav, args.model, read(args.dialogue) if args.dialogue else None)
        words = transcript(raw, info["duration"])
        if getattr(args,"initial_words",None) is not None:
            require(words==args.initial_words,"متن یا زمان واژه‌ها تغییر کرد. صفحه را دوباره باز کنید.")
        updates = refine(words, list(quiet_intervals(wav))) if args.snap_pauses else []
    if info["rotation"] % 180:
        info["width"], info["height"] = info["height"], info["width"]
    cuts, flags, events = suggest(words, silence, style)
    if not args.apply_quiet_cuts:
        for cut in cuts:
            cut["enabled"] = False
    origin = "supplied" if args.words else "aligned" if args.dialogue else "model"
    if origin == "model":
        uncertain, events = speech_review(raw, words, events)
        flags.extend(issues + uncertain)
    framing = {}
    if args.face_model:
        framing = face_profile(source, info, args.face_model, run, args.follow)
    tracking = framing.pop("tracking", [])
    fit = framing.get("fit", "contain" if info["width"]/info["height"] > .72 else "crop")
    if landscape:
        fit = "contain" if abs(info["width"]/info["height"]-16/9) > .02 else "crop"
    lower = fit == "crop" and framing.get("face_bounds", [0,0,0,1])[3] <= .51
    # Supplied timestamps and checked wording are not approval of a visual claim.
    # Raw recognition candidates have already been moved into speech_review.
    flags.extend(dict(reason="verify number, unit and context", anchor=e["anchor"], proposal=e)
                 for e in events)
    events = []
    data = dict(schema=1, audio=audio, source={**info, "path": str(source), "sha256": file_id(source)},
                **look, fit=fit, focus_x=framing.get("focus_x", .5), framing=framing, tracking=tracking,
                caption_position="bottom", layout=args.layout or ("lower" if lower else "classic"),
                reference=profile, transcript_source=origin, cuts=cuts, corrections=[],
                timing_adjustments=updates, review=flags, words=words, phrases=phrases, events=events)
    data.update(orientation=geometry["orientation"],composition=geometry["composition"],
                transcript_reviewed=args.reviewed,
                require_direction=bool(args.director or geometry["composition"]["enabled"]))
    if args.reference:
        reference=probe(args.reference,require_audio=False)
        w,h=reference["width"],reference["height"]
        data["reference_aspect"]=h/w if reference["rotation"]%180 else w/h
    if settings:
        require(args.source_key==data["source"]["sha256"],"فایل ورودی عوض شده است. فرم را دوباره باز کنید.")
        data=brief.apply(data,settings)
    if args.auto_cues:
        data = legacy_cues(data)
        ideas = data["ideas"]
    else:
        data = direct_project(dict(data,ideas=[]),args.director or "suggest")
    data["experimental"] = [flag for flag in (
        "asr" if args.model else None, "alignment" if args.dialogue else None,
        "auto-cues" if args.auto_cues or args.director=="auto" else None,
        "framing" if args.face_model else None, "follow" if args.follow else None,
        "pause-snap" if args.snap_pauses else None, "quiet-cuts" if args.apply_quiet_cuts else None,
        "reference" if args.reference or args.profile else None) if flag]
    data, planned = resolve_project(data)
    lesson.schedule(settings,planned)
    if args.follow:
        print("Follow:", framing["follow_status"])
    folder.mkdir(parents=True)
    write(folder/"edit.json", data)
    if settings:
        write(folder/"edit-brief.json",brief.document(settings,args.source_key))
    if not args.auto_cues:
        print(f"{folder/'edit.json'} | {len(words)} words, {len(data['events'])} selected cues, "
              f"{len(data['review_queue'])} review items")
        return
    held = sum(x["needs_review"] for x in ideas)
    print(f"{folder/'edit.json'} | {len(words)} words, {len(cuts)} quiet gaps, "
          f"{len(data['review'])} transcript flags, {len(ideas)} cue ideas ({held} sensitive)")


def direct_text(args):
    """Plan a transcript or redraft a project. No media access or in-place writes."""
    raw = read(args.input)
    if isinstance(raw, dict) and "source" in raw:
        data = raw
    else:
        require(number(args.duration) and args.duration > 0, "Provide --duration in seconds")
        data = dict(schema=1, source=dict(duration=args.duration),
                    words=transcript(raw, args.duration), style="educational", events=[], cuts=[],
                    transcript_source="unverified")
    data = apply_framing(data,args)
    if args.reviewed:
        data["transcript_reviewed"] = True
    data["require_direction"] = True
    if args.profile or args.style:
        profile = checked_profile(read(args.profile)) if args.profile else data.get("reference", {})
        data.update(resolve(args.style or data["style"], profile), reference=profile)
    if args.visuals:
        data["visuals"] = read(args.visuals)
    result = direct_project(data, args.mode)
    if args.output:
        write(args.output, result)
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))


def review_page(plan):
    links = []
    for g in plan["captions"]:
        line = html.escape(" ".join(w["text"] for w in g["words"]))
        links.append(f'<button data-t="{g["start"]}" data-end="{g["end"]}"><bdi>{g["start"]:.2f}</bdi> <bdi dir="auto">{line}</bdi></button>')
    columns = "minmax(240px,62%)" if plan.get("orientation")=="landscape" else "minmax(240px,36%)"
    return """<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>بازبینی تدوین فارسی</title><style>
body{background:#10232b;color:#f5fbfb;font:17px/2 Tahoma,sans-serif;margin:3vw auto;width:min(94%,950px)}
main{display:grid;grid-template-columns: """ + columns + """ 1fr;gap:24px}
video{width:100%;max-height:78vh;border-radius:20px;background:#000}section{max-height:75vh;overflow:auto}
button{font:inherit;cursor:pointer;background:#193941;color:#fff;display:block;width:100%;margin-bottom:6px;
border-radius:8px;border:0;text-align:right;padding:8px 14px}button:hover,button:focus,button.active{background:#29666a}
button>bdi:first-child{color:#7df2cc;padding-left:1em;font-size:14px}
@media(max-width:600px){main{display:block}video{height:55vh}section{max-height:none}}
</style><h2>بازبینی تدوین فارسی</h2><p>برای شنیدن هر عبارت، روی متن آن بزنید.</p>
<main><video src="video.mp4" controls playsinline></video><section>""" + "".join(links) + """
</section></main><script>
const v=document.querySelector("video");
const buttons=document.querySelectorAll("button");
buttons.forEach(b=>b.onclick=()=>{v.currentTime=+b.dataset.t;v.play()});
v.ontimeupdate=()=>buttons.forEach(b=>b.classList.toggle("active",
  +b.dataset.t<=v.currentTime && v.currentTime<+b.dataset.end));
</script></html>"""


def export(args):
    root = args.project.resolve(strict=True)
    data = read(root/"edit.json")
    saved_settings=brief.current(root,data)
    settings=getattr(args,"settings",None) or saved_settings
    approval=getattr(args,"approve_preview",None)
    anchor=getattr(args,"preview_word",None)
    before,after=getattr(args,"before",None),getattr(args,"after",None)
    require(anchor is not None or (before is None and after is None),"--before and --after require --preview-word")
    if anchor is not None:
        require(not approval and args.preview is None,"Choose a word preview or a full approval")
        args=argparse.Namespace(**{**vars(args),"preview":True})
    if settings:
        brief.check_options(args)
        require(not getattr(args,"source_key",None) or args.source_key==data["source"]["sha256"],
                "تنظیمات با منبع پروژه هم‌خوان نیست.")
        editorial=("goal","style","viewer","destination","direction","phrases","reference_intent")
        previous=data.get("settings",{})
        changed=any(settings[k]!=previous.get(k) for k in editorial)
        if settings["sound_effects"] and not previous.get("sound_effects",True):
            changed=True
        data=brief.apply(data,settings)
        if changed and not (args.command=="render" and args.reviewed_auto):
            mode="auto" if data.get("transcript_reviewed") else data.get("director","suggest")
            data=direct_project(data,mode)
    elif args.command=="render":
        data = apply_framing(data,args)
    if not settings and args.command == "render" and args.style:
        data.update(resolve(args.style, data.get("reference", {})))
    if args.command=="render" and args.reviewed_auto:
        data = direct_project(dict(data, transcript_reviewed=True),"auto")
    data, plan = resolve_project(data)
    questions=lesson.schedule(settings,plan)
    if approval:
        require(settings and settings["approval"]=="preview" and args.preview is None,
                "تأیید تنها برای خروجی نهایی در مسیر پیش‌نمایش معتبر است.")
    key=None
    if settings:
        key=brief.approval_key(root,data,plan,args)
        if settings["approval"]=="preview":
            if approval:
                digest=None
                if questions:
                    digest=hashlib.sha256(lesson.page(plan,settings,questions).encode("utf8")).hexdigest()
                brief.verify_preview(root,approval,key,digest)
            elif args.preview is None:
                # A complete reduced-resolution proof includes late visuals and both transitions.
                args=argparse.Namespace(**{**vars(args),"preview":max(1,plan["frames"]/FPS),"width":540})
        if args.preview is not None:
            require(not approval,"برای تأیید، گزینهٔ پیش‌نمایش را بردارید.")
        brief.audit(plan,settings,preview=args.preview is not None)
    if args.preview is None and data.get("require_direction") and plan["style"] in ("educational","lecture","workshop"):
        if (plan["coverage"] and not any(r["decision"]=="visual" for r in plan["coverage"])
                and any(r["decision"]=="pending" for r in plan["coverage"])):
            raise ValueError("No learning visual. Review review_queue and choose events or record speaker_notes.")
    source = Path(data["source"]["path"]).resolve(strict=True)
    require(source.is_file() and file_id(source) == data["source"]["sha256"],
            "Source changed. Start a new project with fresh timings.")
    info = probe(source)
    require(data["source"]["duration"] == info["duration"],
            "Source duration was modified; restore original edit metadata")
    total_frames=plan["frames"]
    if anchor is not None:
        plan=around(plan,anchor,1. if before is None else before,1. if after is None else after)
    elif args.preview is not None:
        plan = preview(plan, args.preview)
    plan["focus_x"] = data.get("focus_x", .5)
    plan["fit"] = data.get("fit", "crop")
    require(plan["fit"] in ("contain","crop") and number(plan["focus_x"])
            and 0 <= plan["focus_x"] <= 1, "Bad fit or focus_x")
    saved = data.get("audio")
    if saved is not None:
        require(isinstance(saved,dict) and type(saved.get("track")) is int,
                "مقدار audio.track در پروژه نامعتبر است.")
        audio = choose_audio(source, info, saved["track"])
        require(saved.get("stream") == audio["stream"], "مسیر صدای پروژه تغییر کرده است. برنامه را از نو بسازید.")
        audio["reason"] = saved.get("reason", "saved")
        audio["candidates"] = saved.get("candidates", audio["candidates"])
    else:
        audio = choose_audio(source, info)
        if data.get("transcript_source") in ("aligned","model","reviewed"):
            require(audio["track"] == 0 and abs(audio["start"]) <= 1/FPS,
                    "زمان‌بندی گفتار پروژهٔ قدیمی باید با مسیر صدا و مبدأ جدید دوباره محاسبه شود.")
    data["audio"] = audio
    plan["audio"] = dict(audio)
    plan["allow_silent"] = args.allow_silent
    plan["phone_review"] = args.phone
    plan["cutout"] = args.cutout
    if args.cutout or args.subject_effect:
        require(plan["orientation"]=="portrait","Portrait masks require portrait output")
        require(not args.subject_effect or not plan["composition"]["enabled"],
                "Use --no-split for a full-length subject treatment")
        require(plan["fit"] == "crop", "Subject layers require crop framing")
    if args.subject_effect:
        require(not any(e["kind"] == "subject" for e in plan["events"]),
                "Choose a global subject effect or timed subject events")
        plan["events"].insert(0, dict(kind="subject", effect=args.subject_effect, start=0.,
                                      end=plan["frames"]/FPS, fade=0., origin="render"))
    experimental = set(data.get("experimental",[]))
    if plan["composition"]["enabled"]:
        experimental.add("split")
    if plan.get("panels"):
        experimental.add("timed-panels")
    if plan["orientation"]=="landscape":
        experimental.add("landscape")
    if args.portrait_model or args.cutout or args.subject_effect:
        experimental.add("subject")
    if (args.command=="render" and args.reviewed_auto) or any(
            e.get("origin") in ("director","auto-cues") for e in plan["events"]):
        experimental.add("auto-cues")
    if questions:
        experimental.add("lesson-questions")
    if plan.get("tracking"):
        experimental.add("follow")
    plan["experimental"] = sorted(experimental)
    dest = root/("preview" if args.preview else "renders")
    dest.mkdir(exist_ok=True)
    require(dest.resolve().parent == root, "Unexpected output location")
    with tempfile.TemporaryDirectory(dir=root) as temp:
        work = Path(temp)
        pack = work/"result"
        pack.mkdir()
        width = args.width
        if plan["orientation"]=="landscape" and width in (360,540,720,1080):
            width = width*16//9
        require(width in ((640,960,1280,1920) if plan["orientation"]=="landscape" else (360,540,720,1080)),
                "Use a width supported for the selected orientation")
        info = render(source, root, plan, work, width, pack/"video.mp4", args.portrait_model)
        # Checks describe the full editorial project, including warnings added during the mix.
        for warning in plan["warnings"]:
            item = dict(source="warning",anchor=None,reason=warning)
            if item not in plan["review_queue"]:
                plan["review_queue"].append(item)
        applied={}
        if settings:
            effective=brief.audit(plan,settings,preview=bool(args.preview))
            doc=brief.document(settings,data["source"]["sha256"])
            write(pack/"edit-brief.json",doc)
            applied=dict(applied_settings=effective,brief_fingerprint=brief.fingerprint(doc),
                         approval="preview" if args.preview else "approved" if approval else "auto")
            if args.preview and anchor is None and settings["approval"]=="preview" and plan["frames"]==total_frames:
                write(pack/"approval.json",dict(key=key,video=file_id(pack/"video.mp4")))
        if questions:
            visible=lesson.in_window(questions,plan)
            plan["questions"]=visible
            applied["applied_settings"]["question_count"]=len(visible)
            applied["lesson"]=dict(count=len(visible),total=len(questions),
                                   stops=[dict(after=q["after"],at=q["at"]) for q in visible])
            content=lesson.page(plan,settings,visible)
            (pack/"lesson.html").write_bytes(content.encode("utf8"))
            applied["lesson"]["sha256"]=file_id(pack/"lesson.html")
        if "excerpt" in plan:
            applied["excerpt"]=plan["excerpt"]
        if "panels" in plan:
            applied["panels"]=plan["panels"]
        write(pack/"timeline.json", plan)
        write(pack/"edit.json", data)
        write(pack/"checks.json", dict(**applied,media=info, experimental=plan["experimental"], assets=plan["assets"], audio=plan["audio"], warnings=plan["warnings"], phone=plan.get("phone"),
                                       source_review=data.get("review", []),
                                       review_queue=plan["review_queue"],coverage=plan["coverage"],
                                       coverage_scope="full_project",
                                       manual_review=["listen to joins and levels", "inspect text, faces, and charts"]))
        if plan["caption_mode"]!="none":
            (pack/"captions.srt").write_text(srt(plan["captions"]), encoding="utf-8-sig")
        page=review_page(plan)
        (pack/"review.html").write_text(page, encoding="utf8")
        if settings and settings["destination"]=="web" and not questions:
            title=html.escape(settings["requested_takeaway"] or "درس ویدیویی")
            (pack/"lesson.html").write_text(page.replace("بازبینی تدوین فارسی",title,2),encoding="utf8")
        target = dest/(plan["style"]+"-"+uuid.uuid4().hex[:8])
        if settings and not args.preview and settings!=saved_settings:
            require(brief.current(root,read(root/"edit.json"))==saved_settings,
                    "تنظیمات در نوبت دیگری تغییر کرد. صفحه را دوباره باز کنید.")
            brief.atomic_save(root/"edit-brief.json",doc)
        pack.rename(target)
    print(target)
    for warning in plan["warnings"]:
        print(warning, file=sys.stderr)
    return target


def doctor(args):
    for tool in ("node", "ffmpeg", "ffprobe"):
        require(shutil.which(tool), f"Missing {tool}")
        print(tool, shutil.which(tool))
    from intake import check_assets
    check_assets()
    for script in ("intake.js","lesson.js"):
        run(["node","--check",str(HERE.parent/"assets"/script)],timeout=15)
    print("Local intake assets and script syntax verified, including the offline player")
    # Use the shipped overlay, local font and real encoders, even without models.
    with tempfile.TemporaryDirectory() as d:
        movie, output = Path(d)/"font.mov", Path(d)/"proof.mp4"
        print(run(["node",str(HERE/"overlay.mjs"),"--doctor",str(movie)],timeout=60).stdout.decode("utf8"))
        script = Path(d)/"filters.txt"
        script.write_text(
            "[0:v]fps=30,scale=360:640,crop=360:640,gblur=sigma=1[base];"
            "[base][1:v]overlay=eof_action=pass,format=yuv420p[out];"
            "[2:a]aresample=48000:async=1:first_pts=0,silencedetect=n=-36dB:d=0.1,asplit[main][key];"
            "[3:a][key]sidechaincompress[fx];"
            "[main][fx]amix=inputs=2:duration=first,loudnorm,aresample=48000[mix]",
            encoding="utf8")
        run(["ffmpeg","-v","error","-nostdin","-f","lavfi","-i","color=black:s=360x640:r=30:d=0.2",
             "-i",str(movie),"-f","lavfi","-i","sine=frequency=600:duration=1",
             "-f","lavfi","-i","sine=frequency=300:duration=1","-/filter_complex",str(script),
             "-map","[out]","-map","[mix]","-c:v","libx264","-c:a","aac",str(output)],timeout=35)
        info = probe(output)
        pixels = run(["ffmpeg","-v","error","-i",str(output),"-frames:v","1","-pix_fmt","gray",
                      "-f","rawvideo","-"],timeout=15).stdout
        require(info["width"]==360 and pixels and max(pixels)>150 and peak_db(output)>SILENCE_DB,
                "خروجی آزمایشی فاقد زیرنویس یا صدا است.")
        print("libx264, aac, qtrle and filters verified")
    if args.model:
        from media import speech_model
        model = speech_model(args.model)
        import numpy as np
        segments, _ = model.transcribe(np.zeros(16000,dtype=np.float32),language="fa",beam_size=1,
                                       vad_filter=False,word_timestamps=True)
        list(segments)  # transcribe is lazy, so force local inference
        print("Multilingual ASR inference ready")
    from importlib.util import find_spec
    print("Vision runtime installed" if find_spec("onnxruntime") and find_spec("numpy")
          else "Install optional vision runtime for --face-model and --portrait-model")
    print("Local ASR installed" if find_spec("faster_whisper") else "Use --words or install optional ASR")
    from vision import session
    for kind, path in (("face",args.face_model), ("portrait",args.portrait_model)):
        if path:
            np, model = session(path,kind)
            shape = (1,3,240,320) if kind=="face" else (1,3,512,288)
            outputs = model.run(None, {"input":np.zeros(shape,dtype=np.float32)})
            require(all(np.isfinite(v).all() for v in outputs), "Invalid model response")
            print(kind, "model verified and inference ready")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("doctor")
    check.add_argument("--model",type=Path,help="Verify local multilingual speech model on synthetic silence")
    check.add_argument("--face-model",type=Path)
    check.add_argument("--portrait-model",type=Path)
    assets = commands.add_parser("assets", help="Register project-local insert files and usage rights")
    assets.add_argument("project", type=Path)
    assets.add_argument("files", nargs="+")
    assets.add_argument("--license", required=True, help="Record the actual usage permission or provenance")
    commands.add_parser("styles", help="List local presets as JSON")
    template=commands.add_parser("brief", help="Create a source-bound settings template without editing media")
    template.add_argument("video",type=Path)
    template.add_argument("--output",type=Path,required=True,help="New settings file")
    reference = commands.add_parser("reference", help="Measure the style of a local reference clip")
    reference.add_argument("video", type=Path)
    reference.add_argument("--output", type=Path, help="New portable JSON profile")
    inspection = commands.add_parser("inspect", help="12 sample frames and scene timings")
    inspection.add_argument("video", type=Path)
    inspection.add_argument("directory", type=Path)
    direction = commands.add_parser("direct", help="Direct timed text or an edit.json without opening media")
    direction.add_argument("input", type=Path)
    framing_options(direction)
    direction.add_argument("--duration", type=float)
    direction.add_argument("--mode", choices=["suggest", "auto"], default="suggest")
    direction.add_argument("--reviewed", action="store_true", help="Words have been checked against the speech")
    direction.add_argument("--style", choices=(*STYLES,"match"))
    direction.add_argument("--profile", type=Path)
    direction.add_argument("--visuals", type=Path, help="Local visual match rules as JSON")
    direction.add_argument("--output", type=Path, help="New destination JSON, never overwritten")
    timing = commands.add_parser("timing", help="Compare source boundaries to checked word marks")
    timing.add_argument("project", type=Path)
    timing.add_argument("--marks", type=Path, required=True)
    timing.add_argument("--tolerance-ms", type=float, default=100)
    timing.add_argument("--strict", action="store_true", help="Exit 2 on insufficient coverage or late/early marks")
    timing.add_argument("--min-coverage", type=float, help="Fraction of source words checked, default 1 in strict mode")
    for action in ("plan", "render", "edit"):
        sub = commands.add_parser(action)
        framing_options(sub)
        form=sub.add_argument_group("Persian intake")
        form.add_argument("--interactive",action="store_true",help="Local Persian intake and approval window")
        form.add_argument("--brief",type=Path,help="Use a source-bound edit-brief.json")
        sub.add_argument("--no-browser",action="store_true",help="Print the private local URL without opening it")
        if action != "render":
            sub.add_argument("video", type=Path)
            mode = sub.add_mutually_exclusive_group(required=True)
            mode.add_argument("--model", type=Path, help="Local multilingual faster-whisper directory")
            mode.add_argument("--words", type=Path, help="Timed transcript JSON")
            sub.add_argument("--audio-track", type=int, help="Zero-based audio track (0:a:N) for both recognition and rendering")
            sub.add_argument("--dialogue", type=Path, help="Reviewed speech windows to align with --model")
            source_style = sub.add_mutually_exclusive_group()
            source_style.add_argument("--reference", type=Path, help="Measure local reference")
            source_style.add_argument("--profile", type=Path, help="Reuse saved reference measurements")
            sub.add_argument("--accent", type=color, help="Override accent with #RRGGBB")
            sub.add_argument("--apply-quiet-cuts",action="store_true",help="Experimental. Apply the suggested quiet cuts")
            sub.add_argument("--snap-pauses", action="store_true", help="Trim word edges inside quiet pauses")
            sub.add_argument("--follow", action="store_true", help="Follow one moving speaker on wide footage")
            sub.add_argument("--face-model", type=Path, help="Local UltraFace ONNX for framing")
            sub.add_argument("--reviewed",action="store_true",help="Checked the supplied wording and timing against speech")
            sub.add_argument("--director", choices=["suggest","auto"], help="Contextual shot selection")
            sub.add_argument("--auto-cues", action="store_true", help="Apply unambiguous ideas on reviewed text")
            sub.add_argument("--layout", choices=["classic", "lower"])
            sub.add_argument("--motion", choices=MOTIONS)
        sub.add_argument("project", type=Path)
        sub.add_argument("--style", choices=(*STYLES,"match"))
        if action=="render":
            sub.add_argument("--approve-preview",metavar="NAME",help="Approve the unchanged preview folder by name")
            sub.add_argument("--reviewed-auto",action="store_true",
                             help="Experimental. Select visuals after the operator has checked the corrected wording")
        if action != "plan":
            sub.add_argument("--allow-silent", action="store_true", help="Allow intentionally silent voice with a warning")
            sub.add_argument("--phone", action="store_true", help="Save 360px caption checks and frame sheet")
            sub.add_argument("--portrait-model", type=Path, help="Local MODNet ONNX for subject separation")
            sub.add_argument("--cutout", action="store_true", help="Export the clean subject as an alpha MOV")
            sub.add_argument("--subject-effect", choices=SUBJECT_FX, help="Treat the full background")
            sample=sub.add_mutually_exclusive_group()
            sample.add_argument("--preview",type=float,help="First N seconds for composition review")
            sample.add_argument("--preview-word",metavar="ID",help="Preview a retained word and its panel")
            sub.add_argument("--before",type=float,help="Seconds before the word or panel (default 1)")
            sub.add_argument("--after",type=float,help="Seconds after the word or panel (default 1)")
            sub.add_argument("--width", type=int, choices=[360,540,640,720,960,1080,1280,1920], default=1080,
                             help="Portrait width or landscape width (legacy short-edge presets accepted)")
    args = parser.parse_args()
    if args.command == "assets":
        from assets import register
        print(register(args.project.resolve(strict=True),args.files,args.license))
    if args.command == "doctor":
        doctor(args)
    if args.command=="brief":
        source=args.video.resolve(strict=True)
        write(args.output,brief.document(brief.defaults(probe(source)),file_id(source)))
        print(args.output)
    if args.command == "styles":
        print(json.dumps(BOOK, ensure_ascii=False, indent=2))
    if args.command == "reference":
        profile = analyze_reference(args.video)
        if args.output:
            write(args.output, profile)
        else:
            print(json.dumps(profile, indent=2, allow_nan=False))
    if args.command == "direct":
        direct_text(args)
    if args.command == "timing":
        data = read(args.project/"edit.json")
        marks = read(args.marks)
        require(isinstance(marks, list), "Expected a list of reference marks")
        for m in marks:
            require(isinstance(m, dict), "Each mark must be an object")
            for edge in ("start", "end"):
                if edge in m:
                    require(number(m[edge]) and m[edge] <= data["source"]["duration"], "Mark outside source")
        minimum = args.min_coverage if args.min_coverage is not None else (1 if args.strict else 0)
        report = compare(data["words"], marks, args.tolerance_ms, minimum)
        print(json.dumps(report, indent=2))
        if args.strict and not report["passed"]:
            sys.exit(2)
    if args.command == "inspect":
        inspect_video(args.video, args.directory.resolve())
    if args.command in ("plan","edit","render"):
        require(not args.no_browser or args.interactive,"--no-browser requires --interactive")
        if args.interactive or args.brief:
            brief.check_options(args)
            if args.command=="render":
                root=args.project.resolve(strict=True)
                previous=read(root/"edit.json")
                info=previous["source"]
                source=Path(info["path"])
                args.source_key=info["sha256"]
                saved=brief.current(root,previous)
                args.has_reference=bool(previous.get("reference"))
                args.has_framing=bool(previous.get("reference_aspect"))
            else:
                require(not args.project.exists(),"برای پروژهٔ موجود از دستور render استفاده کنید.")
                source=args.video.resolve(strict=True)
                previous=None
                args.source_key=file_id(source)
                args.has_reference=bool(args.reference or args.profile)
                args.has_framing=bool(args.reference)
                saved=None
            if args.brief:
                saved=brief.unpack(brief.load(args.brief),args.source_key)
            if args.interactive:
                if previous is None:
                    info=probe(source)
                else:
                    require(file_id(source)==args.source_key,"ویدیوی پروژه تغییر کرده است. یک طرح تازه بسازید.")
                args.source_info=dict(name=source.name,seconds=round(info["duration"],1))
                if previous is None and args.words:
                    args.initial_words=transcript(read(args.words),info["duration"])
                saved=saved or brief.defaults(info,previous)
                args.manual_panels=("ranges" in (previous or {}).get("composition",{}) and
                                    "panel_ranges" not in (previous or {}).get("settings",{}))
                if (previous and not args.brief and not previous.get("settings") and
                        previous.get("composition",{}).get("grouped") and saved["composition"]=="adaptive"):
                    saved=dict(saved,group_panels=True)
                require(all(getattr(args,k,None) is None for k in
                            ("approve_preview","preview","preview_word","before","after")),
                        "تأیید و پیش‌نمایش را در صفحهٔ تعاملی انتخاب کنید.")
                from intake import run
                return run(args,saved,prepare,export)
            args.settings=saved
    if args.command in ("plan","edit"):
        prepare(args)
    if args.command in ("render","edit"):
        export(args)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    try:
        main()
    except (ValueError, OSError, TypeError, KeyError, AttributeError, RuntimeError,
            subprocess.TimeoutExpired) as err:
        sys.exit(f"Persian Video Editor: {err}")
