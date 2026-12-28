"""Source-grounded editorial cues and word alignment for reviewed Persian dialogue."""
import re

from timeline import FPS, UNITS, keep_map, norm, number, quantitative, require


def attach_text(lines, tokens, offset, stop):
    """Align the exact supplied spelling to Whisper boundaries, including split punctuation."""
    timed = []
    tokens = iter(tokens)
    for word in " ".join(lines).split():
        heard = ""
        start = None
        while heard != word:
            token = next(tokens, None)
            require(token is not None, f"Alignment lost the text near {word}")
            if start is None:
                start = round(offset + float(token["start"]), 5)
            heard += token["word"].strip()
            require(word.startswith(heard), f"Token mismatch near {word}")
            end = min(stop, round(offset + float(token["end"]), 5))
        require(0 <= start < end, f"No measured duration for {word}. Refine the segment.")
        timed.append(dict(text=word, start=start, end=end))
    require(not list(tokens), "Unexpected extra tokens in alignment")
    return timed


def align_dialogue(model, samples, sections):
    """Align short, independently timed transcript sections. No synthetic word spacing."""
    from faster_whisper.audio import pad_or_trim
    from faster_whisper.tokenizer import Tokenizer
    tok = Tokenizer(model.hf_tokenizer, model.model.is_multilingual, task="transcribe", language="fa")
    words, phrases = [], []
    previous = 0
    require(isinstance(sections, list) and sections, "Expected a list of speech windows")
    for section in sections:
        a, b, lines = section["start"], section["end"], section["lines"]
        require(number(a) and number(b) and previous <= a < b <= len(samples)/16000+.04
                and .1 <= b-a <= 29, "Invalid or overlapping alignment window (max 29 s)")
        require(isinstance(lines, list) and lines and all(isinstance(s, str) and s.strip()
                for s in lines), "Each speech window needs nonempty lines")
        part = samples[round(a*16000):round(b*16000)]
        text = " " + " ".join(" ".join(lines).split())
        ids = tok.encode(text)
        require(0 < len(ids) <= 440, "Split a dense dialogue window")
        features = model.feature_extractor(part)
        encoded = model.encode(pad_or_trim(features[:, :3000]))
        result = model.find_alignment(tok, [ids], encoded, len(part)//160)[0]
        row = attach_text(lines, result, a, b)
        i = len(words)+1
        for line in lines:
            last = i + len(line.split())
            phrases.append([f"w{x}" for x in range(i, last)])
            i = last
        words.extend(row)
        previous = b
    return words, phrases


# Keep the visual nouns tied to what was actually said. The agent reviews intent,
# qualifiers and longer passages. The rules never generate statistics or endorsements.
RULES = (
    (("برای مثال", "مثال", "مثلا", "نمونه"), "مثال", "note", "tick"),
    (("مرحله", "قدم", "گام"), "مراحل کار", "steps", "tick"),
    (("مقایسه", "تفاوت", "فرق"), "مقایسه", "compare", "click"),
    (("تحقیق", "پژوهش", "آمار"), "بررسی شواهد", "search", None),
    (("برق", "الکتریسیته"), "برق", "bolt", "pop"),
    (("ایمیل", "رایانامه"), "ایمیل", "mail", "tap"),
    (("خطا", "اشتباهات"), "خطاها", "search", None),
    (("بهره‌وری", "سرعت", "زمان"), "زمان", "clock", None),
    (("ابزار", "ابزاره", "ابزارها"), "ابزار", "tools", "tap"),
    (("تمرین", "یادگیری"), "یادگیری", "steps", "tick"),
    (("خلاصه", "جمع‌بندی", "نتیجه"), "جمع‌بندی", "note", "click"),
)


def passages(words):
    """Split at completed thoughts, long pauses and edits. Keep short contrast pairs intact."""
    current = []
    for w in words:
        if current and (current[-1]["group"] != w["group"]
                        or w["start"]-current[-1]["end"] > 1.
                        or current[-1]["text"].endswith((".", "!", "؟", "?", "؛"))
                        or len(current) >= 36):
            yield current
            current = []
        current.append(w)
    if current:
        yield current


def negated(text):
    # Check individual tokens even when several spoken words were merged.
    for token in text.split():
        key = norm(token)
        # نشون (نشان) is a noun, not the negative imperative نشو.
        if key == "نشون":
            continue
        if key in {"نه","بدون","هرگز","هیچ","نهتنها","نکن","نمی","نشد","نکرد","نده","نرو"}:
            return True
        if key.startswith(("نمی","نباید","نخواه","نذار","نفرست","نخور","نگیر","نباش","ندار")):
            return True
        if re.fullmatch(r"ن(?:یست|بود|شد|کرد|کن|ساز|زن|بند|ده|رو|دان|نویس|خر|ریز|گذار|گذر|"
                        r"بین|گفت|گو|خوان|آور|کش|شمار|آی|یازمای|گیر|بر|رس|پذیر|شو|توانست)"
                        r"(?:م|ی|یم|ین|ید|ند|ن|ه|د|ش|هام|هایم|هاند)?", key):
            return True
    return False


def language_review(groups):
    """Report uncertainty on the effective words, without rewriting the transcript."""
    flags = []
    for group in groups:
        for word in group["words"]:
            text = word["text"]
            def flag(code, reason):
                flags.append(dict(origin="language", anchor=word["ids"][0], text=text,
                                  code=code, reason=reason))
            if negated(text):
                flag("negation","نفی را با گفتار و معنی جمله تطبیق دهید.")
            if (re.search(r"(?:^|\s)ن?می(?:$|\s|خوا|شو|کن|رو|گ|ده|توان|بین|ساز|نویس|آی)", text)
                    or text.strip("،.؟!") in {"ها","های","تر","ترین"}
                    or re.search(r"^\u200c|\u200c$|\u200c{2}",text)):
                flag("zwnj","نیاز به نیم‌فاصله را بررسی کنید.")
            if (re.search(r"^[،؛؟!:,.?]|[؟?!،,]{2,}|\s[،؛؟!]|[آ-ی][,?]|،[آ-ی]", text)
                    or re.search(r"[\u202a-\u202e\u2066-\u2069]",text)):
                flag("punctuation","نشانه‌گذاری یا جهت متن را بررسی کنید.")
    return flags


def describe(passage):
    text = " ".join(w["text"] for w in passage)
    keys = [norm(w["text"]) for w in passage]
    labels = []
    tokens = [norm(t) for t in text.split()]
    if text.endswith(("؟", "?")) or any(k in {"چرا", "چطور", "آیا", "چگونه", "چیه", "چیست", "کدام", "کدوم"} for k in tokens):
        labels.append("question")
    if negated(text) or any(k in {"بلکه", "اما", "دروغ", "اشتباه"} for k in keys):
        labels.append("contrast")
    pairs = list(zip(tokens,tokens[1:]))
    if (any(k in {"اگر","اگه","شاید","ممکن","احتمالا","چنانچه","مگر","درصورتی","بهشرط","تاوقتی"}
            for k in tokens) or any(p in {("در","صورتی"),("به","شرط"),("تا","وقتی")} for p in pairs)):
        labels.append("qualification")
    # Repeated wording may be intentional. Hold the graphic and keep the speech.
    if len(tokens)>=4 and len(tokens)%2==0 and tokens[:len(tokens)//2]==tokens[len(tokens)//2:]:
        labels.append("repetition")
    if any(quantitative(t) for t in tokens) or any(
            t in {"یک","یه","دو","سه","چهار","پنج","شش","هفت","هشت","نه"} and u in UNITS
            for t, u in pairs):
        labels.append("quantity")
    for label, tokens in (("example", {"مثلا", "مثال", "مثل", "نمونه", "مانند"}),
                          ("evidence", {"تحقیق", "پژوهش", "آمار"}),
                          ("action", {"اول", "ابتدا", "سپس", "مرحله", "گام", "قدم", "تمرین", "یادگیری"}),
                          ("conclusion", {"بنابراین", "نتیجه", "جمعبندی", "خلاصه", "پس"})):
        if any(k in tokens for k in keys):
            labels.append(label)
    return dict(first=passage[0]["id"], last=passage[-1]["id"], excerpt=text, roles=labels,
                needs_review=bool(set(labels) & {"question", "contrast", "qualification", "quantity","repetition"}))


def direct(words, cuts, duration, existing, spacing=3.5):
    """Return reviewable ideas with source evidence. Enforce spacing after edits."""
    _, moved, frames = keep_map(cuts, words, duration)
    beats, contexts = [], {}
    for part in passages(moved):
        beat = describe(part)
        beats.append(beat)
        contexts.update({w["id"]: beat for w in part})
    at = {w["id"]: w["start"] for w in moved}
    busy = [(at[e["anchor"]], at[e["anchor"]]+e.get("duration", 1.6)) for e in existing
            if e["anchor"] in at and e["kind"] != "zoom"]
    keys = [norm(w["text"]) for w in moved]
    ideas, seen = [], {}
    for i, w in enumerate(moved):
        t = w["start"]
        end = min(t+1.9, frames/FPS)
        if end-t < .85 or any(t < b+.3 and end+.3 > a for a, b in busy):
            continue
        if ideas and t-at[ideas[-1]["proposal"]["anchor"]] < spacing:
            continue
        for matches, title, icon, sound in RULES:
            match = next((s for s in matches if s.split() and
                          [norm(q) for q in s.split()] == keys[i:i+len(s.split())]
                          and contexts[moved[i+len(s.split())-1]["id"]] is contexts[w["id"]]), None)
            if not match or t-seen.get(icon, -50) < 10:
                continue
            context = contexts[w["id"]]
            cue = dict(kind="illustration", anchor=w["id"],
                       title=match if icon == "clock" or title == "یادگیری" else title,
                       icon=icon, duration=round(end-t, 4))
            if sound:
                cue["sound"] = sound
            ideas.append(dict(excerpt=context["excerpt"], roles=context["roles"],
                              needs_review=context["needs_review"], proposal=cue))
            seen[icon] = t
            break
    return beats, ideas, contexts
