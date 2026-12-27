"""Acceptance cases for time marks and mixed Persian technical speech."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1]/"skills/persian-video-editor/scripts"
sys.path.insert(0, str(SCRIPTS))
from timing import compare
from timeline import compile_plan, srt, transcript
from direction import direct_project, legacy_cues


# Each entry is an independent expected string, in reading order.
EXAMPLES = [
    "با Python 3.12 کار کن.", "روی Windows 11 اجرا کن.", "از Node.js 22 استفاده کن.",
    "این GPT-4.1 است.", "از Visual Studio 2022 شروع کن.", "با Android 14 بساز.",
    "فقط USB 3.0 را وصل کن.", "در Blender 4.2 ذخیره کن.", "نسخهٔ iOS 18 آماده است.",
    "در CSS Grid 2 ببین.", "کد HTTP 404 برگشت.", "پروژهٔ Unreal Engine 5 باز شد.",
    "مدل RTX 4090 را ببین.", "سراغ Wi-Fi 6 نرو.", "فرمت H.264 خوب است.",
    "روی Ubuntu 24.04 نصب کن.", "این فایل demo_01.py است.", "در Photoshop 2025 باز کن.",
    "گام اول API v2 را پاک نسازید.", "کلید F12 را نزنید.", "گزینهٔ Ctrl+C را نزن.",
    "این دستور git push نیست.", "روی Save کلیک نکنید.", "این جمله در Word 365 نبود.",
    "از C++ 20 استفاده نکن.", "این مدل B2B نیست.", "از GPU نمی‌شود گذشت.",
    "در Teams می شود دید.", "گزینهٔ File را باز کن؟", "با Python 3.12 و GPT-4.1.",
    "در SQL Server 2022 نسازید.", "از .NET 8 استفاده کن.", "گزینهٔ IPv6 را نبندید.",
    "این نسخه Vue 3، درست است.", "در macOS 15 بررسی کن.", "فایل data-2.csv را نفرستید.",
]


def project(text):
    raw = [dict(text=t, start=.25*i, end=.25*i+.2) for i,t in enumerate(text.split())]
    return dict(schema=1, source=dict(duration=6), words=transcript(raw,6), cuts=[], events=[],
                style="educational", transcript_source="supplied")


class MarkTests(unittest.TestCase):
    def test_numeric_identity(self):
        for spoken, alternative in [("۱۲٫۵","125"), ("−۱۲٫۵","+12.5"), ("-1","1"),
                                    ("۲٪","2"), ("۳کیلو","۳گرم"), ("-0","+0"),
                                    ("3.12.1","31.21"), ("1 2","12"), ("۵ms","5s"), ("۱۲٫۵","۱۲۵.")]:
            with self.subTest(alternative=alternative), self.assertRaises(ValueError):
                compare(project(spoken)["words"], [dict(id="w1",text=alternative,start=0)],100)
        for spoken, other in [("۱۲٫۵","12.5"), ("−١٢٫٥٪","-12.5%"), ("۳کیلو","3کیلو")]:
            self.assertEqual(compare(project(spoken)["words"],
                                     [dict(id="w1",text=other,start=0)],100)["over_tolerance"],0)

    def test_strict_cli(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            edit = root/"edit.json"
            edit.write_text(json.dumps(project("۱۲٫۵ درصد")),encoding="utf8")
            original = edit.read_bytes()
            def check(text="12.5",start=0, *opts, code=0):
                marks = root/"marks.json"
                marks.write_text(json.dumps([dict(id="w1",text=text,start=start)]),encoding="utf8")
                p = subprocess.run([sys.executable,"-B",SCRIPTS/"pve.py","timing",root,
                                    "--marks",marks,*opts],capture_output=True)
                self.assertEqual(p.returncode,code,p.stderr)
                if code != 1:
                    return json.loads(p.stdout)
            self.assertEqual(check("۱۲٫۵",1)["worst_abs_ms"],1000)
            check("125",0,code=1)
            self.assertEqual(check("12.5",.1,"--strict","--min-coverage","0.5")["coverage"],.5)
            self.assertFalse(check("12.5",1,"--strict","--min-coverage","0.5",code=2)["passed"])
            self.assertFalse(check("۱۲٫۵",0,"--strict",code=2)["passed"])
            for bad in ("-1","nan","1.1"):
                check("12.5",0,"--min-coverage",bad,code=1)
            self.assertEqual(edit.read_bytes(),original)


class MixedTests(unittest.TestCase):
    def test_examples(self):
        for phrase in EXAMPLES:
            with self.subTest(phrase=phrase):
                result = compile_plan(project(phrase))
                self.assertEqual(" ".join(w["text"] for w in result["words"]),phrase)
                groups = result["captions"]
                plain = " ".join(srt(groups).splitlines()[2::4])
                self.assertEqual(plain.translate({ord(c):None for c in "\u200e\u200f\u2066\u2069"}),phrase)
        self.assertIn("\u2066Python 3.12\u2069",srt(compile_plan(project(EXAMPLES[0]))["captions"]))

    def test_keep_version_together(self):
        data = project("حالا روی این دستگاه Python 3.12 نصب کن.")
        self.assertIn("\u2066Python 3.12\u2069",srt(compile_plan(data)["captions"]))
        self.assertEqual(compile_plan(project("هزینه 10 تومان است."))["words"][1]["text"],"۱۰")

    def test_prose_number_and_author_spelling(self):
        draft = project("در Python 3.12 عدد 15 تومان بود.")
        draft["corrections"] = [dict(ids=["w5"], text="15")]
        plan = compile_plan(draft)
        self.assertEqual(plan["words"][4]["text"],"۱۵")
        self.assertEqual([w for g in plan["captions"] for w in g["words"]][4]["text"],"15")
        self.assertEqual(compile_plan(project("برای API 12 درصد"))["words"][2]["text"],"۱۲")
        draft = project("روی نگارش 3.12 اجرا کن.")
        draft["corrections"] = [dict(ids=["w2"], text="Python")]
        self.assertEqual([w for g in compile_plan(draft)["captions"] for w in g["words"]][2]["text"],"3.12")

    def test_review_only(self):
        for verb in ("نسازید","نزنید","نبندید","نبود","نشد","نمی‌شود","ندانید","پاک نکن"):
            draft = project("گام اول دکمه را "+verb+".")
            with self.subTest(verb=verb):
                self.assertFalse(direct_project(draft,"auto")["events"])
                self.assertFalse(legacy_cues(draft)["events"])
                self.assertIn("negation",[f.get("code") for f in compile_plan(draft)["review"]])
        for phrase,code in [("می شود دید.","zwnj"),("نمیخواهم.","zwnj"),
                            ("چرا , اینجا ؟","punctuation"),("گزینه؟؟","punctuation")]:
            self.assertIn(code,[f.get("code") for f in compile_plan(project(phrase))["review"]])
        draft = project("گام اول فایل را ذخیره کن.")
        draft["corrections"] = [dict(ids=["w5","w6"],text="پاک نسازید.")]
        self.assertFalse(direct_project(draft,"auto")["events"])
        self.assertTrue(direct_project(project("گام اول فایل را ذخیره کن."),"auto")["events"])


if __name__ == "__main__":
    unittest.main()
