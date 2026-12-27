"""Boundary review on uncut source audio. All refinements are opt-in and reversible."""
from array import array
import math
from statistics import median
import sys
import unicodedata
import wave

from timeline import norm, number, require


def quiet_intervals(wav):
    """Sustained low energy in 10 ms blocks of the same PCM used for recognition."""
    start = None
    with wave.open(str(wav), "rb") as f:
        require((f.getframerate(), f.getsampwidth(), f.getnchannels()) == (16000, 2, 1),
                "Expected 16 kHz mono PCM")
        for i in range(0, f.getnframes(), 160):
            block = array("h", f.readframes(160))
            if sys.byteorder == "big":
                block.byteswap()
            if block and sum(x*x for x in block) < 130**2*len(block):
                if start is None:
                    start = i
            elif start is not None:
                if i-start >= 2400:
                    yield start/16000, i/16000
                start = None
        if start is not None and f.getnframes()-start >= 2400:
            yield start/16000, f.getnframes()/16000


def refine(words, pauses):
    """Only shrink a word edge inside a measured pause. Never fill gaps or shift a neighbour."""
    updates = []
    i = 0
    for word in words:
        a, b = word["start"], word["end"]
        while i < len(pauses) and pauses[i][1] <= a:
            i += 1
        left, right = a, b
        for j in range(i, len(pauses)):
            lo, hi = pauses[j]
            if lo >= b:
                break
            if lo <= a and .04 <= hi-a <= .45:
                left = round(hi-.015, 5)
            if hi >= b and .04 <= b-lo <= .45:
                right = round(lo+.015, 5)
        if right-left >= .09 and (a != left or b != right):
            updates.append(dict(id=word["id"], start=a, end=b))
            word.update(start=left, end=right)
    return updates


def reference_key(text):
    """Match glyph variants without erasing significant numeric punctuation or units."""
    if not any(c.isdecimal() for c in text):
        return norm(text)
    text = unicodedata.normalize("NFC", text).strip().translate(
        str.maketrans("يك−٫٪", "یک-.%"))
    return "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c
                   for c in " ".join(text.split())).strip("،؛!؟")


def compare(words, marks, tolerance_ms, min_coverage=0):
    require(number(min_coverage) and 0 <= min_coverage <= 1, "Use --min-coverage between 0 and 1")
    require(number(tolerance_ms) and tolerance_ms >= 0, "Invalid tolerance")
    require(isinstance(marks, list) and marks, "Supply one or more checked word marks")
    known = {w["id"]: w for w in words}
    require(len(known) == len(words), "Duplicate source ID")
    errors, seen = [], set()
    for mark in marks:
        anchor = mark["id"]
        require(anchor in known and anchor not in seen, "Unknown or duplicate mark ID")
        seen.add(anchor)
        word = known[anchor]
        require(isinstance(mark["text"], str) and norm(mark["text"])
                and reference_key(word["text"]) == reference_key(mark["text"]), f"Reference text mismatch at {anchor}")
        require("start" in mark or "end" in mark, "Missing reference boundary")
        if "start" in mark and "end" in mark:
            require(number(mark["start"]) and number(mark["end"]) and mark["start"] < mark["end"],
                    "Invalid mark interval")
        for edge in ("start", "end"):
            if edge not in mark:
                continue
            t = mark[edge]
            require(number(t) and t >= 0 and number(word[edge]), "Invalid boundary")
            delta = round(1000*(word[edge]-t), 3)
            errors.append(dict(id=anchor, edge=edge, delta_ms=delta, over=abs(delta)>tolerance_ms))
    absolute = sorted(abs(x["delta_ms"]) for x in errors)
    coverage = len(seen)/len(words)
    over = sum(x["over"] for x in errors)
    return dict(coverage=coverage, boundary_coverage=len(errors)/(2*len(words)),
                min_coverage=min_coverage, passed=not over and coverage >= min_coverage,
                words_checked=len(seen), source_words=len(words), boundaries=len(errors),
                tolerance_ms=tolerance_ms, over_tolerance=over,
                mean_abs_ms=round(sum(absolute)/len(absolute), 2), median_abs_ms=median(absolute),
                p95_abs_ms=absolute[math.ceil(.95*len(errors))-1], worst_abs_ms=absolute[-1],
                measurements=errors)
