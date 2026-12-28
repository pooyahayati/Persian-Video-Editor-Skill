"""Persian semantic shot selection. Deterministic, source-linked, and usable without media."""
from pathlib import PurePosixPath, PureWindowsPath
import hashlib
import json
import re

from editorial import RULES, describe, direct, language_review, negated, passages
from looks import BOOK
from timeline import FPS, UNITS, build_timeline, norm, number, require, validate_event, validate_events


ORDINALS = ("اول", "دوم", "سوم", "چهارم", "پنجم", "ششم", "هفتم", "هشتم", "نهم", "دهم")
CORRECTION = {"تصحیح", "ببخشید", "اصلاح", "منظورم", "اشتباه", "البته", "درواقع", "یعنینه"}
RISK = {"نیست", "نیستش", "نکرد", "نشد", "نبود", "نده", "نداره", "ندارد", "نداریم",
        "نه", "نکنید", "هرگز", "تقریبا", "شایعه", "شاید", "ظاهرا", "حدود", "مگر"}


def numeric(word):
    token = word.strip("،؛؟!,").replace("−", "-").replace("٫", ".")
    if re.fullmatch(r"[+-]?\d{1,9}(?:\.\d{1,4})?", token):
        return float(token)
    return None


ONES = "صفر یک دو سه چهار پنج شش هفت هشت نه ده یازده دوازده سیزده چهارده پانزده شانزده هفده هجده نوزده"
TENS = "بیست سی چهل پنجاه شصت هفتاد هشتاد نود"
HUNDREDS = "صد دویست سیصد چهارصد پانصد ششصد هفتصد هشتصد نهصد"
CARDINALS = {k:i for i,k in enumerate(ONES.split())}
CARDINALS.update({k:i*10 for i,k in enumerate(TENS.split(), 2)})
CARDINALS.update({k:i*100 for i,k in enumerate(HUNDREDS.split(), 1)})


def amount(tokens):
    """Parse only complete signed literals or an unambiguous spoken integer up to 999."""
    if not tokens:
        return None
    if len(tokens)==1 and numeric(tokens[0]) is not None:
        return numeric(tokens[0])
    keys = [norm(t) for t in tokens]
    sign = -1 if keys[0] == "منفی" else 1
    if keys[0] in ("منفی","مثبت"):
        keys = keys[1:]
    if not keys or len(keys)%2 == 0 or any(k!="و" for k in keys[1::2]):
        return None
    total, ceiling = 0, 1000
    for key in keys[::2]:
        value = CARDINALS.get(key)
        if value is None or value >= ceiling or (value == 0 and len(keys)>1):
            return None
        total += value
        ceiling = 100 if value >= 100 else 10 if value >= 20 else 0
    return sign*total


def measured(text, keys):
    """Never infer units or drop an unrecognized prefix of a compound number."""
    units = [i for i,k in enumerate(keys) if k in UNITS]
    if len(units) == 2:
        i,j = units
        if keys[i] == keys[j] and i+1 < j and keys[i+1] == "به" and "از" in keys[:i]:
            start = max(k for k in range(i) if keys[k]=="از")+1
            a,b = amount(text[start:i]),amount(text[i+2:j])
            if a is not None and b is not None:
                return "change", i+2, dict(kind="chart", title="تغییر مقدار", unit=keys[i],
                                          items=[dict(label="از",value=a),dict(label="به",value=b)]), None
    if len(units)==1:
        end = units[0]
        start = end
        while start and (keys[start-1] in CARDINALS or keys[start-1] in ("منفی","مثبت","و")
                         or numeric(text[start-1]) is not None):
            start -= 1
        if start < end and keys[start]=="و":
            if start and keys[start-1] in {"هزار","میلیون","میلیارد","ممیز"}:
                return None
            start += 1
        if start and (keys[start-1] in ("ممیز","هزار","میلیون","میلیارد","به") or text[start-1] in ("-","−")):
            return None
        value = amount(text[start:end])
        if value is not None and not any(numeric(t) is not None for t in text[:start]+text[end+1:]):
            return "measure",start,dict(kind="stat",title=keys[end],value=value),None
    return None


def reviewed(data):
    # Origin describes the transcription tool. Only an explicit check grants promotion.
    value = data.get("transcript_reviewed", data.get("transcript_source")=="reviewed")
    require(type(value) is bool, "transcript_reviewed must be a boolean")
    return value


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
                              if k in ("kind","file","offset","label","region","x","y","sound")}))
    return sorted(result, key=lambda row: -len(row[0]))


def select(part, visuals):
    """Return one cue with its anchor offset, intent, and any reason to defer."""
    # A corrected word may contain a phrase. Keep the ID of its first source word.
    indexed = [(i,t) for i,w in enumerate(part) for t in w["text"].split()]
    offsets, text = zip(*indexed)
    intent, offset, cue, caution = select_tokens(list(text), visuals)
    return intent, offsets[offset], cue, caution


def select_tokens(text, visuals):
    keys = [norm(t) for t in text]
    measurement = measured(text,keys)
    if measurement:
        return measurement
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
    if keys[:3] == ["اول","از","همه"] or keys[0] == "ابتدا":
        start = 3 if keys[0]=="اول" else 1
        label = " ".join(text[start:]).strip(" ،.؛")
        # A sequencing phrase alone is not evidence of a procedure.
        if label and len(label) <= 30 and keys[-1] in {
                "کن","کنید","بکن","بکنید","بزن","بزنید","بگیر","بگیرید","بده","بدهید",
                "برو","بروید","شو","شوید","بذار","بگذار","بگذارید","بنویس","بنویسید",
                "دار","دارید","ببین","ببینید","بخوان","بخوانید","بفرست","بفرستید"}:
            return "procedure", 0, dict(kind="step", title=label, index="اول", sound="tick"), None
    if keys[:2] == ["منظور","از"]:
        stop = next((i for i in range(2,min(len(text),6)) if text[i].endswith(("،",","))),None)
        if stop is not None and stop+1 < len(text):
            term = " ".join(text[2:stop+1]).strip(" ،")
            if term and len(term)<=23:
                return "definition", 2, dict(kind="keyword", title=term), None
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
    if keys[0] in {"فرق","تفاوت","مقایسه"} and "با" in keys:
        i = keys.index("با")
        end = next((j for j in range(i+1,len(keys)) if keys[j] in {
            "را","رو","چیه","چیست","کجاست","ببین","ببینید","چقدر","چقدره"}),len(keys))
        right = " ".join(text[1:i]).strip(" .،؟?")
        left = " ".join(text[i+1:end]).strip(" .،؟?")
        if right and left and max(len(right),len(left)) <= 21:
            return "comparison",1,dict(kind="compare",right=right,left=left),None
    if "یا" in keys:
        i = keys.index("یا")
        left, right = (" ".join(t).strip(" .،؟?") for t in (text[:i], text[i+1:]))
        if left and right and max(len(left),len(right)) <= 21:
            return "alternatives", 0, dict(kind="compare", right=left, left=right), "confirm alternatives"
    if text[-1].endswith(("؟","?")):
        return "question", 0, dict(kind="zoom", scale=1.055), "confirm framing"
    # Prefer the example itself to generic framing words like «مثال».
    def generic(i):
        return keys[i] in {"مثلا","مثال","نمونه","ابزار","ابزاره"} or keys[i:i+2]==["برای","مثال"]

    for i in sorted(range(len(keys)),key=generic):
        for matches, title, icon, sound in RULES:
            match = next((s for s in matches if [norm(w) for w in s.split()]
                          == keys[i:i+len(s.split())]), None)
            if match:
                cue = dict(kind="illustration", icon=icon,
                           title=match if icon in ("clock","steps") else title)
                if sound:
                    cue["sound"] = sound
                return "explanation", i, cue, None
    if "پیشنویس" in keys and ("نامه" in keys or "پیام" in keys):
        return "explanation",keys.index("پیشنویس"),dict(kind="illustration",icon="mail",
                                                      title="پیش‌نویس",sound="paper"),None
    if keys[0] in ("بنابراین", "نتیجه", "جمعبندی", "خلاصه", "پس"):
        return "conclusion", 0, dict(kind="keyword", title="جمع‌بندی"), None
    return "speaker", 0, None, "no supported visual evidence"


def effective_parts(plan):
    """Use display text but retain every original ID, including merged captions."""
    words = [dict(id=w["ids"][0], last=w["ids"][-1], ids=w["ids"], text=w["text"],
                  group=w["segment"], start=w["start"], end=w["end"])
             for line in plan["captions"] for w in line["words"]]
    return list(passages(words))


def evidence(part, following, plan, data):
    """Only dependencies relevant to this passage, its stopping point and a reversal."""
    span = plan["keeps"][part[0]["group"]]
    stop = (span["dest"]+span["stop"]-span["first"])/FPS
    if following:
        stop = min(stop, following[0]["start"])
    reversal = any(norm(w["text"]) in CORRECTION | {"نه","اما"} for w in following[:2])
    inputs = [part,stop,reversal,data.get("transcript_source"),reviewed(data),data.get("visuals",[])]
    fingerprint = hashlib.sha256(json.dumps(inputs,sort_keys=True,ensure_ascii=False,
                                            allow_nan=False).encode("utf8")).hexdigest()
    return fingerprint, stop, reversal


def approved_claim(event, part):
    if event.get("origin") != "manual" or event.get("verified") is not True:
        return False
    if event["kind"] == "chart":
        # A hand-authored comparison may use an independently checked dataset.
        return True
    # Compare signed numbers, preserving decimal separators. Never accept a
    # changed caption value, a different unit or a unit across an edit boundary.
    i = next(i for i,w in enumerate(part) if event["anchor"] in w["ids"])
    if i and norm(part[i-1]["text"]) in {"منفی","مثبت","ممیز","هزار","میلیون","میلیارد"}:
        return False
    if i>=2 and norm(part[i-1]["text"])=="و" and norm(part[i-2]["text"]) in CARDINALS:
        return False
    tokens = " ".join(w["text"] for w in part[i:i+7]).split()
    end = next((j for j,t in enumerate(tokens) if norm(t) in UNITS),None)
    return (end is not None and amount(tokens[:end]) == event["value"]
            and norm(tokens[end]) == norm(event.get("title","")))


def reviewed_base(data):
    """Do not edit the caller's project. Keep unproven claims as review proposals."""
    clean = build_timeline(dict(data, events=[]))
    validate_events(data.get("events"), data["words"])
    parts = effective_parts(clean)
    by_id = {wid:part for part in parts for w in part for wid in w["ids"]}
    changed = {wid for row in data.get("corrections",[]) for wid in row["ids"]}
    affected = {w["id"] for part in passages(clean["words"])
                if any(w["id"] in changed for w in part) for w in part}
    manual, automatic, warnings = [], [], []
    review = [r for r in data.get("review",[]) if r.get("origin") != "language"]
    old_ideas = [idea.get("proposal") for idea in data.get("ideas",[]) if not idea.get("needs_review")]
    for event in data["events"]:
        anchor = event["anchor"]
        part = by_id.get(anchor)
        if part is None:
            if event.get("origin") in ("director","auto-cues"):
                warnings.append(f"رویداد واژهٔ {anchor} به علت برش کنار گذاشته شد.")
            else:
                # A cut is reversible. Keep dormant manual choices with the original ID.
                manual.append(event)
            continue
        if event["kind"] in ("stat","chart"):
            if not approved_claim(event, part):
                entry = dict(anchor=anchor, reason="verify number, unit and context", proposal=event)
                if entry not in review:
                    review.append(entry)
                warnings.append(f"کارت عددی {anchor} برای بازبینی کنار گذاشته شد.")
                continue
        if (event.get("origin") is None and event["kind"]=="illustration"
                and event in old_ideas and anchor in affected):
            # An old untagged, exact idea match could also have been hand-picked.
            # With changed evidence keep the choice visible for review, never guess.
            entry = dict(anchor=anchor, reason="recheck legacy illustration", proposal=event)
            if entry not in review:
                review.append(entry)
            warnings.append(f"تصویر پیشنهادی قدیمی {anchor} را پس از تغییر طرح بررسی کنید.")
            continue
        if event.get("origin") in ("director","auto-cues"):
            automatic.append(event)
            continue
        if anchor in affected:
            warnings.append(f"رویداد دستی {anchor} را با متن اصلاح‌شده تطبیق دهید.")
            entry = dict(anchor=anchor, reason="check manual cue after caption change")
            if entry not in review:
                review.append(entry)
        manual.append(event)
    review = language_review(clean["captions"]) + review
    return dict(data,events=manual,review=review), automatic, warnings


def direct_project(data, mode, spacing=None):
    """An explicit redraft selects new cues. Export only refreshes existing choices."""
    base, _, _ = reviewed_base(data)
    result = _direct(base,mode,spacing)
    return annotate(result,build_timeline(result))


def _direct(base, mode, spacing=None, refresh=None):
    data = base
    require(mode in ("suggest", "auto"), "Unknown direction mode")
    style = BOOK[data["style"]]
    if spacing is None:
        spacing = data.get("cue_spacing",data.get("reference", {}).get("cue_spacing", style["spacing"]))
    require(number(spacing) and 1 <= spacing <= 30, "Invalid cue spacing")
    manual = base["events"]
    plan = build_timeline(base)
    visuals = catalog(data.get("visuals", []))
    parts = effective_parts(plan)
    settings=data.get("settings",{})
    restricted=settings.get("direction")=="restricted"
    if restricted:
        from brief import triggers
        anchors=triggers(plan["captions"],settings["phrases"])
    notes = data.get("speaker_notes", {})
    require(isinstance(notes,dict) and set(notes) <= {w["id"] for w in data["words"]},
            "speaker_notes must map original first IDs to decisions")
    for item in notes.values():
        require(isinstance(item,dict) and isinstance(item.get("reason"),str)
                and item["reason"].strip() and isinstance(item.get("basis"),str)
                and re.fullmatch("[0-9a-f]{64}",item["basis"]), "Missing speaker reason or basis")
    existing = [(e["start"],e["end"]) for e in plan["events"] if e["kind"] != "subject"]
    last_time, last_sound, last_keys = -60., -60., {}
    accepted, decisions, beats = [], [], []
    # Each requested phrase gets its own window. Evaluate risks against the full passage.
    windows=[]
    for index,part in enumerate(parts):
        starts=[i for i,w in enumerate(part) if w["id"] in anchors] if restricted else []
        bounds=[0]+starts[1:]+[len(part)]
        windows.extend((index,part[a:b]) for a,b in zip(bounds,bounds[1:]))
    for index, part in windows:
        context=parts[index]
        following = parts[index+1] if index+1<len(parts) else []
        basis, stop, reversal = evidence(context,following,plan,data)
        if part[-1]!=context[-1]:
            stop=min(stop,part[-1]["end"])
        previous = None
        if refresh is not None:
            previous = next((refresh[wid] for w in part for wid in w["ids"] if wid in refresh),None)
        beat = describe(context)
        if part[0]==context[0]:
            beats.append(beat)
        keys = [norm(w["text"]) for w in context]
        # A matching source fingerprint keeps the exact previously selected cue.
        unchanged = previous and previous.get("basis")==basis
        if restricted:
            match=next(((i,anchors[w["id"]]) for i,w in enumerate(part) if w["id"] in anchors),None)
            if not match:
                decisions.append(dict(first=part[0]["id"],last=part[-1]["last"],excerpt=beat["excerpt"],
                                      roles=beat["roles"],intent="speaker",at=part[0]["start"],basis=basis,
                                      status="hold",reason="outside selected phrases",speaker=True))
                continue
            offset,title=match
            unchanged=False
            cue,intent,caution=dict(kind="keyword",title=title),"requested",None
        elif unchanged:
            offset = next(i for i,w in enumerate(part) if previous["anchor"] in w["ids"])
            cue, caution = previous, None
            intent = previous.get("intent","explanation")
        else:
            intent, offset, cue, caution = select(part, visuals)
        t = part[offset]["start"]
        record = dict(first=part[0]["id"], last=part[-1]["last"], excerpt=beat["excerpt"],
                      roles=beat["roles"], intent=intent, at=t, basis=basis)
        decisions.append(record)
        note = notes.get(record["first"]) or notes.get(context[0]["id"])
        if note:
            if note["basis"] == basis:
                record.update(status="hold", reason=note["reason"].strip(), speaker=True)
            else:
                record.update(status="review", reason="recheck speaker decision after changes")
            continue
        if cue is None and (beat["needs_review"] or reversal):
            record.update(status="review",reason="check passage context before choosing a visual")
            continue
        if cue is None:
            record.update(status="hold", reason=caution)
            continue
        reasons = []
        if caution:
            reasons.append(caution)
        if not reviewed(data):
            reasons.append("verify transcript")
        if any(role in beat["roles"] for role in ("contrast","qualification","question","repetition")):
            reasons.append("preserve context")
        if negated(beat["excerpt"]) or any(k in RISK | CORRECTION for k in keys):
            reasons.append("negation or correction")
        if intent in ("measure","change") or "quantity" in beat["roles"] and (intent != "procedure" or
                any(any(c.isdigit() for c in k) and j != offset+1 for j,k in enumerate(keys))
                or any(k in UNITS for k in keys)):
            reasons.append("verify quantities and units")
        if reversal:
            reasons.append("possible correction in next passage")
        if data["style"] == "minimal" and not previous and not restricted:
            reasons.append("minimal style")
        if reasons:
            record["cautions"] = reasons
        # A cue never survives a cut or runs into the next thought.
        duration = min(2.8 if cue["kind"] in ("chart","board","focus","inset") else 2.1, stop-t)
        if unchanged:
            duration = previous.get("duration",1.6)
        if duration < .85 or any(t < b+.25 and t+duration+.25 > a for a,b in existing):
            record.update(status="hold", reason="insufficient time or manual cue")
            continue
        key = (cue["kind"], cue.get("icon"), cue.get("title"), cue.get("file"))
        if t-last_time < spacing or t-last_keys.get(key,-60.) < 9:
            record.update(status="hold", reason="spacing or repetition")
            continue
        event = previous if unchanged else dict(cue, anchor=part[offset]["id"], duration=round(duration,6),
                                                origin="director", basis=basis, intent=intent)
        if not settings.get("sound_effects",True):
            event = {k:v for k,v in event.items() if k!="sound"}
        if not unchanged and t-last_sound < style["sound_gap"]:
            event.pop("sound", None)
        validate_event(event)
        record["proposal"] = event
        if reasons:
            record.update(status="review", reason=", ".join(reasons))
        elif refresh is not None and not previous and mode=="auto":
            record.update(status="hold", reason="no selected cue to refresh")
        else:
            record.update(status="selected" if mode == "auto" else "suggested",
                          reason="matched "+intent)
            last_time = last_keys[key] = t
            if event.get("sound"):
                last_sound = t
            if mode == "auto":
                accepted.append(event)
    result = dict(base, beats=beats, ideas=[], direction=decisions, director=mode, events=manual+accepted)
    return result


def legacy_cues(data, refresh=None):
    """Re-evaluate optional --auto-cues against edited captions, not the raw text."""
    plan = build_timeline(data)
    parts = effective_parts(plan)
    by_id = {w["id"]:w for w in data["words"]}
    words = [dict(id=w["id"], text=w["text"], start=by_id[w["id"]]["start"],
                  end=by_id[w["last"]]["end"]) for part in parts for w in part]
    spacing = data.get("reference",{}).get("cue_spacing",BOOK[data["style"]]["spacing"])
    beats, ideas, _ = direct(words,data["cuts"],data["source"]["duration"],data["events"],spacing)
    anchors = {w["id"]:(index,part) for index,part in enumerate(parts) for w in part}
    selected = []
    for idea in ideas:
        cue = idea["proposal"]
        index, part = anchors[cue["anchor"]]
        following = parts[index+1] if index+1<len(parts) else []
        basis, stop, reversal = evidence(part,following,plan,data)
        time = next(w["start"] for w in part if w["id"]==cue["anchor"])
        cue.update(origin="auto-cues",basis=basis,duration=min(cue["duration"],round(stop-time,6)))
        if (reversal or cue["duration"]<.85 or not reviewed(data) or data["style"]=="minimal"
                or any(norm(w["text"]) in RISK | CORRECTION for w in part)):
            idea["needs_review"] = True
        if not idea["needs_review"] and (refresh is None or cue["anchor"] in refresh):
            saved = (refresh or {}).get(cue["anchor"])
            selected.append(saved if saved and saved.get("basis")==basis else cue)
    return dict(data, beats=beats, ideas=ideas, events=data["events"]+selected)


def annotate(data, plan):
    """Combine review sources without mixing up draft intentions and executed cues."""
    queue = []
    def add(source, anchor, reason, **details):
        entry = dict(source=source, anchor=anchor, reason=reason, **details)
        if entry not in queue:
            queue.append(entry)

    for flag in data.get("review",[]):
        add(flag.get("origin","transcript"),flag.get("anchor",flag.get("first")),
            flag.get("reason","check transcript"), flag=flag)
    for idea in data.get("ideas",[]):
        if idea.get("needs_review"):
            add("idea",idea["proposal"]["anchor"],"check legacy idea",proposal=idea["proposal"])
    for message in plan["warnings"]:
        add("warning",None,message)

    coverage = []
    positions = {w["id"]:i for i,w in enumerate(plan["words"])}
    for row in data.get("direction",[]):
        first, last = row["first"],row["last"]
        actual = [dict(kind=e["kind"],anchor=e["anchor"],origin=e.get("origin","manual"))
                  for e in plan["events"] if positions[first]<=positions[e["anchor"]]<=positions[last]]
        useful = any(e["kind"] not in ("zoom","subject") for e in actual)
        decision = "visual" if useful else "speaker" if row.get("speaker") else "pending"
        coverage.append(dict(first=first,last=last,basis=row["basis"],decision=decision,
                             reason=row["reason"] if not useful else "scheduled visual",events=actual))
        if row["status"]=="review" or decision=="pending" or row.get("cautions"):
            reason = row["reason"]
            if row["status"]=="hold" and row.get("cautions"):
                reason += ", " + ", ".join(row["cautions"])
            add("direction",first,reason,status=row["status"],excerpt=row["excerpt"],
                **({"proposal":row["proposal"]} if "proposal" in row else {}))
    for anchor in data.get("speaker_notes",{}):
        if not any(row["first"]==anchor for row in coverage):
            add("direction",anchor,"speaker decision is no longer at a passage boundary")
    return dict(data,review_queue=queue,coverage=coverage)


def resolve_project(data):
    """Compile a fresh, export-only snapshot, preserving explicit deletions and locks."""
    result, automatic, warnings = reviewed_base(data)
    legacy = {e["anchor"]:e for e in automatic if e["origin"]=="auto-cues"}
    director = {e["anchor"]:e for e in automatic if e["origin"]=="director"}
    if legacy or (not director and not data.get("director") and
                  ("ideas" in data or "beats" in data) and (data.get("corrections") or data["cuts"])):
        result = legacy_cues(result, legacy)
    if director or data.get("director") in ("suggest","auto"):
        result = _direct(result,data.get("director","auto"),refresh=director)
    plan = build_timeline(result)
    plan["warnings"].extend(warnings)
    if "settings" in result:
        for key in ("requested_takeaway","notes"):
            if result["settings"][key]:
                plan["warnings"].append(("پیام پایانی" if key=="requested_takeaway" else "یادداشت تدوینگر")+
                                        " — "+result["settings"][key])
        if (result["settings"]["duration_policy"]=="trim"
                and not any(c.get("enabled",True) and c.get("reason")=="quiet gap" for c in result["cuts"])):
            plan["warnings"].append("مکث امنی برای کوتاه‌سازی پیدا نشد. مدت گفتار حفظ شد.")
        if result["settings"]["embedded_captions"]!="none":
            plan["warnings"].append("جای نوشته‌های قبلی و خوانایی زیرنویس را در پیش‌نمایش ببینید.")
    if plan["composition"]["enabled"] and not any("panel" in e for e in plan["events"]):
        plan["warnings"].append("تصویر آموزشی سازگار برای نمای دونیمه انتخاب نشده است.")
    plan["review"] = result["review"]
    result = annotate(result,plan)
    plan.update(review_queue=result["review_queue"],coverage=result["coverage"])
    return result, plan
