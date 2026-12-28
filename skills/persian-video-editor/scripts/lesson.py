"""Resolve authored questions against the final word clock and build an offline lesson."""
import base64
import hashlib
import html
import json
from pathlib import Path
from string import Template

from timeline import FPS, require


ASSETS = Path(__file__).resolve().parents[1]/"assets"


def schedule(settings, plan):
    rows = (settings or {}).get("questions", [])
    if not rows:
        return []
    ends = {word["id"]: word["end"] for word in plan["words"]}
    ordered = []
    for index, row in enumerate(rows, 1):
        after = row["after"]
        require(after in ends, f"واژهٔ پرسش {index} پیدا نشد یا حذف شد. واژهٔ دیگری انتخاب کنید.")
        ordered.append(dict(row, at=ends[after]))
    ordered.sort(key=lambda row: row["at"])
    for a,b in zip(ordered, ordered[1:]):
        require(b["at"]-a["at"] >= 1/FPS-1e-6,
                "دو پرسش در یک فریم قرار می‌گیرند. واژه‌های دیگری انتخاب کنید.")
    return ordered


def in_window(rows, plan):
    """Use unclipped word ends. A word cut short by an excerpt cannot trigger early."""
    start = plan.get("excerpt", {}).get("first_frame", 0)/FPS
    stop = start + plan["frames"]/FPS
    return [dict(row, at=round(row["at"]-start, 6)) for row in rows
            if start+1e-6 < row["at"] <= stop+1e-6]


def asset(name):
    return (ASSETS/name).read_text(encoding="utf-8")


def page(plan, settings, rows):
    # Only the public transcript, learner-facing title and authored questions travel.
    data = dict(questions=[{k:v for k,v in row.items() if k!="after"} for row in rows],
                captions=[dict(start=c["start"], end=c["end"],
                               text=" ".join(w["text"] for w in c["words"]))
                          for c in plan["captions"]])
    payload = json.dumps(data, ensure_ascii=True, allow_nan=False).replace("<", r"\u003c")
    font = base64.b64encode((ASSETS/"Vazirmatn-VF.woff2").read_bytes()).decode("ascii")
    script = asset("lesson.js")
    script_hash = base64.b64encode(hashlib.sha256(("\n"+script+"\n").encode("utf-8")).digest()).decode("ascii")
    return Template(asset("lesson.html")).substitute(
        title=html.escape(settings["requested_takeaway"] or "درس ویدیویی"),
        orientation="landscape" if plan.get("orientation")=="landscape" else "portrait",
        data=payload, css=asset("lesson.css"), script=script, script_hash=script_hash, font=font,
        licenses=html.escape(asset("OFL.txt")+"\n"+asset("../LICENSE")))
