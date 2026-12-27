"""Local media and audio operations. Time intervals are half-open."""
import array
import hashlib
import json
import math
from pathlib import Path
import random
import re
import subprocess
import sys
import wave

from timeline import FPS, require

HERE = Path(__file__).resolve().parent
SR = 48000


def run(cmd, timeout=1800):
    proc = subprocess.run(cmd, capture_output=True, timeout=timeout)
    if proc.returncode:
        raise ValueError(f"{cmd[0]} failed: {proc.stderr.decode('utf-8','replace')[-1600:]}")
    return proc


def file_id(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def probe(path):
    meta = json.loads(run(["ffprobe", "-v", "error", "-show_format", "-show_streams",
                           "-of", "json", str(path.resolve())]).stdout)
    video = next((s for s in meta["streams"] if s["codec_type"] == "video"
                  and not s.get("disposition", {}).get("attached_pic")), None)
    audio = next((s for s in meta["streams"] if s["codec_type"] == "audio"), None)
    require(video and audio, "Expected a recording with video and audio")
    require("duration" in meta["format"], "Source has no measurable duration")
    return dict(duration=float(meta["format"]["duration"]), width=video["width"],
                height=video["height"], fps=video.get("avg_frame_rate"),
                rotation=next((x["rotation"] for x in video.get("side_data_list", [])
                               if "rotation" in x), 0),
                audio_seconds=float(audio.get("duration", meta["format"]["duration"])),
                video_seconds=float(video.get("duration", meta["format"]["duration"])))


def extract(path, wav):
    log = run(["ffmpeg", "-nostdin", "-hide_banner", "-i", str(path),
               "-map", "0:a:0", "-af", "silencedetect=n=-36dB:d=0.45",
               "-ac", "1", "-ar", "16000", str(wav)]).stderr.decode("utf8", "replace")
    starts = re.findall(r"silence_start: (-?[\d.]+)", log)
    ends = re.findall(r"silence_end: (-?[\d.]+)", log)
    return [(float(a), float(b)) for a, b in zip(starts, ends)]


def recognize(wav, path):
    try:
        from faster_whisper import WhisperModel
    except ImportError as ex:
        raise ValueError("Install requirements-asr.txt or use --words") from ex
    require(path.is_dir(), "Provide --model with a local multilingual model directory")
    model = WhisperModel(str(path.resolve()), device="cpu", compute_type="int8",
                         local_files_only=True)
    # FFmpeg already decoded 16 kHz mono PCM. Pass its exact samples, avoiding
    # a second decode and a version-sensitive av.open(metadata_errors=...) call.
    import numpy as np
    with wave.open(str(wav), "rb") as audio:
        require((audio.getnchannels(), audio.getsampwidth(), audio.getframerate())
                == (1, 2, 16000), "Expected mono PCM16 at 16 kHz")
        samples = np.frombuffer(audio.readframes(audio.getnframes()), dtype="<i2")
    parts, _ = model.transcribe(samples.astype(np.float32)/32768.0, language="fa",
                                word_timestamps=True, vad_filter=True)
    words, flags = [], []
    for segment in parts:
        for w in segment.words or []:
            text = w.word.strip()
            if not text:
                continue
            if w.end <= w.start:
                flags.append(dict(reason="no word duration; verify missing speech",
                                  text=text, start=float(w.start)))
                continue
            words.append(dict(text=text, start=float(w.start), end=float(w.end),
                              probability=float(w.probability)))
    return words, flags


def inspect_video(source, directory):
    """Sample the entire reference and measure candidate scene changes, not their intent."""
    source = source.resolve(strict=True)
    require(not directory.exists(), "Use a fresh inspection directory")
    info = probe(source)
    directory.mkdir(parents=True)
    duration = info["duration"]
    sample = duration / 12
    log = run(["ffmpeg","-v","info","-nostdin","-i",str(source),"-an",
               "-vf",r"select=gt(scene\,.32),showinfo","-f","null","-"]).stderr
    cuts = [round(float(s), 3) for s in re.findall(rb"pts_time:\s*([\d.]+)", log)]
    # One centred sample per twelfth. All timestamps refer to the uncut source.
    run(["ffmpeg","-v","error","-nostdin","-i",str(source),"-an","-vf",
         f"fps=12/{duration},scale=256:320:force_original_aspect_ratio=decrease,"
         "pad=256:320:(ow-iw)/2:(oh-ih)/2,tile=4x3:padding=4:margin=4",
         "-frames:v","1",str(directory/"shots.jpg")])
    require((directory/"shots.jpg").is_file(), "No contact sheet produced")
    info.update(cut_candidates=cuts, mean_shot=round(duration/(len(cuts)+1),3),
                sample_times=[round((i+.5)*sample,3) for i in range(12)])
    (directory/"measurements.json").write_text(json.dumps(info, indent=2), encoding="utf8")
    print(directory/"shots.jpg")


def effects(plan, file):
    # Short non-musical foley, anchored to the graphic onset. Voice is mixed separately.
    buf = array.array("h", [0]) * (plan["frames"] * SR // FPS)
    rng = random.Random(17)
    for event in plan["events"]:
        kind = event.get("sound")
        if not kind:
            continue
        start = round(event["start"] * SR)
        size = int(SR * {"click": .044, "pop": .106, "swish": .18}[kind])
        last = 0
        for i in range(min(size, len(buf) - start)):
            t, u = i / SR, i / size
            if kind == "swish":
                last = .8 * last + .2 * rng.uniform(-1, 1)
                sample = last * math.sin(math.pi*u) ** 2
            elif kind == "pop":
                sample = math.sin(math.tau * (760*t-2100*t*t)) * math.exp(-5*u)
            else:
                sample = rng.uniform(-1, 1) * math.exp(-8*u)
            buf[start+i] += int(3700 * min(t/.0015, 1) * sample)
    if sys.byteorder == "big":
        buf.byteswap()
    with wave.open(str(file), "wb") as target:
        target.setparams((1, 2, SR, 0, "NONE", "NONE"))
        target.writeframes(buf.tobytes())


def render(source, folder, plan, work, width, out):
    height = width * 16 // 9
    seconds = plan["frames"] / FPS
    preview = work / "overlay.mov"
    payload = work / "render.json"
    payload.write_text(json.dumps({**plan, "width": width, "height": height}), encoding="utf-8")
    run(["node", str(HERE / "overlay.mjs"), str(payload), str(preview)])
    audio = work / "sfx.wav"
    effects(plan, audio)
    cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-v", "error", "-i", str(source),
           "-i", str(preview), "-i", str(audio)]
    # Normalize variable-rate footage once, then use the same frame ranges for both streams.
    keeps = plan["keeps"]
    per = SR // FPS
    select = "+".join(f"between(n,{k['first']},{k['stop']-1})" for k in keeps)
    graph = [f"[0:V:0]fps={FPS},tpad=stop_mode=clone:stop_duration=1,"
             f"select='{select}',setpts=N/({FPS}*TB),setsar=1[v]"]
    for i, span in enumerate(keeps):
        a, b = span["first"]*per, span["stop"]*per
        length = (b-a)/SR
        fades = (",afade=t=in:d=0.005" if i else "")
        if i+1 < len(keeps):
            fades += f",afade=t=out:st={length-.005:.6f}:d=0.005"
        graph.append(f"[0:a:0]aresample={SR}:async=1:first_pts=0,apad=whole_len={b},"
                     f"atrim=start_sample={a}:end_sample={b},asetpts=PTS-STARTPTS{fades}[cut{i}]")
    labels = "".join(f"[cut{i}]" for i in range(len(keeps)))
    graph.append(f"{labels}concat=n={len(keeps)}:v=0:a=1[voice]")
    if plan.get("fit") == "contain":
        graph.extend(["[v]split[wall][person]",
                      f"[wall]scale={width}:{height}:force_original_aspect_ratio=increase,"
                      f"crop={width}:{height},gblur=sigma=30,eq=brightness=-0.16[bg]",
                      f"[person]scale={width}:{height}:force_original_aspect_ratio=decrease[fg]",
                      "[bg][fg]overlay=(W-w)/2:(H-h)/2[framed]"])
    else:
        focus = plan.get("focus_x", .5)
        graph.append(f"[v]scale={width}:{height}:force_original_aspect_ratio=increase,"
                     f"crop={width}:{height}:(iw-ow)*{focus}:(ih-oh)/2[framed]")
    base = "framed"
    inserts = 0
    for i, e in enumerate(plan["events"]):
        start, end = e["start"], e["end"]
        active = f"gte(t,{start})*lt(t,{end})"
        if e["kind"] == "zoom":
            z = e.get("scale", 1.1)
            zw, zh = 2*round(width*z/2), 2*round(height*z/2)
            graph.extend([f"[{base}]split[main{i}][close{i}]",
                          f"[close{i}]scale={zw}:{zh},crop={width}:{height}[punch{i}]",
                          f"[main{i}][punch{i}]overlay=enable='{active}'[v{i}]"])
        elif e["kind"] in ("inset", "focus"):
            rel = Path(e["file"])
            media = (folder / rel).resolve()
            require(not rel.is_absolute() and media.is_relative_to(folder) and media.is_file()
                    and media.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".mp4", ".mov", ".webm"),
                    "Use a project-local picture or video")
            if media.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
                cmd.extend(["-loop", "1", "-framerate", str(FPS)])
            cmd.extend(["-t", str(end-start), "-i", str(media)])
            w, h = 2*round(width*.4), 2*round(height*.13)
            y = 947/1920 if plan["position"] == "top" else 225/1920
            graph.extend([f"[{3+inserts}:v:0]setpts=PTS-STARTPTS+{start}/TB,"
                          f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1[card{i}]",
                          f"[{base}][card{i}]overlay=(W-w)/2:H*{y}:enable='{active}':eof_action=pass[v{i}]"])
            inserts += 1
        else:
            continue
        base = f"v{i}"
    graph.extend([f"[{base}][1:v]overlay=0:0:eof_action=pass,format=yuv420p[out]",
                  "[voice]asplit[main][key]",
                  "[2:a][key]sidechaincompress=threshold=0.04:ratio=4:attack=4:release=190[fx]",
                  "[main][fx]amix=inputs=2:duration=first:normalize=0,"
                  "loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000[mix]"])
    script = work / "mix.txt"
    script.write_text(";\n".join(graph), encoding="utf8")
    run([*cmd, "-/filter_complex", str(script), "-map", "[out]", "-map", "[mix]",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-c:a", "aac",
         "-b:a", "160k", "-movflags", "+faststart", "-t", f"{seconds:.7f}", str(out)])
    info = probe(out)
    require((info["width"], info["height"]) == (width, height), "Unexpected output dimensions")
    require(max(abs(info[k]-seconds) for k in ("video_seconds", "audio_seconds")) <= 1/FPS+.001,
            "Stream duration mismatch")
    return info
