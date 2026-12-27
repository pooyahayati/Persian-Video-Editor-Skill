"""Editorial decisions, keeps and display timing. All source times are seconds."""
import math
import re
import unicodedata

FPS = 30
STYLES = ("educational", "minimal", "energetic")
FA = str.maketrans("يك٠١٢٣٤٥٦٧٨٩0123456789", "یک۰۱۲۳۴۵۶۷۸۹۰۱۲۳۴۵۶۷۸۹")
ENDING = (".", "؟", "?", "!", "؛", "،", ",")
UNITS = {"ساعت", "دقیقه", "ثانیه", "روز", "هفته", "درصد", "تومان", "سال", "نفر", "برابر"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def number(n):
    return type(n) in (int, float) and math.isfinite(n)


def norm(text):
    return "".join(c for c in unicodedata.normalize("NFC", text).translate(FA).casefold()
                   if c.isalnum())


def display(text):
    # Keep model identifiers, versions and URL digits as recorded.
    text = text.translate(str.maketrans("يك", "یک"))
    if not re.search("[a-zA-Z]", text):
        text = text.translate(FA)
    return text


def transcript(data, duration):
    if isinstance(data, dict):
        if "words" not in data and "segments" in data:
            require(isinstance(data["segments"], list)
                    and all(isinstance(s.get("words"), list) for s in data["segments"]),
                    "Sentence timestamps are insufficient. Supply segments[].words.")
        data = data.get("words", data.get("segments"))
    require(isinstance(data, list), "Expected a word list or timed segments")
    words = []
    for row in data:
        for x in row.get("words", [row]):
            if x.get("type") in ("spacing", "audio_event"):
                continue
            raw = x.get("text", x.get("word", x.get("w")))
            a, b = x.get("start", x.get("s")), x.get("end", x.get("e"))
            require(isinstance(raw, str) and raw.strip(), "Missing transcript word")
            require(number(a) and number(b) and 0 <= a < b <= duration + .04,
                    f"Invalid word timing at {len(words)+1}")
            b = min(b, duration)
            require(b > a and (not words or a >= words[-1]["end"] - .001),
                    f"Overlapping or unordered words at {len(words)+1}")
            words.append(dict(id=f"w{len(words)+1}", text=raw.strip(), start=a, end=b))
    require(words, "No timed speech detected. Check the recording or supply timed words.")
    return words


def suggest(words, silences, style):
    cuts, flags, events = [], [], []
    for i, (left, right) in enumerate(zip(words, words[1:])):
        a, b = left["end"], right["start"]
        key = norm(left["text"])
        if key and key == norm(right["text"]) and b - a < .9:
            flags.append(dict(first=left["id"], next=right["id"], reason="possible repetition; listen before cutting"))
        if b - a < .7 or left["text"].endswith(ENDING):
            continue
        # Intersect acoustic silence with an ASR gap. Keep both breaths.
        for start, end in silences:
            c, d = max(start, a) + .17, min(end, b) - .17
            if d - c >= .34:
                cuts.append(dict(start=round(c, 4), end=round(d, 4),
                                 reason="quiet gap", enabled=True))
                break

    if style == "minimal":
        return cuts, flags, []
    # Only signed, complete numeric tokens followed by a known unit.
    _, moved, _ = keep_map(cuts, words, words[-1]["end"])
    starts = {w["id"]: w["start"] for w in moved}
    last = -10
    for i, w in enumerate(words[:-1]):
        val = w["text"].replace("٫", ".").replace("−", "-")
        unit = norm(words[i + 1]["text"])
        if not re.fullmatch(r"[+-]?\d{1,9}(?:\.\d{1,4})?", val) or unit not in UNITS:
            continue
        if starts[w["id"]] - last < 1.7:
            continue
        events.append(dict(kind="stat", anchor=w["id"], title=unit,
                           value=float(val), duration=1.5, sound="pop"))
        last = starts[w["id"]]
    return cuts, flags, events


def speech_review(raw, words, events):
    """Keep automatic number graphics out of the mix until the audio is checked."""
    proposed = {e["anchor"]: e for e in events if e["kind"] == "stat"}
    flags = []
    for item, word in zip(raw, words, strict=True):
        numeric = any(c.isdigit() for c in word["text"])
        if not numeric and item["probability"] >= .65:
            continue
        flag = dict(reason="verify number" if numeric else "check recognition",
                    anchor=word["id"], text=word["text"], start=word["start"],
                    probability=round(item["probability"], 3))
        if word["id"] in proposed:
            flag["proposal"] = proposed[word["id"]]
        flags.append(flag)
    return flags, [e for e in events if e["kind"] != "stat"]


def keep_map(cuts, words, duration):
    end = math.ceil(duration * FPS - 1e-6)
    require(end > 0, "Recording shorter than one frame")
    intervals = []
    for cut in cuts:
        if not cut.get("enabled", True):
            continue
        a, b = cut["start"], cut["end"]
        require(number(a) and number(b) and 0 <= a < b <= duration, "Cut outside source")
        start, stop = round(a * FPS), end if b == duration else round(b * FPS)
        require(start < stop, "Cut shorter than a frame")
        intervals.append((start, stop))
    keep, cur, out = [], 0, 0
    for a, b in sorted(intervals) + [(end, end)]:
        if a > cur:
            keep.append(dict(first=cur, stop=a, dest=out))
            out += a - cur
        cur = max(cur, b)
    require(keep, "Cuts remove the entire source")
    mapped = []
    prev = 0
    ids = set()
    for w in words:
        a, b, wid = w["start"], w["end"], w["id"]
        require(isinstance(wid, str) and wid and wid not in ids, "Invalid or duplicate word ID")
        require(number(a) and number(b) and prev - .001 <= a < b <= duration and a >= 0,
                f"Bad word timing {wid}")
        ids.add(wid)
        prev = b
        for k, seg in enumerate(keep):
            lo = seg["first"] / FPS
            hi = duration if seg["stop"] == end else seg["stop"] / FPS
            if a >= hi or b <= lo:
                continue
            require(lo <= a and b <= hi, f"Cut crosses word {wid}; move it into a gap")
            shift = (seg["first"] - seg["dest"]) / FPS
            mapped.append(dict(id=wid, group=k, text=display(w["text"]),
                               start=round(a-shift, 6), end=round(min(out/FPS, b-shift), 6)))
            break
    require(mapped, "No retained spoken words")
    return keep, mapped, out


def captions(words, replacements, style):
    # Group only adjacent retained IDs; allow e.g. three spoken letters -> one label.
    by_id = {w["id"]: i for i, w in enumerate(words)}
    merges, used = {}, set()
    for rep in replacements:
        ids = rep["ids"]
        require(ids and not used.intersection(ids) and all(x in by_id for x in ids),
                "Caption correction has missing or reused words")
        i = by_id[ids[0]]
        chunk = words[i:i+len(ids)]
        require([x["id"] for x in chunk] == ids and chunk[0]["group"] == chunk[-1]["group"],
                "Correction crosses a cut or non-adjacent words")
        require(isinstance(rep["text"], str) and rep["text"].strip(), "Empty caption replacement")
        merges[i] = (len(chunk), rep["text"].strip())
        used.update(ids)
    rows, line = [], []
    i = 0
    while i < len(words):
        w = words[i]
        count, label = merges.get(i, (1, w["text"]))
        part = words[i:i+count]
        item = dict(text=label, start=w["start"], end=part[-1]["end"],
                    ids=[p["id"] for p in part])
        if line and (words[i-1]["group"] != w["group"] or line[-1]["text"].endswith(ENDING)
                     or item["start"] - line[-1]["end"] > .42
                     or len(line) >= (3 if style == "energetic" else 5)
                     or sum(len(t["text"]) + 1 for t in line) + len(label) > 29):
            rows.append(line)
            line = []
        line.append(item)
        i += count
    rows.append(line)
    return [dict(start=g[0]["start"], end=g[-1]["end"], words=g) for g in rows]


def validate_event(e):
    kind = e["kind"]
    require(kind in ("keyword", "stat", "chart", "compare", "step", "inset", "focus", "zoom"),
            "Unknown visual event")
    require(e.get("sound") in (None, "click", "pop", "swish"), "Unknown effect")
    require(isinstance(e.get("title", ""), str), "Invalid title")
    if kind == "chart":
        items = e["items"]
        require(2 <= len(items) <= 4 and e.get("unit"), "Chart needs 2–4 values and a unit")
        for item in items:
            require(item.get("unit", e["unit"]) == e["unit"] and number(item["value"])
                    and isinstance(item["label"], str), "Check chart units, values and labels")
    elif kind == "stat":
        require(number(e["value"]), "Invalid stat")
    elif kind == "compare":
        require(all(isinstance(e.get(x), str) and e[x] for x in ("left", "right")), "Missing comparison text")
    elif kind in ("inset", "focus"):
        require(isinstance(e.get("file"), str) and e["file"], "Use a local still or video")
        for key in ("x", "y"):
            v = e.get(key, .5)
            require(number(v) and 0 <= v <= 1, "Expected normalized coordinates")
    elif kind in ("keyword", "step"):
        require(e.get("title"), "Missing event title")
    elif kind == "zoom":
        require(number(e.get("scale", 1.1)) and 1 < e.get("scale", 1.1) <= 1.3, "Zoom must be 1–1.3")


def compile_plan(project):
    source = project["source"]
    style = project["style"]
    require(style in STYLES and project["schema"] == 1, "Unknown style or plan version")
    require(project.get("caption_position", "bottom") in ("top", "bottom"), "Bad caption position")
    keeps, words, frames = keep_map(project["cuts"], project["words"], source["duration"])
    mapped = {w["id"]: w for w in words}
    events, warnings = [], []
    for raw in project["events"]:
        validate_event(raw)
        word = mapped.get(raw["anchor"])
        if not word:
            warnings.append("Skipped event on missing word " + str(raw["anchor"]))
            continue
        length = raw.get("duration", 1.6)
        require(number(length) and length > 0, "Bad event duration")
        end = min(frames/FPS, word["start"] + length)
        require(end - word["start"] >= 1/FPS, "Event too short to render")
        events.append({**raw, "start": word["start"], "end": end})
    events.sort(key=lambda x: x["start"])
    for zoom in (True, False):
        lane = [e for e in events if (e["kind"] == "zoom") == zoom]
        for a, b in zip(lane, lane[1:]):
            require(b["start"] >= a["end"] - 1e-6, f"Overlapping events at {b['anchor']}")
    return dict(keeps=keeps, words=words, fps=FPS, frames=frames, events=events, style=style,
                position=project.get("caption_position", "bottom"), warnings=warnings,
                captions=captions(words, project.get("corrections", []), style))


def srt(groups):
    def stamp(t):
        secs, ms = divmod(round(t * 1000), 1000)
        mins, s = divmod(secs, 60)
        h, m = divmod(mins, 60)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
    lines = []
    for i, group in enumerate(groups, 1):
        line = " ".join(x["text"] for x in group["words"])
        line = re.sub(r"[a-zA-Z][a-zA-Z0-9._+#:/-]*", lambda m: "\u2066"+m[0]+"\u2069", line)
        lines += [str(i), stamp(group["start"])+" --> "+stamp(group["end"]), "\u200f"+line, ""]
    return "\n".join(lines)
