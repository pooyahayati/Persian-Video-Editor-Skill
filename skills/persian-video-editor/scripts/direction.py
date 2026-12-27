"""Persian semantic shot selection. Deterministic, source-linked, and usable without media."""
from pathlib import PurePosixPath, PureWindowsPath
import re

from editorial import RULES, describe, passages
from looks import BOOK
from timeline import FPS, UNITS, compile_plan, norm, number, require, validate_event


ORDINALS = ("اول", "دوم", "سوم", "چهارم", "پنجم", "ششم", "هفتم", "هشتم", "نهم", "دهم")
CORRECTION = {"تصحیح", "ببخشید", "اصلاح", "منظورم", "اشتباه", "البته", "درواقع", "یعنینه"}
RISK = {"نیست", "نیستش", "نکرد", "نشد", "نبود", "نده", "نداره", "ندارد", "نداریم",
        "نه", "نکنید", "هرگز", "تقریبا", "شایعه", "شاید", "ظاهرا", "حدود", "مگر"}


def numeric(word):
    token = word.strip("،؛؟!,").replace("−", "-").replace("٫", ".")
    if re.fullmatch(r"[+-]?\d{1,9}(?:\.\d{1,4})?", token):
        return float(token)
    return None


def catalog(rows):
    require(isinstance(rows, list), "visuals must be a list")
    result = []
    for row in rows:
        trigger, cue = row["match"], row["event"]
        require(isinstance(trigger, str) and trigger.strip() and isinstance(cue, dict),
                "A visual needs a trigger phrase and an event")
        require(cue.get("kind") in ("inset", "focus", "board"), "Invalid visual type")
        validate_event(cue)
        if cue["kind"] != "board":
            file = cue["file"]
            require(not PurePosixPath(file).is_absolute() and not PureWindowsPath(file).anchor
                    and ".." not in PureWindowsPath(file).parts and ":" not in file,
                    "Use project-relative visual paths")
        terms = [norm(t) for t in trigger.split()]
        require(all(terms), "Use nonempty visual keywords")
        result.append((terms, {k: v for k,v in cue.items()
                              if k in ("kind","file","label","region","x","y","sound")}))
    return sorted(result, key=lambda row: -len(row[0]))


def select(part, visuals):
    """Return one cue with its anchor offset, intent, and any reason to defer."""
    text = [w["text"] for w in part]
    keys = [norm(t) for t in text]
    # Do not infer derived values, incompatible scales or implied units.
    values = [(i, numeric(t)) for i,t in enumerate(text) if numeric(t) is not None]
    if len(values) == 2:
        (i, a), (j, b) = values
        if (i > 0 and j == i+3 and j+1 < len(keys) and keys[i-1] == "از"
                and keys[i+2] == "به" and keys[i+1] == keys[j+1] in UNITS):
            return "change", j, dict(kind="chart", title="تغییر مقدار", unit=keys[i+1],
                                     items=[dict(label="از", value=a),dict(label="به", value=b)]), None
    if len(values) == 1:
        i, value = values[0]
        if i+1 < len(keys) and keys[i+1] in UNITS:
            return "measure", i, dict(kind="stat", title=keys[i+1], value=value), None
    for terms, event in visuals:
        for i in range(len(keys)-len(terms)+1):
            if keys[i:i+len(terms)] == terms:
                return "demonstration", i, event, None
    for i, key in enumerate(keys[:-1]):
        if key in ("قدم", "مرحله", "مرحلهی", "گام"):
            ordinal = keys[i+1]
            if ordinal in ORDINALS or re.fullmatch(r"[۰-۹]{1,2}", ordinal):
                label = " ".join(text[i+2:]).strip(" ،.؛")
                if not label or len(label) > 30:
                    label = key.replace("مرحلهی", "مرحله")
                return "procedure", i, dict(kind="step", title=label, index=ordinal, sound="tick"), None
    if "یعنی" in keys:
        i = keys.index("یعنی")
        if 0 < i <= 4 and i+1 < len(keys):
            term = " ".join(text[:i]).strip(" ،.؛")
            if term and len(term) <= 23:
                return "definition", 0, dict(kind="keyword", title=term), None
    for i in range(1,len(keys)-2):
        if keys[i:i+2] == ["در","برابر"]:
            a = " ".join(text[:i]).strip(" ،.؟")
            b = " ".join(text[i+2:]).strip(" ،.؟")
            if a and b and max(len(a),len(b)) <= 21:
                return "comparison", 0, dict(kind="compare", right=a, left=b), None
    if "یا" in keys:
        i = keys.index("یا")
        left, right = (" ".join(t).strip(" .،؟?") for t in (text[:i], text[i+1:]))
        if left and right and max(len(left),len(right)) <= 21:
            return "alternatives", 0, dict(kind="compare", right=left, left=right), "confirm alternatives"
    if text[-1].endswith(("؟","?")):
        return "question", 0, dict(kind="zoom", scale=1.055), "confirm framing"
    for i, key in enumerate(keys):
        for matches, title, icon, sound in RULES:
            match = next((s for s in matches if [norm(w) for w in s.split()]
                          == keys[i:i+len(s.split())]), None)
            if match:
                cue = dict(kind="illustration", icon=icon,
                           title=match if icon in ("clock","steps") else title)
                if sound:
                    cue["sound"] = sound
                return "explanation", i, cue, None
    if keys[0] in ("بنابراین", "نتیجه", "جمعبندی", "خلاصه", "پس"):
        return "conclusion", 0, dict(kind="keyword", title="جمع‌بندی"), None
    return "speaker", 0, None, "no supported visual evidence"


def direct_project(data, mode, spacing=None):
    """Rebuild only director-authored cues. Manual decisions always have priority."""
    require(mode in ("suggest", "auto"), "Unknown direction mode")
    style = BOOK[data["style"]]
    spacing = data.get("reference", {}).get("cue_spacing", style["spacing"]) if spacing is None else spacing
    require(number(spacing) and 1 <= spacing <= 30, "Invalid cue spacing")
    manual = [event for event in data["events"] if event.get("origin") != "director"]
    base = dict(data, events=manual)
    plan = compile_plan(base)
    visuals = catalog(data.get("visuals", []))
    # Caption corrections may join multiple tokens. Keep the original word span.
    words = [dict(id=w["ids"][0], last=w["ids"][-1], text=w["text"], group=w["segment"],
                  start=w["start"], end=w["end"]) for line in plan["captions"] for w in line["words"]]
    parts = list(passages(words))
    existing = [(e["start"],e["end"]) for e in plan["events"] if e["kind"] != "subject"]
    last_time, last_sound, last_keys = -60., -60., {}
    accepted, decisions = [], []
    for index, part in enumerate(parts):
        beat = describe(part)
        keys = [norm(w["text"]) for w in part]
        intent, offset, cue, caution = select(part, visuals)
        t = part[offset]["start"]
        record = dict(first=part[0]["id"], last=part[-1]["last"], excerpt=beat["excerpt"],
                      roles=beat["roles"], intent=intent, at=t)
        decisions.append(record)
        if cue is None:
            record.update(status="hold", reason=caution)
            continue
        reasons = []
        if caution:
            reasons.append(caution)
        if data.get("transcript_source") not in ("supplied", "aligned", "reviewed"):
            reasons.append("verify transcript")
        if any(role in beat["roles"] for role in ("contrast","qualification","question")):
            reasons.append("preserve context")
        if any(k in RISK or k in CORRECTION or k.startswith(("نمی","نباید","نفرست","نکن","نذار","نخواه","نخور","نگیر","نباش","نرو","ندار")) for k in keys):
            reasons.append("negation or correction")
        if "quantity" in beat["roles"] and (intent != "procedure" or
                any(any(c.isdigit() for c in k) and j != offset+1 for j,k in enumerate(keys))
                or any(k in UNITS for k in keys)):
            reasons.append("verify quantities and units")
        if index+1 < len(parts) and parts[index+1][0]["group"] == part[-1]["group"]:
            following = parts[index+1]
            if any(norm(w["text"]) in CORRECTION | {"نه","اما"} for w in following[:2]):
                reasons.append("possible correction in next passage")
        if data["style"] == "minimal":
            reasons.append("minimal style")
        # A cue never survives a cut or runs into the next thought.
        boundary = plan["keeps"][part[0]["group"]]
        stop = (boundary["dest"]+boundary["stop"]-boundary["first"])/FPS
        if index+1 < len(parts):
            stop = min(stop, parts[index+1][0]["start"])
        duration = min(2.8 if cue["kind"] in ("chart","board","focus","inset") else 2.1, stop-t)
        if duration < .85 or any(t < b+.25 and t+duration+.25 > a for a,b in existing):
            record.update(status="hold", reason="insufficient time or manual cue")
            continue
        key = (cue["kind"], cue.get("icon"), cue.get("title"), cue.get("file"))
        if t-last_time < spacing or t-last_keys.get(key,-60.) < 9:
            record.update(status="hold", reason="spacing or repetition")
            continue
        event = dict(cue, anchor=part[offset]["id"], duration=round(duration,6), origin="director")
        if t-last_sound < style["sound_gap"]:
            event.pop("sound", None)
        validate_event(event)
        record["proposal"] = event
        if reasons:
            record.update(status="review", reason=", ".join(reasons))
        else:
            record.update(status="selected" if mode == "auto" else "suggested",
                          reason="matched "+intent)
            last_time = last_keys[key] = t
            if event.get("sound"):
                last_sound = t
            if mode == "auto":
                accepted.append(event)
    result = dict(base, direction=decisions, director=mode, events=manual+accepted)
    compile_plan(result)
    return result
