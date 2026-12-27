"""Semantic choices, review gates, cue scheduling and transcript-only command."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1]/"skills/persian-video-editor/scripts"
sys.path.insert(0,str(SCRIPTS))
from direction import direct_project
from timeline import transcript


def draft(text, **overrides):
    rows = [dict(w=s,s=i*.5,e=i*.5+.42) for i,s in enumerate(text.split())]
    data = dict(schema=1, source=dict(duration=40), words=transcript(rows,40), cuts=[],
                style="educational", events=[], transcript_source="supplied")
    return {**data, **overrides}


class Director(unittest.TestCase):
    def test_select_by_intent(self):
        for text,kind in [("وضوح تصویر یعنی تعداد پیکسل‌ها.","keyword"),
                          ("مرحلهٔ دوم فایل را ذخیره کن.", "step"),
                          ("تمرین امروز را انجام بده.", "illustration"),
                          ("کار دستی در برابر کار خودکار.", "compare")]:
            result=direct_project(draft(text),"auto")
            self.assertEqual(result["events"][0]["kind"],kind)
            self.assertEqual(result["direction"][0]["status"],"selected")
        hold=direct_project(draft("دوباره برمی‌گردیم."),"auto")
        self.assertEqual(hold["direction"][0]["status"],"hold")

    def test_sensitive_data_never_promoted(self):
        for text in ("اگر ابزار داری.", "ایمیل نفرست.", "ابزار لازم نیست.",
                     "ابزار را بردار. نه، منظورم چیز دیگری بود.", "تمرین چه فایده‌ای دارد؟",
                     "مرحلهٔ دوم ۲۵ درصد کمتر است.", "۲ نفر آمدند.", "صدای بلند یا کوتاه؟"):
            out=direct_project(draft(text),"auto")
            self.assertFalse(out["events"],text)
        for kwargs in ({"style":"minimal"},{"transcript_source":"model"}):
            self.assertFalse(direct_project(draft("ابزار کافی است.",**kwargs),"auto")["events"])

    def test_chart_requires_explicit_same_units(self):
        out=direct_project(draft("از ۱۰ ساعت به ۲ ساعت رسید."),"auto")
        self.assertFalse(out["events"])
        proposal=out["direction"][0]["proposal"]
        self.assertEqual(proposal["kind"],"chart")
        self.assertEqual([x["value"] for x in proposal["items"]],[10,2])
        for text in ("از ۱۰ ساعت به ۲ روز رسید.","از ۱۰ به ۲ ساعت رسید.","۲ ساعت و ۱۰ ساعت."):
            out=direct_project(draft(text),"auto")
            self.assertNotEqual(out["direction"][0].get("proposal",{}).get("kind"),"chart")

    def test_corrected_caption_and_edits(self):
        data=draft("واژه درست است. ابزار لازم است.",corrections=[dict(ids=["w1"],text="ایمیل")])
        out=direct_project(data,"auto")
        self.assertEqual(out["events"][0]["icon"],"mail")
        self.assertEqual(len(out["events"]),1)
        again=direct_project(out,"auto")
        self.assertEqual(out,again)
        out["cuts"]=[dict(start=1.5,end=3)]
        self.assertTrue(direct_project(out,"auto")["events"][0]["duration"]<=1.5)
        manual=dict(anchor="w1",kind="keyword",title="فقط من")
        data["events"]=[manual]
        self.assertEqual(direct_project(data,"auto")["events"][0],manual)
        self.assertNotIn("origin",manual)

    def test_matched_local_asset(self):
        cue=dict(kind="focus",file="assets/button.png",x=.7,y=.2)
        data=draft("روی دکمه ذخیره بزن.", visuals=[dict(match="دکمه ذخیره",event=cue)])
        self.assertEqual(direct_project(data,"auto")["events"][0]["anchor"],"w2")
        for path in ("../escape.png","C"+":/outside.png","https://invalid/img.png"):
            cue["file"]=path
            with self.assertRaises(ValueError):
                direct_project(data,"auto")

    def test_json_only(self):
        with tempfile.TemporaryDirectory() as d:
            raw=Path(d)/"input.json"
            raw.write_text(json.dumps(draft("مرحله اول شروع کن.")["words"]),encoding="utf8")
            cmd=[sys.executable,"-B",str(SCRIPTS/"pve.py"),"direct",str(raw),"--duration","8","--mode","auto"]
            self.assertEqual(json.loads(subprocess.check_output(cmd))["events"],[])
            result=json.loads(subprocess.check_output(cmd+["--reviewed"]))
            self.assertEqual(result["events"][0]["kind"],"step")
            self.assertNotEqual(subprocess.run(cmd+["--output",str(raw)],capture_output=True).returncode,0)
            self.assertEqual(len(json.loads(raw.read_text(encoding="utf8"))),4)


if __name__ == "__main__":
    unittest.main()
