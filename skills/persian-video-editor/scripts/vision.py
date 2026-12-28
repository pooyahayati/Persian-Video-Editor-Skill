"""Optional local face placement and per-frame portrait occlusion. No model downloads."""
from contextlib import ExitStack
import hashlib
import math
from pathlib import Path
from statistics import median
import struct
import subprocess
import zlib

from timeline import FPS, require

MODELS = {
    "face": "34cd7e60aeff28744c657de7a3dc64e872d506741de66987f3426f2b79f88017",
    "portrait": "07c308cf0fc7e6e8b2065a12ed7fc07e1de8febb7dc7839d7b7f15dd66584df9",
}


def session(path, kind):
    require(path and Path(path).is_file(), f"Provide --{kind}-model with a local ONNX file")
    path = Path(path)
    require(path.stat().st_size <= 30_000_000, "Model exceeds expected size")
    model = path.read_bytes()
    require(hashlib.sha256(model).hexdigest() == MODELS[kind], f"Unverified {kind} model. See setup.")
    try:
        import numpy as np
        import onnxruntime as rt
    except ImportError as exc:
        raise ValueError("Install requirements-vision.txt for model-assisted framing") from exc
    opts = rt.SessionOptions()
    opts.intra_op_num_threads = 3
    opts.log_severity_level = 3
    return np, rt.InferenceSession(model, opts, providers=["CPUExecutionProvider"])


def framing(detections, aspect):
    """Choose one stable crop retaining all sampled faces. Never chase incidental motion."""
    found = [row for row in detections if row]
    evidence = dict(samples=len(detections), detections=len(found))
    if len(found) < max(2, len(detections)//2):
        return dict(evidence, fit="contain", focus_x=.5, reason="insufficient face coverage")
    # Ignore one-off secondary detections only if the crop preserves the entire
    # source. For wide footage even an isolated second face can be cropped out.
    if abs(aspect-9/16) < 1e-5:
        def near(a, b):
            return all(abs(a[k]+a[k+2]-b[k]-b[k+2]) < .24 for k in (0, 1))
        kept = []
        for i, row in enumerate(found):
            main, *others = sorted(row, key=lambda b: (b[2]-b[0])*(b[3]-b[1]), reverse=True)
            stable = [b for b in others if any(near(b, other) for j, frame in enumerate(found)
                      if j != i for other in frame)]
            kept.append([main, *stable])
        evidence["unconfirmed_secondary"] = sum(map(len, found))-sum(map(len, kept))
        found = kept
    if any(len(row)>1 for row in found):
        evidence["multiple_faces"]=True
    centers=[(row[0][0]+row[0][2])/2 for row in found]
    if max(centers)-min(centers)>.34:
        evidence["large_motion"]=True
    boxes = [b for frame in found for b in frame]
    left = min(b[0] for b in boxes)
    right = max(b[2] for b in boxes)
    top = min(b[1] for b in boxes)
    bottom = max(b[3] for b in boxes)
    evidence.update(face_bounds=[round(v, 4) for v in (left, top, right, bottom)])
    span = min(1., (9/16)/aspect)
    height = min(1., aspect/(9/16))
    if (bottom > .5+height/2 or top < .5-height/2 or
            right-left > span or any(len(row) > 1 for row in found)):
        return dict(evidence, fit="contain", focus_x=.5, reason="preserve full view")
    center = median((b[0]+b[2])/2 for b in boxes)
    pad = min(span*.08, (span-(right-left))/2)
    start = min(left-pad, max(right+pad-span, center-span/2))
    focus = max(0., min(1., start/(1-span))) if span < .999 else .5
    return dict(evidence, fit="crop", focus_x=round(focus, 5), reason="single-speaker median")


def follow_faces(detections, aspect, duration):
    """Estimate a single horizontal pan. Never guess which of two people is speaking."""
    base = framing(detections, aspect)
    n = len(detections)
    span = (9/16)/aspect

    def fallback(reason, contain=True):
        if contain:
            base.update(fit="contain", focus_x=.5)
        return dict(base, tracking=[], follow_status=reason)

    if span >= .98:
        return fallback("no horizontal crop space", False)
    if n < 4 or base["detections"] < .8*n:
        return fallback("sparse detections")
    if any(len(row) > 1 for row in detections):
        return fallback("multiple faces")
    dt = duration/n
    # Short gaps may be bridged, never chase a new face after a long dropout.
    indices = [i for i, row in enumerate(detections) if row]
    if (indices[0]*dt > .4 or (n-1-indices[-1])*dt > .4
            or any((b-a-1)*dt > .4 for a,b in zip(indices, indices[1:]))):
        return fallback("lost subject")
    boxes = [detections[i][0] for i in indices]
    centers = [(b[0]+b[2])/2 for b in boxes]
    if any(b[2]-b[0] > .92*span for b in boxes):
        return fallback("face too wide")
    if any(abs(x-y) > .95*span*(b-a)*dt+.025 for x,y,a,b in
           zip(centers, centers[1:], indices, indices[1:])):
        return fallback("abrupt subject change")
    if max(centers)-min(centers) < .09*span:
        return fallback("stable subject", False)
    points = []
    for i, (k, box) in enumerate(zip(indices, boxes)):
        # Symmetric filtering avoids lag. Limit the crop to the observed face
        # and a margin, also when the speaker is near the edge of the source.
        local = range(max(0,i-2), min(len(boxes),i+3))
        weights = [max(0., 1-abs(indices[j]-k)*dt/.58) for j in local]
        center = sum(centers[j]*z for j,z in zip(local, weights))/sum(weights)
        margin = .04*span
        lo, hi = max(0., box[2]+margin-span), min(1-span, box[0]-margin)
        left = min(hi, max(lo, center-span/2))
        if points:
            prev = points[-1]["focus_x"]*(1-span)
            if abs(prev-left) < .012*span and lo <= prev <= hi:
                left = prev
        frame = min(math.ceil(duration*FPS)-1, int((k+.5)*dt*FPS))
        points.append(dict(frame=frame, focus_x=round(max(0., min(1., left/(1-span))), 6)))
    return dict(base, fit="crop", reason="smoothed single speaker", follow_status="active",
                focus_x=points[0]["focus_x"], tracking=points)


def face_profile(source, info, path, run, follow=False):
    np, model = session(path, "face")
    aspect = info["width"]/info["height"]
    duration = info["duration"]
    count = 12
    if follow and aspect > .575:
        count = min(300, max(1, int(duration*FPS)), math.ceil(duration*5))
    w = min(320, round(240*aspect))
    h = min(240, round(320/aspect))
    require(min(w, h) >= 16, "Unexpected aspect ratio for face detection")
    left, top = (320-w)//2, (240-h)//2
    raw = run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(source), "-map", "0:V:0",
               "-an", "-vf", f"fps={count}/{duration}:start_time=0,scale={w}:{h},format=rgb24,"
               f"pad=320:240:{left}:{top}", "-frames:v", str(count), "-f", "rawvideo", "-"]).stdout
    detections = []
    for frame in np.frombuffer(raw, np.uint8).reshape((-1, 240, 320, 3)):
        im = (frame.astype("float32")-127.)/128.
        scores, boxes = model.run(None, {"input": im.transpose(2, 0, 1)[None]})
        selected = []
        for i in np.argsort(-scores[0, :, 1]):
            if scores[0, i, 1] < .82:
                break
            b = boxes[0, i]
            x1, y1, x2, y2 = [float(v) for v in np.clip(
                (b*[320,240,320,240]-[left,top,left,top])/[w,h,w,h], 0, 1)]
            if x2-x1 < .04 or y2-y1 < .04:
                continue
            if any(a <= (x1+x2)/2 <= c and d <= (y1+y2)/2 <= e for a,d,c,e in selected):
                continue
            selected.append([x1,y1,x2,y2])
        detections.append(selected)
    if follow:
        return follow_faces(detections, aspect, duration)
    return framing(detections, aspect)


def matte_png(alpha):
    """Encode an inverse alpha plane as white + alpha for a browser CSS mask."""
    def chunk(key, payload):
        return struct.pack(">I", len(payload))+key+payload+struct.pack(">I", zlib.crc32(key+payload))
    h, w = alpha.shape
    body = bytearray()
    for row in alpha:
        scan = bytearray(b"\xff"*(w*2))
        scan[1::2] = row.tobytes()
        body.extend(b"\0"+scan)
    header = struct.pack(">IIBBBBB", w, h, 8, 4, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR", header)
            +chunk(b"IDAT", zlib.compress(body, 3))+chunk(b"IEND", b""))


MASK_WIDTH, MASK_HEIGHT = 288, 512


def window(event):
    return tuple(math.ceil((event[k]-1e-9)*FPS) for k in ("start","end"))


def spans(plan):
    """Union overlapping mask consumers so the model sees each required frame once."""
    if plan.get("cutout"):
        return [(0,plan["frames"])]
    ranges = []
    for a,b in sorted(window(e) for e in plan["events"] if e["kind"] in ("subject","backdrop")):
        if b <= a:
            continue
        if ranges and a <= ranges[-1][1]:
            ranges[-1] = ranges[-1][0], max(ranges[-1][1], b)
        else:
            ranges.append((a,b))
    return ranges


def refine_mask(np, raw, previous=None):
    """Dampen small fluctuations, while respecting motion and edit boundaries."""
    require(raw.shape == (MASK_HEIGHT,MASK_WIDTH) and np.isfinite(raw).all(),
            "Invalid subject model output")
    matte = np.clip(raw, 0., 1.)
    if previous is not None:
        weight = .22*np.maximum(0., 1.-np.abs(matte-previous)/.18)
        matte = matte+(previous-matte)*weight
    return matte


def effect_mask(np, matte, event, n):
    """White replaces background pixels. Narrow edge effects remain outside the subject."""
    a,b = window(dict(start=event.get("phase_start",event["start"]),end=event.get("phase_end",event["end"])))
    strength = event.get("strength", .65 if event["effect"] == "dim" else 1.)
    fade = min(event.get("fade", .12)*FPS, (b-a)/2)
    if fade:
        u = min(1., (n-a+1)/fade, (b-n)/fade)
        strength *= u*u*(3-2*u)
    alpha = 1.-matte
    if event["effect"] == "outline":
        edge = matte
        for axis in (0,1):
            pad = [(0,0),(0,0)]
            pad[axis] = (2,2)
            taps = np.lib.stride_tricks.sliding_window_view(np.pad(edge,pad,mode="edge"),5,axis=axis)
            edge = taps.max(axis=-1)
        alpha = np.maximum(0.,edge-matte)
    elif event["effect"] == "glow":
        # Integral image of the matte gives a soft halo in linear time.
        total = np.pad(matte,((13,12),(13,12)),mode="edge").cumsum(0,dtype="float64").cumsum(1)
        blur = (total[25:,25:]-total[:-25,25:]-total[25:,:-25]+total[:-25,:-25])/625
        alpha = alpha*np.clip(blur*2.15,0.,1.)**1.5
    return np.rint(255*strength*alpha).astype("uint8")


def matte_frames(source, plan, work, model_path, geometry):
    ranges = spans(plan)
    if not ranges:
        return
    np, model = session(model_path, "portrait")
    fx = [e for e in plan["events"] if e["kind"] == "subject"]
    behind = [window(e) for e in plan["events"] if e["kind"] == "backdrop"]
    cuts = {k["dest"] for k in plan["keeps"]}
    # Selection and crop are identical to the final mix. Process only required spans.
    select = "+".join(f"between(n,{a},{b-1})" for a,b in ranges)
    vf = f"{geometry},select='{select}',scale={MASK_WIDTH}:{MASK_HEIGHT}:flags=bicubic,format=rgb24"
    script = work/"portrait.txt"
    script.write_text(vf, encoding="utf8")
    command = ["ffmpeg", "-nostdin", "-v", "error", "-i", str(source), "-map", "0:V:0",
               "-an", "-/filter:v", str(script), "-fps_mode", "passthrough", "-f", "rawvideo", "-"]
    pixels = MASK_WIDTH*MASK_HEIGHT
    coverage = []
    with ExitStack() as stack:
        if fx:
            effects = stack.enter_context((work/"effects.gray").open("xb"))
            effects.truncate(plan["frames"]*pixels)
        if plan.get("cutout"):
            subject = stack.enter_context((work/"subject.gray").open("xb"))
        pipe = stack.enter_context(subprocess.Popen(command, stdout=subprocess.PIPE))
        try:
            for a,b in ranges:
                previous = None
                for n in range(a,b):
                    raw = pipe.stdout.read(pixels*3)
                    require(len(raw) == pixels*3, f"Incomplete frame for subject at {n}")
                    rgb = np.frombuffer(raw, np.uint8).reshape(MASK_HEIGHT,MASK_WIDTH,3)
                    tensor = (rgb.transpose(2,0,1)[None].astype("float32")/127.5)-1
                    result = model.run(None, {"input":tensor})[0][0,0]
                    matte = refine_mask(np, result, None if n in cuts else previous)
                    previous = matte
                    ratio = float((matte > .5).mean())
                    require(.02 < ratio < .975, f"Unusable subject mask at {n}. Check framing or cue range.")
                    coverage.append(ratio)
                    if plan.get("cutout"):
                        subject.write(np.rint(255*matte).astype("uint8").tobytes())
                    if any(lo <= n < hi for lo,hi in behind):
                        alpha = np.rint(255*(1.-matte)).astype("uint8")
                        (work/f"mask-{n}.png").write_bytes(matte_png(alpha))
                    for event in fx:
                        lo,hi = window(event)
                        if lo <= n < hi:
                            effects.seek(n*pixels)
                            effects.write(effect_mask(np, matte, event, n).tobytes())
                            break
            require(not pipe.stdout.read(1) and pipe.wait(timeout=30) == 0, "Matte frame mismatch")
        finally:
            if pipe.poll() is None:
                pipe.kill()
    require(coverage, "No visible subject frame")
    plan["portrait"] = dict(frames=len(coverage), mean_coverage=round(sum(coverage)/len(coverage), 4),
                            min_coverage=round(min(coverage),4), max_coverage=round(max(coverage),4),
                            effects=[e["effect"] for e in fx], cutout=bool(plan.get("cutout")))
