"""Editorial decisions, keeps and display timing. All source times are seconds."""
from itertools import chain
import math
import re
import unicodedata

from looks import BOOK, STYLES

FPS = 30
SUBJECT_FX = ("blur", "mono", "dim", "solid", "outline", "glow")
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


def latin_token(text):
    return bool(re.search("[a-zA-Z]", text) and not re.search(r"[\u0621-\u063a\u0641-\u064aپچژگکی]", text))


def format_tokens(words, locked=()):
    """Attach direction after cuts and again after authored corrections."""
    for i, word in enumerate(words):
        text = word["text"]
        before = words[i-1] if i else None
        after = words[i+1] if i+1 < len(words) else None
        group = word.get("group", word.get("segment"))
        version = (before and before.get("ltr")
                   and before.get("group", before.get("segment")) == group
                   and not before["text"].endswith(ENDING)
                   and word["start"]-before["end"] <= .42
                   and re.fullmatch(r"[0-9]+(?:[.][0-9]+)*[،؛؟.,!?]?", text)
                   and not (after and norm(after["text"]) in UNITS))
        if latin_token(text) or version:
            word["ltr"] = True
        elif i not in locked:
            word["text"] = display(text)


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
        events.append(dict(kind="stat", origin="suggestion", anchor=w["id"], title=unit,
                           value=float(val), duration=1.5, sound="pop"))
        last = starts[w["id"]]
    return cuts, flags, events


def quantitative(text):
    return any(c.isdigit() for c in text) or norm(text) in {
        "درصد", "میلیون", "میلیارد", "هزار", "صد", "ده", "بیست", "سی",
        "چهل", "پنجاه", "شصت", "هفتاد", "هشتاد", "نود",
        "یازده", "دوازده", "سیزده", "چهارده", "پانزده", "شانزده", "هفده",
        "هجده", "نوزده", "دویست", "سیصد", "چهارصد", "پانصد", "ششصد",
        "هفتصد", "هشتصد", "نهصد"}


def speech_review(raw, words, events):
    """Keep automatic number graphics out of the mix until the audio is checked."""
    proposed = {e["anchor"]: e for e in events if e["kind"] == "stat"}
    flags = []
    for item, word in zip(raw, words, strict=True):
        numeric = quantitative(word["text"])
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
    require(number(duration) and duration > 0, "source.duration باید عدد مثبت و متناهی باشد.")
    require(isinstance(cuts, list), "cuts باید فهرست برش‌ها باشد.")
    require(isinstance(words, list) and words, "words باید فهرست واژه‌های زمان‌دار باشد.")
    end = math.ceil(duration * FPS - 1e-6)
    require(end > 0, "Recording shorter than one frame")
    intervals = []
    for index, cut in enumerate(cuts):
        field = f"cuts[{index}]"
        require(isinstance(cut, dict), f"{field} باید یک شیء باشد.")
        enabled = cut.get("enabled", True)
        require(type(enabled) is bool, f"{field}.enabled باید مقدار منطقی true یا false باشد.")
        a, b = cut.get("start"), cut.get("end")
        require(number(a) and 0 <= a < duration, f"{field}.start بیرون بازه یا نامعتبر است.")
        require(number(b) and a < b <= duration, f"{field}.end باید پس از شروع و در محدودهٔ منبع باشد.")
        start, stop = round(a * FPS), end if b == duration else round(b * FPS)
        require(start < stop, f"{field} کوتاه‌تر از یک قاب است.")
        if enabled:
            intervals.append((start, stop))
    keep, cur, out = [], 0, 0
    for a, b in sorted(intervals) + [(end, end)]:
        if a > cur:
            keep.append(dict(first=cur, stop=a, dest=out))
            out += a - cur
        cur = max(cur, b)
    require(keep, "cuts تمام فایل را حذف می‌کند.")
    mapped = []
    prev = 0
    ids = set()
    for i, w in enumerate(words):
        require(isinstance(w,dict) and isinstance(w.get("text"),str) and w["text"].strip(),
                f"words[{i}].text نامعتبر است.")
        a, b, wid = w.get("start"), w.get("end"), w.get("id")
        require(isinstance(wid, str) and wid.strip() and wid not in ids, f"words[{i}].id نامعتبر یا تکراری است.")
        require(number(a) and number(b) and prev - .001 <= a < b <= duration and a >= 0,
                f"words[{i}] زمان واژهٔ {wid} نامعتبر است.")
        ids.add(wid)
        prev = b
        for k, seg in enumerate(keep):
            lo = seg["first"] / FPS
            hi = duration if seg["stop"] == end else seg["stop"] / FPS
            if a >= hi or b <= lo:
                continue
            if not (lo <= a and b <= hi):
                point = seg["first"] if a < lo else seg["stop"]
                index = next(j for j, cut in enumerate(cuts) if cut.get("enabled",True)
                             and point in (round(cut["start"]*FPS),round(cut["end"]*FPS)))
                raise ValueError(f"cuts[{index}] از میان واژهٔ {wid} می‌گذرد. مرز برش را به مکث منتقل کنید.")
            shift = (seg["first"] - seg["dest"]) / FPS
            mapped.append(dict(id=wid, group=k, text=w["text"],
                               start=round(a-shift, 6), end=round(min(out/FPS, b-shift), 6)))
            break
    require(mapped, "cuts همهٔ واژه‌ها را حذف می‌کند.")
    format_tokens(mapped)
    return keep, mapped, out


def captions(words, replacements, style, originals=None):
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
    items, locked = [], set()
    i = 0
    while i < len(words):
        w = words[i]
        count, label = merges.get(i, (1, w["text"]))
        if i in merges:
            locked.add(len(items))
        elif originals:
            label = originals[w["id"]]
        part = words[i:i+count]
        item = dict(text=label, start=w["start"], end=part[-1]["end"],
                    ids=[p["id"] for p in part], segment=w["group"])
        items.append(item)
        i += count
    format_tokens(items, locked)
    rows, line = [], []
    i = 0
    while i < len(items):
        item = items[i]
        # Keep a short product name and its version in the same caption.
        chunk = [item]
        length = len(item["text"])
        i += 1
        while i<len(items) and item.get("ltr") and items[i].get("ltr"):
            prev, nxt = chunk[-1], items[i]
            if (length+len(nxt["text"])+1>29 or prev["segment"]!=nxt["segment"] or prev["text"].endswith(ENDING)
                    or nxt["start"]-prev["end"]>.42):
                break
            length += len(nxt["text"])+1
            chunk.append(nxt)
            i += 1
        if line and (line[-1]["segment"] != item["segment"] or line[-1]["text"].endswith(ENDING)
                     or item["start"] - line[-1]["end"] > .42
                     or len(line)+len(chunk) > BOOK[style]["words"]
                     or sum(len(t["text"]) + 1 for t in line) + length > 29):
            rows.append(line)
            line = []
        line.extend(chunk)
    rows.append(line)
    return [dict(start=g[0]["start"], end=g[-1]["end"], words=g) for g in rows]


def rephrase(groups, phrases, source):
    """Rebuild authored lines in edit time without crossing gaps or turning a lost ID into another."""
    require(isinstance(phrases, list) and all(isinstance(g, list) and g for g in phrases),
            "Use nonempty phrase lists of word IDs")
    require(list(chain.from_iterable(phrases)) == [w["id"] for w in source],
            "Phrases must cover source IDs once in reading order")
    index = {wid: i for i, ids in enumerate(phrases) for wid in ids}
    rows = []
    for group in groups:
        for item in group["words"]:
            first, last = item["ids"][0], item["ids"][-1]
            require(index[first] == index[last], "Display correction crosses an authored break")
            if not rows or rows[-1][0] != index[first] or rows[-1][1] != item["segment"]:
                rows.append((index[first], item["segment"], []))
            rows[-1][2].append(item)
    return [dict(start=r[0]["start"], end=r[-1]["end"], words=r) for _, _, r in rows]


def validate_event(e):
    kind = e["kind"]
    require(kind in ("keyword", "stat", "chart", "compare", "step", "inset", "focus", "zoom",
                    "illustration", "backdrop", "board", "subject"),
            "Unknown visual event")
    require(e.get("sound") in (None, "click", "pop", "swish", "tick", "tap", "paper"), "Unknown effect")
    require(isinstance(e.get("title", ""), str), "Invalid title")
    if kind == "illustration":
        require(e.get("title") and e.get("icon") in
                ("clock", "search", "bolt", "steps", "note", "mail", "tools", "compare"),
                "Choose a supported illustration and title")
        require(isinstance(e.get("detail", ""), str), "Invalid illustration detail")
    elif kind == "subject":
        require(e.get("effect") in SUBJECT_FX, "Unknown subject effect")
        strength, fade = e.get("strength", 1), e.get("fade", .12)
        require(number(strength) and 0 < strength <= 1, "Use a strength in (0, 1]")
        require(number(fade) and 0 <= fade <= 2, "Fade must be between 0 and 2 seconds")
        if "color" in e:
            require(e["effect"] in ("solid","outline","glow") and isinstance(e["color"], str)
                    and re.fullmatch(r"#[a-fA-F0-9]{6}", e["color"]), "Invalid subject color")
    elif kind == "backdrop":
        require(e.get("title") and len(e["title"]) <= 15, "Use a short background title")
    elif kind == "chart":
        items = e["items"]
        require(2 <= len(items) <= 4 and e.get("unit"), "Chart needs 2–4 values and a unit")
        for item in items:
            require(item.get("unit", e["unit"]) == e["unit"] and number(item["value"])
                    and isinstance(item["label"], str), "Check chart units, values and labels")
    elif kind == "stat":
        require(number(e["value"]), "Invalid stat")
    elif kind == "compare":
        require(all(isinstance(e.get(x), str) and e[x] for x in ("left", "right")), "Missing comparison text")
    elif kind in ("inset", "focus", "board"):
        if kind == "board":
            region = e["region"]
            require(isinstance(region, list) and len(region) == 4 and all(number(v) for v in region),
                    "Expected board region [left, top, width, height]")
            x, y, w, h = region
            require(0 <= x and 0 <= y and w >= .03 and h >= .03 and x+w <= 1 and y+h <= 1,
                    "Board region outside source")
            require(e.get("label"), "Board needs a label")
        else:
            require(isinstance(e.get("file"), str) and e["file"], "Use a local still or video")
            require(number(e.get("offset",0)) and e.get("offset",0) >= 0,
                    "offset باید زمان شروع نامنفی در فایل مکمل باشد.")
        if "label" in e:
            require(isinstance(e["label"], str) and e["label"].strip(), "Use a short insert label")
        for key in ("x", "y"):
            v = e.get(key, .5)
            require(number(v) and 0 <= v <= 1, "Expected normalized coordinates")
    elif kind in ("keyword", "step"):
        require(e.get("title"), "Missing event title")
    elif kind == "zoom":
        require(number(e.get("scale", 1.1)) and 1 < e.get("scale", 1.1) <= 1.3, "Zoom must be 1–1.3")


def camera_path(points, keeps, duration, *, resolved=False):
    """Remap validated source keyframes to retained frames. Reset at each edit."""
    from bisect import bisect_right
    require(isinstance(points, list) and (resolved or len(points) <= 300), "Expected at most 300 tracking points")
    if not points:
        return []
    frames, positions = [], []
    for row in points:
        frame, x = row["frame"], row["focus_x"]
        require(type(frame) is int and 0 <= frame < math.ceil(duration*FPS)
                and (not frames or frame > frames[-1]) and number(x) and 0 <= x <= 1,
                "Invalid tracking keyframe")
        frames.append(frame)
        positions.append(x)

    def at(f):
        i = bisect_right(frames, f)
        if i in (0, len(frames)):
            return positions[0 if not i else -1]
        a, b = frames[i-1:i+1]
        return positions[i-1]+(positions[i]-positions[i-1])*(f-a)/(b-a)

    resolved = []
    for span in keeps:
        a, b = span["first"], span["stop"]-1
        for f in sorted({a, b, *(n for n in frames if a < n < b)}):
            resolved.append(dict(frame=f-a+span["dest"], focus_x=round(at(f), 6)))
    return resolved


def composition(project):
    orientation = project.get("orientation", "portrait")
    require(orientation in ("portrait","landscape"), "Invalid orientation")
    options = project.get("composition", {})
    require(isinstance(options,dict) and set(options) <= {"enabled","speaker_percent","speaker_position","ranges","grouped"},
            "Invalid composition options")
    enabled = options.get("enabled",False)
    share = options.get("speaker_percent",50)
    side = options.get("speaker_position","right" if orientation=="landscape" else "top")
    require(type(enabled) is bool, "Invalid composition.enabled")
    require(type(share) is int and 40 <= share <= 60, "speaker_percent must be an integer from 40 to 60")
    require(side in (("top","bottom","left","right") if orientation=="landscape" else ("top","bottom")),
            "Use top or bottom in portrait. Landscape also accepts left and right.")
    require(type(options.get("grouped",False)) is bool,"Invalid composition.grouped")
    require("ranges" not in options or not options.get("grouped"),"Choose ranges or automatic grouping")
    return orientation, dict(options,enabled=enabled,speaker_percent=share,speaker_position=side)


def regions(orientation, options):
    """Design coordinates shared by both renderers. Only the final encode rounds to even pixels."""
    w,h = (1920,1080) if orientation=="landscape" else (1080,1920)
    side = options["speaker_position"]
    vertical = side in ("top","bottom")
    total = h if vertical else w
    extent = 2*round(total*options["speaker_percent"]/200)
    def rect(offset,size):
        if vertical:
            return dict(x=0,y=offset,w=w,h=size)
        return dict(x=offset,y=0,w=size,h=h)
    if side in ("top","left"):
        return rect(0,extent),rect(extent,total-extent)
    return rect(total-extent,extent),rect(0,total-extent)


def compose_events(project, events, warnings, orientation, options):
    speaker, panel = regions(orientation,options)
    for e in events:
        if "content_box" in e:
            continue
        if e["kind"] in ("zoom","subject","backdrop"):
            continue
        if options["enabled"] and not ("ranges" in options or options.get("grouped")) and e.get("split",True):
            if any(z["kind"] in ("zoom","subject") and z["start"] < e["end"] and
                   z["end"] > e["start"] for z in events):
                warnings.append(f"نمای دونیمه در {e['anchor']} به علت تداخل با حرکت یا افکت سوژه اجرا نشد.")
            else:
                e["panel"] = panel
        if e["kind"] in ("board","inset","focus"):
            if "panel" in e:
                box = panel
                compact = box["h"] <= 650
                margin = 24 if compact else 52
                reserved = 164 if compact else 265
                usable = box["h"] - reserved - margin
                h = usable - (92 if e.get("label") else 0)
                w = min(box["w"]-2*margin,round(h*2.15))
                e["box"] = dict(x=box["x"]+(box["w"]-w)//2, y=box["y"]+margin,w=w,h=h)
            elif orientation=="landscape":
                e["box"] = dict(x=480,y=390 if project.get("caption_position")=="top" else 60,
                                w=960,h=500)
            else:
                e["box"] = insert_box(project, e.get("label"))
    return speaker


def insert_box(project, label):
    """Use one 1080 x 1920 design rectangle in the compositor and browser."""
    lower = project.get("layout") == "lower"
    y = 820 if lower else 947 if project.get("caption_position") == "top" else 225
    h, w = (396, 864) if label else (499.2, 864)
    if label and lower:
        bounds = project.get("framing", {}).get("face_bounds")
        bottom = .46 if not bounds or project.get("fit") == "contain" else bounds[3]
        require(number(bottom) and 0 <= bottom <= 1, "Invalid face bounds")
        y = max(y, math.ceil(1920*bottom)+24)
        h = min(h, 1230-y)
        require(h >= 134, "Not enough space below face for a labeled inset. Change layout.")
        w = round(h*864/396)
    return dict(y=y, w=w, h=h)


def validate_events(events, words):
    require(isinstance(events, list), "events باید فهرست رویدادها باشد.")
    ids = {w["id"] for w in words}
    for i, event in enumerate(events):
        field = f"events[{i}]"
        require(isinstance(event,dict), f"{field} نامعتبر است.")
        anchor = event.get("anchor")
        require(isinstance(anchor,str) and anchor in ids,
                f"{field}.anchor به واژهٔ شناخته‌شده اشاره نمی‌کند: {anchor}")
        length = event.get("duration",1.6)
        require(number(length) and length>0, f"{field}.duration باید مثبت باشد.")
        if "verified" in event:
            require(type(event["verified"]) is bool, f"{field}.verified باید مقدار منطقی باشد.")
        validate_event(event)


def build_timeline(project):
    """Map a validated event list. Public callers use compile_plan for editorial review first."""
    source = project["source"]
    orientation, options = composition(project)
    style = project["style"]
    require(style in STYLES and type(project.get("schema")) is int and project["schema"] == 1, "Unknown style or plan version")
    require(project.get("caption_position", "bottom") in ("top", "bottom"), "Bad caption position")
    keeps, words, frames = keep_map(project.get("cuts"), project.get("words"), source["duration"])
    tracking = camera_path(project.get("tracking", []), keeps, source["duration"])
    require(not tracking or orientation=="portrait", "Portrait tracking cannot be reused for landscape")
    require(not tracking or project.get("fit", "crop") == "crop", "Clear tracking before using contain")
    mapped = {w["id"]: w for w in words}
    events, warnings = [], []
    # A fully removed correction becomes dormant. A partially removed merge
    # cannot safely be attached to a subset of its original words.
    corrections = project.get("corrections", [])
    require(isinstance(corrections,list), "corrections باید فهرست اصلاحات باشد.")
    applicable = []
    original = {w["id"] for w in project["words"]}
    for index, row in enumerate(corrections):
        ids = row.get("ids") if isinstance(row,dict) else None
        require(isinstance(ids,list) and ids and all(isinstance(s,str) and s in original for s in ids),
                f"corrections[{index}].ids نامعتبر است.")
        if not any(wid in mapped for wid in ids):
            warnings.append(f"اصلاح متن {ids[0]} در بازهٔ حذف‌شده قرار دارد.")
            continue
        require(all(wid in mapped for wid in ids), f"corrections[{index}] از مرز برش می‌گذرد.")
        applicable.append(row)
    groups = captions(words, applicable, style, {w["id"]:w["text"] for w in project["words"]})
    if project.get("phrases") is not None:
        groups = rephrase(groups, project["phrases"], project["words"])
    settings=project.get("settings",{})
    if "settings" in project:
        from brief import validate, triggers
        settings=validate(settings)
        permitted=triggers(groups,settings["phrases"])
    validate_events(project.get("events"), project["words"])
    for raw in project["events"]:
        word = mapped.get(raw["anchor"])
        if not word:
            warnings.append(f"رویداد واژهٔ {raw['anchor']} به علت برش کنار گذاشته شد.")
            continue
        if not settings.get("allow_zoom",True) and raw["kind"]=="zoom":
            warnings.append(f"نمای نزدیک {raw['anchor']} طبق تنظیمات کنار گذاشته شد.")
            continue
        if (settings.get("direction")=="restricted" and raw["kind"]!="subject"
                and raw["anchor"] not in permitted):
            warnings.append(f"رویداد {raw['anchor']} خارج از عبارت‌های انتخاب‌شده بود.")
            continue
        if not settings.get("sound_effects",True) and raw.get("sound"):
            raw={k:v for k,v in raw.items() if k!="sound"}
        length = raw.get("duration", 1.6)
        end = min(frames/FPS, word["start"] + length)
        if options["enabled"] and raw.get("split",True) and raw["kind"] not in ("zoom","subject","backdrop"):
            span = keeps[word["group"]]
            end = min(end,(span["dest"]+span["stop"]-span["first"])/FPS)
        require(end - word["start"] >= 1/FPS, "Event too short to render")
        require(type(raw.get("split",True)) is bool,"Invalid event split switch")
        # Layout, timing and preview state always come from this compilation.
        fresh={k:v for k,v in raw.items() if k not in
               ("panel","box","slot","content_box","phase_start","phase_end","skip_frames","full_end","full_start")}
        events.append({**fresh, "start": word["start"], "end": end})
    events.sort(key=lambda x: x["start"])
    intervals={}
    if "ranges" in options or options.get("grouped"):
        from panels import compile_ranges
        intervals["panels"]=compile_ranges(project,events,words,warnings,orientation,options)
    def track(e):
        return e["kind"] if e["kind"] in ("subject","zoom") else "second" if e.get("slot")==1 else "graphic"
    for channel in ("subject", "zoom", "graphic","second"):
        lane = [e for e in events if track(e) == channel]
        for a, b in zip(lane, lane[1:]):
            require(b["start"] >= a["end"] - 1e-6, f"Overlapping events at {b['anchor']}")
    layout = project.get("layout", "classic")
    require(layout in ("classic", "lower"), "Unknown layout")
    require(layout!="lower" or orientation=="portrait", "Use classic layout in landscape")
    position = project.get("caption_position", "bottom")
    require(layout != "lower" or position == "bottom", "Lower layout uses bottom captions")
    motion = project.get("motion", BOOK[style]["motion"])
    require(motion in ("color", "lift", "underline"), "Unknown caption motion")
    accent = project.get("accent")
    if accent is None:
        accent = BOOK[style]["accent"]
    require(accent is None or (isinstance(accent, str) and re.fullmatch(r"#[a-fA-F0-9]{6}", accent)),
            "Use a six-digit hex accent")
    for e in events:
        if e["kind"] == "subject":
            require(project.get("fit", "crop") == "crop", "Subject effects require crop framing")
        if e["kind"] in ("subject","backdrop"):
            require(orientation=="portrait","Portrait masks require portrait output")
        if e["kind"] == "backdrop":
            require(position == "bottom" and project.get("fit", "crop") == "crop",
                    "Backdrop needs crop framing and bottom captions")
            require(not any(z["kind"] == "zoom" and z["start"] < e["end"] and
                            z["end"] > e["start"] for z in events), "Backdrop crosses a zoom")
    speaker = compose_events(project,events,warnings,orientation,options)
    if layout == "lower" or project.get("phrases"):
        for i, g in enumerate(groups):
            stop = groups[i+1]["start"] if i+1 < len(groups) else frames/FPS
            if i+1 == len(groups) or g["words"][-1]["segment"] == groups[i+1]["words"][0]["segment"]:
                g["end"] = min(stop, round(g["end"]+.23, 6))
    return dict(**intervals,keeps=keeps, words=words, fps=FPS, frames=frames, events=events, style=style,
                orientation=orientation,composition=options,speaker_box=speaker if options["enabled"] else None,
                caption_mode=settings.get("captions","synced"),
                cue_spacing=project.get("cue_spacing",BOOK[style]["spacing"]),
                position=project.get("caption_position", "bottom"), warnings=warnings,
                captions=groups, tracking=tracking, layout=layout, motion=motion, accent=accent)


def compile_plan(project):
    # The director uses build_timeline to place events without recursively
    # compiling a second set of editorial decisions.
    from direction import resolve_project
    return resolve_project(project)[1]


def srt(groups):
    def stamp(t):
        secs, ms = divmod(round(t * 1000), 1000)
        mins, s = divmod(secs, 60)
        h, m = divmod(mins, 60)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
    lines = []
    for i, group in enumerate(groups, 1):
        runs = []
        for word in group["words"]:
            ltr = word.get("ltr", latin_token(word["text"]))
            if not runs or runs[-1][0] != ltr:
                runs.append((ltr, []))
            runs[-1][1].append(word["text"])
        if len(runs) == 1 and runs[0][0] and len(runs[0][1]) > 1:
            line = "\u200e"+" ".join(runs[0][1])
        else:
            line = "\u200f"+" ".join(("\u2066"+" ".join(parts)+"\u2069") if ltr else " ".join(parts)
                                      for ltr, parts in runs)
        lines += [str(i), stamp(group["start"])+" --> "+stamp(group["end"]), line, ""]
    return "\n".join(lines)
