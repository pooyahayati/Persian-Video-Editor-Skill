"""Persian Video Editor. All media stays in the caller's project directory."""
import argparse
import html
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import uuid

from media import HERE, extract, file_id, inspect_video, probe, recognize, render, run
from timeline import FPS, STYLES, compile_plan, number, require, speech_review, srt, suggest, transcript


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path, data):
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")


def prepare(args):
    folder, source = args.project.resolve(), args.video.resolve(strict=True)
    require(source.is_file(), "Expected an input video")
    require(not folder.exists(), "Use a new project directory. Reuse an existing one with render.")
    info = probe(source)
    with tempfile.TemporaryDirectory() as d:
        wav = Path(d) / "audio.wav"
        silence = extract(source, wav)
        raw, issues = (read(args.words), []) if args.words else recognize(wav, args.model)
        words = transcript(raw, info["duration"])
    if info["rotation"] % 180:
        info["width"], info["height"] = info["height"], info["width"]
    cuts, flags, events = suggest(words, silence, args.style)
    if args.model:
        uncertain, events = speech_review(raw, words, events)
        flags.extend(issues + uncertain)
    data = dict(schema=1, source={**info, "path": str(source), "sha256": file_id(source)},
                style=args.style, fit="contain" if info["width"]/info["height"] > .72 else "crop",
                focus_x=.5, caption_position="bottom", cuts=cuts, corrections=[],
                transcript_source="model" if args.model else "supplied",
                review=flags, words=words, events=events)
    folder.mkdir(parents=True)
    write(folder/"edit.json", data)
    print(f"{folder/'edit.json'} | {len(words)} words, {len(cuts)} quiet gaps, {len(flags)} items to review")


def preview(plan, seconds):
    require(number(seconds) and seconds >= 1, "Preview must be at least one second")
    frames = min(plan["frames"], round(seconds*FPS))
    end = frames / FPS
    keeps = []
    for span in plan["keeps"]:
        if span["dest"] >= frames:
            break
        keeps.append({**span, "stop":min(span["stop"], span["first"]+frames-span["dest"])})
    def clip(rows):
        return [{**c, "end":min(c["end"], end)} for c in rows if c["start"] < end]
    groups = clip(plan["captions"])
    for g in groups:
        g["words"] = clip(g["words"])
    return {**plan, "keeps": keeps, "frames": frames, "words": clip(plan["words"]),
            "captions":groups, "events":clip(plan["events"]), "preview":True}


def review_page(plan):
    links = []
    for g in plan["captions"]:
        line = html.escape(" ".join(w["text"] for w in g["words"]))
        links.append(f'<button data-t="{g["start"]}"><bdi>{g["start"]:.2f}</bdi> {line}</button>')
    return """<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>بازبینی تدوین فارسی</title><style>
body{background:#10232b;color:#f5fbfb;font:17px/2 Tahoma,sans-serif;margin:3vw auto;width:min(94%,950px)}
main{display:grid;grid-template-columns: minmax(240px,36%) 1fr;gap:24px}
video{width:100%;max-height:78vh;border-radius:20px;background:#000}section{max-height:75vh;overflow:auto}
button{font:inherit;cursor:pointer;background:#193941;color:#fff;display:block;width:100%;margin-bottom:6px;
border-radius:8px;border:0;text-align:right;padding:8px 14px}button:hover,button:focus{background:#29666a}
bdi{color:#7df2cc;padding-left:1em;font-size:14px}
@media(max-width:600px){main{display:block}video{height:55vh}section{max-height:none}}
</style><h2>بازبینی تدوین فارسی</h2><p>برای شنیدن هر عبارت، روی متن آن بزنید.</p>
<main><video src="video.mp4" controls playsinline></video><section>""" + "".join(links) + """
</section></main><script>
const v=document.querySelector("video");
document.querySelectorAll("button").forEach(b=>b.onclick=()=>{v.currentTime=+b.dataset.t;v.play()});
</script></html>"""


def export(args):
    root = args.project.resolve(strict=True)
    data = read(root/"edit.json")
    source = Path(data["source"]["path"]).resolve(strict=True)
    require(source.is_file() and file_id(source) == data["source"]["sha256"],
            "Source changed. Start a new project with fresh timings.")
    require(data["source"]["duration"] == probe(source)["duration"],
            "Source duration was modified; restore original edit metadata")
    if args.style:
        data["style"] = args.style
    plan = compile_plan(data)
    if args.preview is not None:
        plan = preview(plan, args.preview)
    plan["focus_x"] = data.get("focus_x", .5)
    plan["fit"] = data.get("fit", "crop")
    require(plan["fit"] in ("contain","crop") and number(plan["focus_x"])
            and 0 <= plan["focus_x"] <= 1, "Bad fit or focus_x")
    dest = root/("preview" if args.preview else "renders")
    dest.mkdir(exist_ok=True)
    require(dest.resolve().parent == root, "Unexpected output location")
    with tempfile.TemporaryDirectory(dir=root) as temp:
        work = Path(temp)
        pack = work/"result"
        pack.mkdir()
        info = render(source, root, plan, work, args.width, pack/"video.mp4")
        write(pack/"timeline.json", plan)
        write(pack/"edit.json", data)
        write(pack/"checks.json", dict(media=info, warnings=plan["warnings"], source_review=data.get("review", []),
                                       manual_review=["listen to joins and levels", "inspect text, faces, and charts"]))
        (pack/"captions.srt").write_text(srt(plan["captions"]), encoding="utf-8-sig")
        (pack/"review.html").write_text(review_page(plan), encoding="utf8")
        target = dest/(plan["style"]+"-"+uuid.uuid4().hex[:8])
        pack.rename(target)
    print(target)
    for warning in plan["warnings"]:
        print(warning, file=sys.stderr)


def doctor():
    for tool in ("node", "ffmpeg", "ffprobe"):
        require(shutil.which(tool), f"Missing {tool}")
        print(tool, shutil.which(tool))
    print(run(["node", str(HERE/"overlay.mjs"), "--doctor"]).stdout.decode("utf8"))
    require((HERE.parent/"assets/Vazirmatn-VF.woff2").is_file(), "Bundled font not found")
    from importlib.util import find_spec
    print("Local ASR installed" if find_spec("faster_whisper") else "Use --words or install optional ASR")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor")
    inspection = commands.add_parser("inspect", help="12 sample frames and scene timings")
    inspection.add_argument("video", type=Path)
    inspection.add_argument("directory", type=Path)
    for action in ("plan", "render", "edit"):
        sub = commands.add_parser(action)
        if action != "render":
            sub.add_argument("video", type=Path)
            mode = sub.add_mutually_exclusive_group(required=True)
            mode.add_argument("--model", type=Path, help="Local multilingual faster-whisper directory")
            mode.add_argument("--words", type=Path, help="Timed transcript JSON")
        sub.add_argument("project", type=Path)
        sub.add_argument("--style", choices=STYLES, default=None if action=="render" else STYLES[0])
        if action != "plan":
            sub.add_argument("--preview", type=float, help="First N seconds; use for composition review only")
            sub.add_argument("--width", type=int, choices=[360,540,720,1080], default=1080)
    args = parser.parse_args()
    if args.command == "doctor":
        doctor()
    if args.command == "inspect":
        inspect_video(args.video, args.directory.resolve())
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
