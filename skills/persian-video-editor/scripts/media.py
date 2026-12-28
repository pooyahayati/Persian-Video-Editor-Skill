"""Local media and audio operations. Time intervals are half-open."""
import array
import json
import math
from pathlib import Path, PureWindowsPath
import random
import re
import sys
import wave

from assets import STILLS, stage
from media_tools import file_id, run
from looks import checked_profile, enrich
from timeline import FPS, require
from vision import MASK_HEIGHT, MASK_WIDTH, matte_frames, window

HERE = Path(__file__).resolve().parent
SR = 48000


def probe(path, require_audio=True):
    meta = json.loads(run(["ffprobe", "-v", "error", "-show_format", "-show_streams",
                           "-of", "json", str(path.resolve())]).stdout)
    video = next((s for s in meta["streams"] if s["codec_type"] == "video"
                  and not s.get("disposition", {}).get("attached_pic")), None)
    audio = [s for s in meta["streams"] if s["codec_type"] == "audio"]
    require(video and (audio or not require_audio), "Expected a recording with video and audio")
    container = meta["format"]
    require("duration" in container, "Source has no measurable duration")
    duration = float(container["duration"])
    require(math.isfinite(duration) and duration > 0, "Invalid source duration")
    origin = float(container.get("start_time", 0))
    tracks = [dict(track=i, stream=s["index"], default=bool(s.get("disposition", {}).get("default")),
                   start=round(float(s.get("start_time",origin))-origin,6),
                   duration=float(s.get("duration",duration)), language=s.get("tags",{}).get("language"))
              for i,s in enumerate(audio)]
    return dict(duration=duration, width=video["width"], height=video["height"],
                fps=video.get("avg_frame_rate"), origin=origin,
                video_start=round(float(video.get("start_time",origin))-origin,6),
                rotation=next((x["rotation"] for x in video.get("side_data_list", [])
                               if "rotation" in x), 0),
                audio_tracks=tracks, audio_seconds=tracks[0]["duration"] if tracks else 0.,
                video_seconds=float(video.get("duration",duration)))


# FFmpeg rebases input timestamps to the container origin. Keep that offset
# exactly once: fill late audio with silence, late video with its first frame.
AUDIO_CLOCK = f"aresample={SR}:async=1:first_pts=0"
SILENCE_DB = -85.0


def peak_db(source, track=0, voice_script=None):
    """Measure decoded samples, including the actual retained voice before SFX."""
    require(type(track) is int and track >= 0, "Invalid --audio-track")
    args = (["-/filter_complex", str(voice_script), "-map", "[meter]"] if voice_script else
            ["-map", f"0:a:{track}", "-af", "volumedetect"])
    log = run(["ffmpeg","-v","info","-nostats","-nostdin","-i",str(source),*args,
               "-vn","-f","null","-"]).stderr
    match = re.search(rb"max_volume:\s*(-?[\d.]+)\s*dB",log)
    require(match, "اندازه‌گیری صدای مسیر انتخابی ممکن نشد.")
    return float(match[1])


def choose_audio(source, info, requested=None):
    tracks = info["audio_tracks"]
    require(tracks, "فایل مسیر صدا ندارد.")
    require(requested is None or type(requested) is int and 0 <= requested < len(tracks),
            f"--audio-track باید عدد صحیح از ۰ تا {len(tracks)-1} باشد.")
    measured = [{**s, "peak_db":peak_db(source,s["track"])} for s in tracks
                if requested is None or s["track"] == requested]
    audible = [s for s in measured if s["peak_db"] > SILENCE_DB]
    defaults = [s for s in audible if s["default"]]
    if requested is not None:
        chosen, reason = measured[0], "explicit"
    elif len(defaults)==1:
        chosen, reason = defaults[0], "audible default"
    elif len(audible)==1:
        chosen, reason = audible[0], "only audible track"
    elif not audible and len(tracks)==1:
        chosen, reason = measured[0], "silent"
    else:
        raise ValueError("انتخاب مسیر صدا مبهم است. با --audio-track مسیر گفتار را مشخص کنید (از ۰).")
    return dict(chosen, reason=reason, candidates=measured)


def extract(path, wav, track=0):
    require(type(track) is int and track >= 0, "Invalid --audio-track")
    clock = AUDIO_CLOCK+",aresample=16000,aformat=channel_layouts=mono,silencedetect=n=-36dB:d=0.45"
    log = run(["ffmpeg", "-nostdin", "-hide_banner", "-i", str(path),
               "-map", f"0:a:{track}", "-af", clock,
               "-ac", "1", "-ar", "16000", str(wav)]).stderr.decode("utf8", "replace")
    starts = re.findall(r"silence_start: (-?[\d.]+)", log)
    ends = re.findall(r"silence_end: (-?[\d.]+)", log)
    return [(float(a), float(b)) for a, b in zip(starts, ends)]


def speech_model(path):
    try:
        from faster_whisper import WhisperModel
    except ImportError as ex:
        raise ValueError("Install requirements-asr.txt or use --words") from ex
    require(path.is_dir(), "Provide --model with a local multilingual model directory")
    # A missing tokenizer would otherwise trigger a provider lookup.
    require(all((path/name).is_file() for name in ("model.bin","config.json","tokenizer.json")),
            "Incomplete local speech model. Check model.bin, config.json and tokenizer.json")
    model = WhisperModel(str(path.resolve()), device="cpu", compute_type="int8",
                         local_files_only=True)
    require(model.model.is_multilingual, "The speech model must support Persian")
    return model


def recognize(wav, path, dialogue=None):
    model = speech_model(path)
    # FFmpeg already decoded 16 kHz mono PCM. Pass its exact samples, avoiding
    # a second decode and a version-sensitive av.open(metadata_errors=...) call.
    import numpy as np
    with wave.open(str(wav), "rb") as audio:
        require((audio.getnchannels(), audio.getsampwidth(), audio.getframerate())
                == (1, 2, 16000), "Expected mono PCM16 at 16 kHz")
        samples = np.frombuffer(audio.readframes(audio.getnframes()), dtype="<i2")
    samples = samples.astype(np.float32)/32768.0
    if dialogue is not None:
        from editorial import align_dialogue
        words, phrases = align_dialogue(model, samples, dialogue)
        return words, [], phrases
    parts, _ = model.transcribe(samples, language="fa",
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
    return words, flags, None


def reference_profile(source, duration):
    """Estimate pacing and a legible accent from the supplied video alone."""
    import colorsys
    from collections import Counter
    log = run(["ffmpeg","-v","info","-nostdin","-i",str(source),"-an","-vf",
               r"select=gt(scene\,.32),showinfo","-f","null","-"]).stderr
    cuts = []
    for value in re.findall(rb"pts_time:\s*([\d.]+)", log):
        t = round(float(value), 3)
        if .25 < t < duration-.25 and (not cuts or t-cuts[-1] >= .45):
            cuts.append(t)
    raw = run(["ffmpeg","-v","error","-nostdin","-i",str(source),"-map","0:V:0","-an",
               "-vf",f"fps=12/{duration}:start_time=0,scale=64:64:flags=area","-frames:v","12",
               "-pix_fmt","rgb24","-f","rawvideo","-"]).stdout
    require(raw and len(raw)%(64*64*3)==0, "Incomplete reference colors")
    votes = Counter()
    brightness = squared = saturation = 0.
    for r,g,b in zip(raw[0::3],raw[1::3],raw[2::3]):
        h,s,v = colorsys.rgb_to_hsv(r/255, g/255, b/255)
        y = (.2126*r+.7152*g+.0722*b)/255
        brightness += y
        squared += y*y
        saturation += s
        if s > .28 and v > .5 and not (.01 < h < .10 and r > g > b):
            votes[round(h*24)%24] += 1
    accent = None
    if votes and votes.most_common(1)[0][1] > len(raw)/600:
        hue = votes.most_common(1)[0][0]/24
        rgb = colorsys.hsv_to_rgb(hue, .45, .98)
        accent = "#" + "".join(f"{round(c*255):02x}" for c in rgb)
    palette = []
    for bucket, weight in votes.most_common():
        if len(palette) >= 3 or weight <= len(raw)/600:
            break
        if any(min(abs(bucket-b),24-abs(bucket-b)) <= 2 for b in palette):
            continue
        palette.append(bucket)
    colors = ["#" + "".join(f"{round(c*255):02x}" for c in colorsys.hsv_to_rgb(b/24,.45,.98))
              for b in palette]
    n = len(raw)//3
    brightness /= n
    mean = duration/(len(cuts)+1)
    return dict(palette=colors, brightness=round(brightness,4), saturation=round(saturation/n,4),
                contrast=round(math.sqrt(max(0.,squared/n-brightness**2)),4),
                cut_candidates=cuts, mean_shot=round(mean, 3), accent=accent,
                cue_spacing=round(min(6., max(2.6, mean*.7)), 2),
                motion="lift" if mean < 3 else "underline" if mean < 8 else "color",
                sample_count=len(raw)//(64*64*3))


def analyze_reference(source, duration=None):
    source = source.resolve(strict=True)
    require(source.is_file(), "Expected a local reference file")
    duration = duration or probe(source, require_audio=False)["duration"]
    require(duration > 0 and math.isfinite(duration), "Invalid reference duration")
    basic = reference_profile(source, duration)
    count = min(360, max(2, round(duration*5)))
    hz = count/duration
    pixels = run(["ffmpeg","-v","error","-nostdin","-i",str(source),"-map","0:V:0","-an",
                  "-vf",f"fps={count}/{duration}:start_time=0,scale=64:36:flags=area,format=gray",
                  "-frames:v",str(count),"-f","rawvideo","-"]).stdout
    profile = enrich(basic, duration, pixels, hz)
    profile["sha256"] = file_id(source)
    return checked_profile(profile)


def inspect_video(source, directory):
    """Sample the entire reference and measure candidate scene changes, not their intent."""
    source = source.resolve(strict=True)
    require(not directory.exists(), "Use a fresh inspection directory")
    info = probe(source, require_audio=False)
    directory.mkdir(parents=True)
    duration = info["duration"]
    sample = duration / 12
    info.update(analyze_reference(source, duration))
    # One centred sample per twelfth. All timestamps refer to the uncut source.
    run(["ffmpeg","-v","error","-nostdin","-i",str(source),"-an","-vf",
         f"fps=12/{duration}:start_time=0,scale=256:320:force_original_aspect_ratio=decrease,"
         "pad=256:320:(ow-iw)/2:(oh-ih)/2,tile=4x3:padding=4:margin=4",
         "-frames:v","1",str(directory/"shots.jpg")])
    require((directory/"shots.jpg").is_file(), "No contact sheet produced")
    info.update(sample_times=[round((i+.5)*sample,3) for i in range(12)])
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
        size = int(SR * {"click": .044, "pop": .106, "swish": .18,
                         "tap": .072, "tick": .026, "paper": .21}[kind])
        last = 0
        for i in range(min(size, len(buf) - start)):
            t, u = i / SR, i / size
            if kind == "swish":
                last = .8 * last + .2 * rng.uniform(-1, 1)
                sample = last * math.sin(math.pi*u) ** 2
            elif kind == "paper":
                noise = rng.uniform(-1, 1)
                sample = (noise-last)*.38*math.sin(math.pi*u)**2*(.6+.4*math.cos(44*u))
                last = noise
            elif kind == "tap":
                sample = (.7*math.sin(1600*t)+.3*math.sin(3210*t))*math.exp(-6*u)
            elif kind == "tick":
                sample = (.8*math.sin(11200*t)+.2*rng.uniform(-1,1))*math.exp(-7*u)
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


def crop_focus(plan):
    """A balanced expression keeps FFmpeg parser depth small on long takes."""
    points = plan.get("tracking", [])
    if not points:
        return str(plan.get("focus_x", .5))
    if len(points) == 1:
        return str(points[0]["focus_x"])

    def interval(i, j):
        if j == i+1:
            a, b = points[i], points[j]
            speed = (b["focus_x"]-a["focus_x"])/(b["frame"]-a["frame"])
            return f"({a['focus_x']:.7f}+(n-{a['frame']})*({speed:.10f}))"
        k = (i+j)//2
        return f"if(lt(n,{points[k]['frame']}),{interval(i,k)},{interval(k,j)})"

    return interval(0, len(points)-1)


def phone_sheet(plan, work, video):
    report = json.loads((work/"phone.json").read_text(encoding="utf-8"))
    # Prioritize flagged frames and labeled inserts, then spread the remaining
    # samples across caption midpoints. Avoid near-duplicates when possible.
    candidates = [r["frame"] for r in report["flags"]]
    for scene in plan.get("panels",[]):
        candidates.extend(n for n in (scene["start_frame"]+scene["transition_frames"]//2,
                                      scene["stop_frame"]-scene["transition_frames"]//2)
                          if 0<=n<plan["frames"])
    for event in plan["events"]:
        if event["kind"] == "board" or event.get("label"):
            candidates.insert(0, int((event["start"]+event["end"])*FPS/2))
    midpoints = [int((c["start"]+c["end"])*FPS/2) for c in plan["captions"]]
    for k in (1, 3, 5, 7):
        target = int(plan["frames"]*k/8)
        candidates.append(min(midpoints, key=lambda n: abs(n-target)) if midpoints else target)
    candidates += midpoints
    selected = []
    for gap in (FPS*.7, 1):
        for frame in candidates:
            if len(selected) == 4:
                break
            if all(abs(frame-other) >= gap for other in selected):
                selected.append(frame)
    selected.sort()
    selector = "+".join(f"eq(n,{n})" for n in selected)
    tile = "2x2" if len(selected)>2 else f"{len(selected)}x1"
    size = "640:360" if plan.get("orientation")=="landscape" else "360:640"
    run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(video), "-an", "-vf",
         f"select='{selector}',scale={size}:flags=lanczos,tile={tile}:nb_frames={len(selected)}",
         "-frames:v", "1", str(video.parent/"phone.png")])
    require((video.parent/"phone.png").is_file(), "No phone review sheet")
    plan["phone"] = dict(report, sheet_frames=selected)


def mask_input(path):
    return ["-f","rawvideo","-pixel_format","gray","-video_size",f"{MASK_WIDTH}x{MASK_HEIGHT}",
            "-framerate",str(FPS),"-i",str(path)]


def cutout_layer(source, plan, geometry, width, height, work, dest):
    """Straight-alpha clean plate after cuts and crop, before zoom, graphics or sound."""
    graph = (f"[0:V:0]{geometry},format=rgb24[clean];"
             f"[1:v]scale={width}:{height}:flags=bilinear,format=gray[alpha];"
             "[clean][alpha]alphamerge,format=argb[plate]")
    script = work/"cutout.txt"
    script.write_text(graph, encoding="utf8")
    run(["ffmpeg","-v","error","-nostdin","-i",str(source),*mask_input(work/"subject.gray"),
         "-/filter_complex",str(script),"-map","[plate]","-an","-frames:v",str(plan["frames"]),
         "-c:v","qtrle","-pix_fmt","argb",str(dest)])
    meta = json.loads(run(["ffprobe","-v","error","-show_streams","-of","json",str(dest)]).stdout)
    streams = meta["streams"]
    require(len(streams)==1 and streams[0].get("pix_fmt")=="argb" and
            int(streams[0].get("nb_frames",0))==plan["frames"], "Invalid cutout stream")


def subject_filters(graph, plan, width, height):
    """Each mask is consumed on its own lane, before inserts and foreground captions."""
    events = [e for e in plan["events"] if e["kind"] == "subject"]
    if not events:
        return "framed", 3
    labels = "".join(f"[mask{i}]" for i in range(len(events)))
    split = f",split={len(events)}" if len(events)>1 else ""
    graph.append(f"[3:v]scale={width}:{height}:flags=bilinear,format=gray{split}{labels}")
    base = "framed"
    for i, event in enumerate(events):
        effect = event["effect"]
        if effect == "blur":
            op = f"gblur=sigma={width*.021:.3f}:steps=2"
        elif effect == "mono":
            op = "hue=s=0"
        else:
            default = "#000000" if effect=="dim" else "#102239" if effect=="solid" else plan["accent"]
            color = event.get("color",default)[1:]
            op = f"drawbox=x=0:y=0:w=iw:h=ih:color=0x{color}:t=fill"
        a,b = window(event)
        graph.extend([f"[{base}]split[base{i}][filter{i}]",
                      f"[filter{i}]{op},format=yuv420p[treated{i}]",
                      f"[treated{i}][mask{i}]alphamerge[fx{i}]",
                      f"[base{i}][fx{i}]overlay=enable='between(t,{(a-.5)/FPS:.9f},{(b-.5)/FPS:.9f})'"
                      f":eof_action=pass[subject{i}]"])
        base = f"subject{i}"
    return base, 4


def voice_filters(keeps, track):
    """One graph for the retained voice meter and the mix, on the same sample grid."""
    require(type(track) is int and track >= 0, "Invalid audio.track")
    graph = []
    per = SR // FPS
    for i, span in enumerate(keeps):
        a, b = span["first"]*per, span["stop"]*per
        length = (b-a)/SR
        fades = (",afade=t=in:d=0.005" if i else "")
        if i+1 < len(keeps):
            fades += f",afade=t=out:st={length-.005:.6f}:d=0.005"
        graph.append(f"[0:a:{track}]{AUDIO_CLOCK},apad=whole_len={b},"
                     f"atrim=start_sample={a}:end_sample={b},asetpts=PTS-STARTPTS{fades}[cut{i}]")
    labels = "".join(f"[cut{i}]" for i in range(len(keeps)))
    graph.append(f"{labels}concat=n={len(keeps)}:v=0:a=1[voice]")
    return graph


def check_voice(source, plan, work):
    if "audio" not in plan:
        plan["audio"] = choose_audio(source, probe(source))
    track = plan["audio"]["track"]
    graph = voice_filters(plan["keeps"], track)
    meter = work / "voice-meter.txt"
    meter.write_text(";\n".join(graph+["[voice]volumedetect[meter]"]), encoding="utf8")
    peak = peak_db(source, track, meter)
    plan["audio"]["retained_peak_db"] = peak
    if peak <= SILENCE_DB:
        require(plan.get("allow_silent") is True,
                "سکوت کامل در صدای باقی‌مانده. مسیر صدا و برش‌ها را بررسی کنید. برای سکوت عمدی --allow-silent بدهید.")
        plan["warnings"].append("سکوت در صدای اصلی با درخواست صریح پذیرفته شد.")
    return graph


def moving_panels(graph,plan,base,width,height):
    """Resize one uncropped speaker image. Text and media use the same frame clock."""
    # The scale and overlay filters disagree on the initial value of n. Both use the
    # same retimed PTS, so derive a zero-based frame number directly from t.
    f=f"floor(t*{FPS}+0.5)"
    edges={side:[] for side in ("left","right","top","bottom")}
    active=[]
    for r in plan["panels"]:
        first,last=r["start_frame"],r["stop_frame"]-1
        length=r["transition_frames"]
        side=r["speaker_position"]
        horizontal=side in ("left","right")
        total=width if horizontal else height
        size=total-2*round(total*r["speaker_percent"]/200)
        u=f"clip(min({f}-({first})+1,{last}+1-{f})/{length},0,1)"
        edges[side].append(f"({size//2}*(1-cos(PI*{u})))")
        active.append(f"between({f},{first},{last})")

    def extent(side):
        return "2*round(("+"+".join(edges[side])+")/2)" if edges[side] else "0"
    left,right,top,bottom=map(extent,("left","right","top","bottom"))
    # A speaker on the left exposes a teaching area on the right, and vice versa.
    sw=f"{width}-{left}-{right}"
    sh=f"{height}-{top}-{bottom}"
    x=f"(W-w+{right}-{left})/2"
    y=f"(H-h+{bottom}-{top})/2"
    px=f"if(gt({left},0),W-{left},if(gt({right},0),{right}-W,0))"
    py=f"if(gt({top},0),H-{top},if(gt({bottom},0),{bottom}-H,0))"
    graph.extend(["[presenter]split[wall2][person2]",
                  f"[wall2]scale={width}:{height}:force_original_aspect_ratio=increase,"
                  f"crop={width}:{height},gblur=sigma=30,eq=brightness=-0.16[wall3]",
                  f"color=color=0x092132:size={width}x{height}:rate={FPS},trim=end_frame={plan['frames']}[paint]",
                  f"[wall3][paint]overlay=x='{px}':y='{py}'[matte2]",
                  f"[person2]scale=w='{sw}':h='{sh}':eval=frame:force_original_aspect_ratio=decrease:"
                  "force_divisible_by=2:flags=lanczos,setsar=1[fg2]",
                  f"[matte2][fg2]overlay=x='{x}':y='{y}'[duo]",
                  f"[{base}][duo]overlay=enable='{'+'.join(active)}'[composed]"])
    return "composed"


def render(source, folder, plan, work, width, out, portrait_model=None):
    staged = stage(folder, plan, work)
    wide = plan.get("orientation")=="landscape"
    design_w,design_h = (1920,1080) if wide else (1080,1920)
    height = width * design_h // design_w
    def pixels(n):
        return 2*round(n*width/design_w/2)
    seconds = plan["frames"] / FPS
    keeps = plan["keeps"]
    voice = check_voice(source, plan, work)
    select = "+".join(f"between(n,{k['first']},{k['stop']-1})" for k in keeps)
    timing = (f"fps={FPS}:start_time=0,tpad=stop_mode=clone:stop=-1,trim=end_frame={keeps[-1]['stop']},"
              f"select='{select}',setpts=N/({FPS}*TB),setsar=1")
    focus = crop_focus(plan)
    crop = (f"scale={width}:{height}:force_original_aspect_ratio=increase:flags=lanczos,"
            f"crop={width}:{height}:'(iw-ow)*{focus}':(ih-oh)/2")
    matte_frames(source, plan, work, portrait_model, timing + "," + crop)
    if plan.get("cutout"):
        cutout_layer(source, plan, timing+","+crop, width, height, work, out.parent/"subject.mov")
    preview = work / "overlay.mov"
    payload = work / "render.json"
    payload.write_text(json.dumps({**plan, "width": width, "height": height}), encoding="utf-8")
    run(["node", str(HERE / "overlay.mjs"), str(payload), str(preview)])
    audio = work / "sfx.wav"
    effects(plan, audio)
    cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-v", "error", "-i", str(source),
           "-i", str(preview), "-i", str(audio)]
    # Normalize variable-rate footage once, then use the same frame ranges for both streams.
    per = SR // FPS
    boards = [i for i, e in enumerate(plan["events"]) if e["kind"] == "board"]
    # Split the retimed source before reframing so a board outside the portrait
    # window remains available at exactly the same instant, even after cuts.
    panels = plan.get("panels",[e for e in plan["events"] if "panel" in e])
    extra = [f"[detail{i}]" for i in boards] + (["[presenter]"] if panels else [])
    split = f",split={len(extra)+1}"+"".join(extra) if extra else ""
    graph = [f"[0:V:0]{timing}{split}[v]"]
    graph.extend(voice)
    if plan.get("fit") == "contain":
        graph.extend(["[v]split[wall][person]",
                      f"[wall]scale={width}:{height}:force_original_aspect_ratio=increase,"
                      f"crop={width}:{height},gblur=sigma=30,eq=brightness=-0.16[bg]",
                      f"[person]scale={width}:{height}:force_original_aspect_ratio=decrease[fg]",
                      "[bg][fg]overlay=(W-w)/2:(H-h)/2[framed]"])
    else:
        graph.append(f"[v]{crop}[framed]")
    base, first_insert = subject_filters(graph, plan, width, height)
    if first_insert == 4:
        cmd.extend(mask_input(work/"effects.gray"))
    if plan.get("panels"):
        base=moving_panels(graph,plan,base,width,height)
    elif panels:
        # Contain the original, retimed take in the speaker region, never the already cropped view.
        box = plan["speaker_box"]
        x,y,w,h = (pixels(box[k]) for k in ("x","y","w","h"))
        if x:
            w = width-x
        if y:
            h = height-y
        windows = [window(e) for e in panels]
        enable = "+".join(f"between(n,{first},{stop-1})" for first,stop in windows)
        graph.extend(["[presenter]split[wall2][person2]",
                      f"[wall2]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
                      "gblur=sigma=30,eq=brightness=-0.20[matte2]",
                      f"[person2]scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2,"
                      "setsar=1[fg2]",
                      f"[matte2][fg2]overlay=(W-w)/2:(H-h)/2,pad={width}:{height}:{x}:{y}:color=0x092132[duo]",
                      f"[{base}][duo]overlay=enable='{enable}'[composed]"])
        base = "composed"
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
        elif e["kind"] in ("inset", "focus", "board"):
            if e["kind"] == "board":
                x, y, rw, rh = e["region"]
                feed = f"[detail{i}]crop=iw*{rw}:ih*{rh}:iw*{x}:ih*{y},"
            else:
                media = staged[PureWindowsPath(e["file"]).as_posix()]
                cmd.extend(["-i", str(media)])
                first, stop = window(e)
                offset = round(e.get("offset",0)*FPS)
                if media.suffix not in STILLS:
                    offset+=e.get("skip_frames",0)
                pad = ",tpad=stop_mode=clone:stop=-1" if media.suffix in STILLS else ""
                feed = (f"[{first_insert+inserts}:V:0]setpts=PTS-STARTPTS,fps={FPS}{pad},"
                        f"trim=start_frame={offset}:end_frame={offset+stop-first},"
                        f"setpts=(N+{first})/({FPS}*TB),")
                active = f"gte(n,{first})*lt(n,{stop})"
                inserts += 1
            if "content_box" in e:
                first,_=window(e)
                parent=next(r for r in panels if r["start_frame"]<=first<r["stop_frame"])
                a=parent["start_frame"]+parent["transition_frames"]-1
                b=parent["stop_frame"]-parent["transition_frames"]+1
                active+=f"*gte(n,{a})*lt(n,{b})"
            box = e["box"]
            w, h = pixels(box["w"]),pixels(box["h"])
            x = pixels(box.get("x",(design_w-box["w"])/2))
            y = pixels(box["y"])
            graph.extend([feed +
                          f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1[card{i}]",
                          f"[{base}][card{i}]overlay={x}:{y}:enable='{active}':eof_action=pass[v{i}]"])
        else:
            continue
        base = f"v{i}"
    graph.extend([f"[{base}][1:v]overlay=0:0:eof_action=pass,format=yuv420p[out]",
                  "[voice]asplit[main][key]",
                  "[2:a][key]sidechaincompress=threshold=0.04:ratio=4:attack=4:release=190[fx]",
                  "[main][fx]amix=inputs=2:duration=first:normalize=0,"
                  # A short, silent preview can yield nonfinite loudnorm samples.
                  # Normalize with a complete window and trim exactly to the timeline.
                  "apad=whole_dur=3.2,loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000,"
                  f"atrim=end_sample={plan['frames']*per}[mix]"])
    script = work / "mix.txt"
    script.write_text(";\n".join(graph), encoding="utf8")
    run([*cmd, "-/filter_complex", str(script), "-map", "[out]", "-map", "[mix]",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-c:a", "aac",
         "-b:a", "160k", "-movflags", "+faststart", "-t", f"{seconds:.7f}", str(out)])
    if plan.get("phone_review"):
        phone_sheet(plan, work, out)
    info = probe(out)
    info["output_peak_db"] = peak_db(out)
    require(info["output_peak_db"] > SILENCE_DB or plan["audio"]["retained_peak_db"] <= SILENCE_DB,
            "سکوت در خروجی نهایی با وجود صدای اصلی. خروجی تحویل نشد.")
    require((info["width"], info["height"]) == (width, height), "Unexpected output dimensions")
    require(max(abs(info[k]-seconds) for k in ("video_seconds", "audio_seconds")) <= 1/FPS+.001,
            "Stream duration mismatch")
    return info
