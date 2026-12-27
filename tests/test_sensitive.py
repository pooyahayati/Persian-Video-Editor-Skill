"""Persian meaning, labels and controls. Synthetic text, not a human benchmark."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"skills/persian-video-editor/scripts"))
from direction import direct_project, legacy_cues, resolve_project
from timeline import srt, transcript


def corpus():
    commands = ["فایل را باز نکنید","حساب نسازید","دکمه را نزنید","پنجره را نبندید",
                "ایمیل نفرستید","نامتان را ننویسید","فایل را نبرید","عکس نگیرید","کالا نخرید","کد را نخوانید"]
    repeated = ["ابزار مناسب","گام اول","ایمیل را باز کن","تمرین بیشتر","این مثال مهم است",
                "برق را قطع کن","زمان کافی داریم","پژوهش لازم است","به این نمونه توجه کن","سرعت بالاست"]
    conditions = ["اگر درست است","اگه درسته","شاید","در صورتی که مجاز است","به شرط تأیید",
                  "احتمالاً","چنانچه درست است","تا وقتی آماده است","ممکن است","مگر اینکه"]
    units = ["ساعت روز","روز ساعت","هفته سال","سال هفته","ثانیه دقیقه","دقیقه ثانیه",
             "نفر درصد","تومان نفر","درصد برابر","برابر تومان"]
    corrections = ["ببخشید","منظورم","نه","اصلاح","تصحیح","درواقع","اما","اشتباه","البته","یعنی نه"]
    terms = ["Python 3.12","SQL Server 2022","GPT-4.1","Visual Studio 2022","Node.js 22",
             "Windows 11","Android 14","iOS 18","HTTP 404","USB 3.0"]
    for i in range(10):
        yield "negation", f"گام اول {commands[i]}."
        yield "condition", f"{conditions[i]}، گام اول را تأیید کن."
        a,b = units[i].split()
        yield "units", f"مقدار از {i+1} {a} به {i+2} {b} رسید."
        yield "correction", f"گام اول ذخیره کن. {corrections[i]}، لغو کن."
        yield "repetition", f"{repeated[i]}، {repeated[i]}."
        yield "identifier", f"با {terms[i]} کار می‌کنیم."


def draft(text):
    raw = [dict(w=s,s=.4*i,e=.4*i+.36) for i,s in enumerate(text.split())]
    return dict(schema=1,source={"duration":10},words=transcript(raw,10),style="educational",
                transcript_source="supplied",cuts=[],events=[])


class Sensitive(unittest.TestCase):
    def test_sixty_sensitive_phrases(self):
        cases = list(corpus())
        self.assertEqual(len(set(t for _,t in cases)),60)
        for group,text in cases:
            with self.subTest(category=group,phrase=text):
                current = draft(text)
                legacy = copy.deepcopy(current)
                legacy.pop("transcript_source")
                legacy["events"] = [dict(kind="stat",anchor="w1",title="تومان",value=10),
                                    dict(kind="step",anchor="w1",title="ثبت کن",index="اول",
                                         duration=1,origin="director",basis="stale")]
                original = copy.deepcopy(legacy)
                for data in (direct_project(current,"auto"),legacy_cues(current),legacy):
                    _,plan = resolve_project(data)
                    self.assertFalse(plan["events"],plan["events"])
                    self.assertEqual([x["id"] for x in plan["words"]],[w["id"] for w in current["words"]])
                    self.assertEqual(plan["frames"],300)
                    if group=="identifier":
                        plain=srt(plan["captions"]).translate({ord(c):None for c in "\u200e\u200f\u2066\u2069"})
                        self.assertEqual(" ".join(plain.splitlines()[2::4]),text)
                self.assertEqual(legacy,original)

    def test_safe_positive_cues_still_work(self):
        for phrase in ("گام اول پرونده را باز کن.","زمان را مدیریت کنید.","ایمیل را ثبت کنید."):
            self.assertTrue(direct_project(draft(phrase),"auto")["events"],phrase)
