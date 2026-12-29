"""Reviewable shipping inventory. Keep local evidence, media, runtimes and models out."""
import hashlib
from io import BytesIO
import json
from pathlib import PureWindowsPath
import re
from zipfile import ZipFile

# Explicit paths prevent a new tracked file (including another test fixture) from
# silently becoming part of the source distribution. Review additions individually.
REVIEWED = frozenset("""
.github/workflows/tests.yml
.gitignore
LICENSE
README.md
ROADMAP.md
docs/commands.md
docs/images/persian-video-editor.webp
docs/verification.md
skills/persian-video-editor/LICENSE
skills/persian-video-editor/SKILL.md
skills/persian-video-editor/THIRD_PARTY_NOTICES.md
skills/persian-video-editor/agents/openai.yaml
skills/persian-video-editor/assets/OFL.txt
skills/persian-video-editor/assets/Vazirmatn-VF.woff2
skills/persian-video-editor/assets/intake.css
skills/persian-video-editor/assets/intake.html
skills/persian-video-editor/assets/intake.js
skills/persian-video-editor/assets/lesson.css
skills/persian-video-editor/assets/lesson.html
skills/persian-video-editor/assets/lesson.js
skills/persian-video-editor/assets/styles.json
skills/persian-video-editor/package-lock.json
skills/persian-video-editor/package.json
skills/persian-video-editor/references/direction.md
skills/persian-video-editor/references/editing.md
skills/persian-video-editor/references/intake.md
skills/persian-video-editor/references/lesson.md
skills/persian-video-editor/references/panels.md
skills/persian-video-editor/references/release.md
skills/persian-video-editor/references/setup.md
skills/persian-video-editor/references/styles.md
skills/persian-video-editor/references/subject.md
skills/persian-video-editor/requirements-asr.txt
skills/persian-video-editor/requirements-vision.txt
skills/persian-video-editor/scripts/assets.py
skills/persian-video-editor/scripts/brief.py
skills/persian-video-editor/scripts/direction.py
skills/persian-video-editor/scripts/editorial.py
skills/persian-video-editor/scripts/excerpt.py
skills/persian-video-editor/scripts/intake.py
skills/persian-video-editor/scripts/lesson.py
skills/persian-video-editor/scripts/looks.py
skills/persian-video-editor/scripts/media.py
skills/persian-video-editor/scripts/media_tools.py
skills/persian-video-editor/scripts/overlay.css
skills/persian-video-editor/scripts/overlay.mjs
skills/persian-video-editor/scripts/panels.py
skills/persian-video-editor/scripts/pve.py
skills/persian-video-editor/scripts/timeline.py
skills/persian-video-editor/scripts/timing.py
skills/persian-video-editor/scripts/vision.py
tests/features.py
tests/field/START.md
tests/field/field.py
tests/field/measure.py
tests/field/templates/master.xlsx
tests/field/templates/novice.xlsx
tests/field/templates/reference.xlsx
tests/field/templates/votes.xlsx
tests/film.py
tests/legacy_010.json
tests/intake_browser.cjs
tests/lesson_browser.cjs
tests/motion.py
tests/package_check.py
tests/rehearse_upgrade.py
tests/release_061.py
tests/release_070.py
tests/release_110.py
tests/release_120.py
tests/release_130.py
tests/release_140.py
tests/release_beta.py
tests/release_policy.py
tests/smoke.py
tests/test_110.py
tests/test_120.py
tests/test_130.py
tests/test_140.py
tests/test_direction.py
tests/test_editor.py
tests/test_field.py
tests/test_looks.py
tests/test_motion.py
tests/test_package.py
tests/test_quality.py
tests/test_revision.py
tests/test_sensitive.py
tests/test_subject.py
tests/test_timeline.py
""".split())

# These four files have blank answer columns. Review workbook metadata and
# hidden content as well as visible cells before changing a fingerprint.
TEMPLATES = {
    "master.xlsx": "03c2b89b1fd39d978d70a79865118f8267f916841d94178d22dfd514d7a9d60a",
    "novice.xlsx": "0f3658de9bd7c6e23e6da4f0986a37e31f0f330e6c31c83c9af88dabe6d7fa30",
    "reference.xlsx": "479cfaf278d763312bc56344ebeba81b0c67e724e93c916e3723c7ddbad2c5d6",
    "votes.xlsx": "dd42836ce0bddc8f4d65cbcc4f7bd76f11e063c1e48b2638739ac2ede951aee1",
}
FONT = "4e3fa217d38fdafc1fea4414ceb58ca5e662cf0ab5fa735a8c8c20e8b42cad92"
# The source archive includes one reviewed illustration. No user media is allowed.
README_IMAGE = "11d9ad29022bf293e9fb81b6ac528d1acdef300c5574c1e152f10877b18baa5d"
EXCLUSIONS = ["recordings and transcripts", "participant responses", "machine paths",
              "credentials and local settings", "model weights", "installed dependency trees",
              "working projects and generated media", "raw scanner output and caches"]


def check(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def portable(name):
    parts = name.split("/")
    check(not PureWindowsPath(name).anchor and "\\" not in name and ":" not in name and
          all(re.fullmatch(r"[A-Za-z0-9._-]+",p) and not p.endswith(".") and
              not re.fullmatch(r"(?i)(?:aux|con|prn|nul|com\d|lpt\d)(?:\..*)?",p)
              for p in parts), "Invalid package path")
    check(not {"node_modules","__pycache__",".venv",".env",".git","models","records","projects"}
          & {p.casefold() for p in parts}, "Local runtime or project data in candidate")


def text_check(name, body):
    # Report the reviewed filename, never the matched data or machine path.
    text = body.decode("utf-8-sig")
    local = re.compile(r"(?i)(?<![\w.+-])[a-z]:[\\/]|(?<![\w.])/(?:users|home|root|tmp|mnt|var|private)/"
                       r"|\bfile:\x2f|\\\\[A-Za-z0-9._-]+\\[A-Za-z0-9._-]")
    check("\0" not in text and not local.search(text), "Binary data or local path in "+name)
    check(not re.search(r"(?i)\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b",text),
          "Review personal contact information in "+name)


def review(files, skill):
    check(set(files)==REVIEWED, "Release inventory changed. Review extra or missing paths first.")
    for name,body in files.items():
        portable(name)
        if name==skill+"assets/Vazirmatn-VF.woff2":
            check(digest(body)==FONT, "Unreviewed font")
        elif name=="docs/images/persian-video-editor.webp":
            check(digest(body)==README_IMAGE, "Unreviewed README illustration")
        elif name.endswith(".xlsx"):
            check(TEMPLATES.get(name.rsplit("/",1)[1])==digest(body), "Workbook is not a blank reviewed template")
            with ZipFile(BytesIO(body)) as z:
                for part in z.namelist():
                    check(part.endswith((".xml",".rels")) and
                          not part.startswith(("docProps/","xl/externalLinks/","xl/embeddings/")),
                          "Unexpected workbook content")
                    data=z.read(part)
                    check(b'TargetMode="External"' not in data, "External workbook relationship")
                    text_check(name,data)
        else:
            text_check(name,body)
    license_text=files["LICENSE"]
    check(license_text==files[skill+"LICENSE"] and
          b"Copyright (c) 2026 Pooya Hayati" in license_text and
          b"Permission is hereby granted" in license_text and b"THE SOFTWARE IS PROVIDED" in license_text,
          "Project license missing or inconsistent")
    notices=files[skill+"THIRD_PARTY_NOTICES.md"]
    check(all(credit in notices for credit in
              (b"Alireza Aliniya", b"Nate Herk", b"atmirrr", b"Herk Edit Kit Use Permission",
               b"assets/OFL.txt", b"Vazirmatn", b"Pooya Hayati")) and
          b"SIL OPEN FONT LICENSE" in files[skill+"assets/OFL.txt"],"Incomplete third party notices")
    lock=json.loads(files[skill+"package-lock.json"])["packages"]
    for key,entry in lock.items():
        if key:
            check(key.startswith("node_modules/") and
                  entry.get("resolved","").startswith("https://registry.npmjs.org/") and
                  entry.get("integrity","").startswith("sha512-"), "Unpinned package in dependency lock")


def inventory(files,skill):
    lock=json.loads(files[skill+"package-lock.json"])["packages"]
    optional={}
    for name in ("asr","vision"):
        deps=[s.strip() for s in files[skill+"requirements-"+name+".txt"].decode().splitlines()
              if s.strip() and not s.lstrip().startswith("#")]
        check(deps and all(re.fullmatch(r"[a-zA-Z0-9-]+==[0-9.]+",s) for s in deps),
              "Unpinned optional requirement")
        optional[name]=deps
    return dict(npm={k:v["version"] for k,v in lock.items() if k}, optional_python=optional,
                bundled_font_sha256=FONT, license="MIT", notices="THIRD_PARTY_NOTICES.md")
