"""Regression outcomes for reviewed edits, independent of any recording or model."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"skills/persian-video-editor/scripts"))
from direction import direct_project, legacy_cues, resolve_project
from media import choose_audio
from unittest.mock import patch
from timeline import compile_plan, transcript


def draft(text, **fields):
    raw = [dict(w=s,s=i*.4,e=i*.4+.32) for i,s in enumerate(text.split())]
    p = dict(schema=1, source=dict(duration=20), style="educational", cuts=[], events=[],
             words=transcript(raw,20), transcript_source="reviewed")
    return {**p,**fields}


class TrackSelection(unittest.TestCase):
    def choose(self, levels, defaults=(), requested=None):
        info = dict(audio_tracks=[dict(track=i,stream=i+1,default=i in defaults)
                                  for i in range(len(levels))])
        with patch("media.peak_db",side_effect=lambda source, i: levels[i]):
            return choose_audio(None,info,requested)

    def test_explicit_and_default(self):
        self.assertEqual(self.choose([-10,-19],[1])["track"],1)
        self.assertEqual(self.choose([-10,-19],[1],0)["track"],0)
        self.assertEqual(self.choose([-91,-10],[0])["track"],1)
        self.assertEqual(self.choose([-91,-10],[1],0)["track"],0)
        for invalid in [-1,2,True,0.0,"0"]:
            with self.assertRaisesRegex(ValueError,"audio-track"):
                self.choose([-10,-12],[0],invalid)

    def test_ambiguity_fails_closed(self):
        for levels,defaults in [([-10,-17],[]),([-15,-19],[0,1]),([-91,-16,-14],[0]),
                                ([-91,-91],[0])]:
            with self.assertRaisesRegex(ValueError,"audio-track"):
                self.choose(levels,defaults)


class CutValidation(unittest.TestCase):
    def test_strict_enabled_and_locations(self):
        for value in ("false","true",0,1,2.4,None,[],{}):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError,r"cuts\[0\]\.enabled"):
                compile_plan(draft("یک دو سه",cuts=[dict(start=.35,end=.75,enabled=value)]))
        for value,expected in [(False,["یک","دو","سه"]),(True,["یک","سه"])]:
            p=draft("یک دو سه",cuts=[dict(start=.35,end=.75,enabled=value)])
            self.assertEqual([w["text"] for w in compile_plan(p)["words"]],expected)

    def test_invalid_cut_times_even_when_disabled(self):
        for broken in [None,"",{"enabled":False},dict(start=True,end=2),dict(start=-1,end=.3),
                       dict(start=2,end=float("nan")),dict(start=1,end=1),dict(start=.1,end=22),
                       dict(start=.2,end=.2001),dict(start=1,end=0,enabled=False)]:
            with self.subTest(broken=broken), self.assertRaisesRegex(ValueError,r"cuts\[0\]"):
                compile_plan(draft("سلام دنیا",cuts=[broken]))
        for bad in [None,{},False,""]:
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError,"cuts"):
                compile_plan(draft("سلام دنیا",cuts=bad))

    def test_bad_anchor_is_not_an_intentional_removal(self):
        p=draft("یک دو سه",events=[dict(kind="keyword",anchor="w99",title="نمونه")])
        with self.assertRaisesRegex(ValueError,r"events\[0\]\.anchor"):
            compile_plan(p)
        p["events"][0]["anchor"]="w2"
        p["cuts"]=[dict(start=.35,end=.75)]
        plan=compile_plan(p)
        self.assertFalse(plan["events"])
        self.assertIn("w2",plan["warnings"][0])


class CueSafety(unittest.TestCase):
    def test_cut_then_restore_keeps_manual_selection(self):
        original=draft("یک دو سه",events=[dict(kind="keyword",anchor="w2",title="دو")])
        original["cuts"]=[dict(start=.35,end=.75)]
        edited=direct_project(original,"auto")
        self.assertFalse(compile_plan(edited)["events"])
        edited["cuts"][0]["enabled"]=False
        self.assertEqual(compile_plan(edited)["events"][0]["title"],"دو")

    def test_full_removal_of_corrected_span(self):
        p=direct_project(draft("گام اول وارد شو. ادامه بده."),"auto")
        p["corrections"]=[dict(ids=["w3","w4"],text="ذخیره کن.")]
        p["cuts"]=[dict(start=0,end=1.55)]
        self.assertFalse(compile_plan(p)["events"])
        p["cuts"][0]["enabled"]=False
        self.assertEqual(compile_plan(p)["events"][0]["title"],"ذخیره کن")

    def test_legacy_illustration_changes_and_then_stops(self):
        p=legacy_cues(draft("ابزار لازم است."))
        self.assertEqual(p["events"][0]["origin"],"auto-cues")
        p["corrections"]=[dict(ids=["w1"],text="ایمیل")]
        self.assertEqual(compile_plan(p)["events"][0]["icon"],"mail")
        p["corrections"]=[dict(ids=["w1"],text="نماد")]
        self.assertFalse(compile_plan(p)["events"])

    def test_legacy_untagged_idea_requires_review_after_edit(self):
        old = dict(kind="illustration",title="ابزار",icon="tools",anchor="w1")
        data = draft("ابزار لازم است.",events=[old],ideas=[dict(proposal=old,needs_review=False)])
        self.assertEqual(compile_plan(data)["events"][0]["icon"],"tools")
        data["corrections"]=[dict(ids=["w1"],text="ایمیل")]
        snapshot, plan=resolve_project(data)
        self.assertFalse(plan["events"])
        self.assertEqual(plan["review"][-1]["proposal"],old)
        self.assertEqual(snapshot["ideas"][0]["proposal"]["icon"],"mail")
        self.assertIn("ایمیل",snapshot["beats"][0]["excerpt"])
        self.assertEqual(data["events"],[old])

    def test_new_reversal_and_mixed_manual_lane(self):
        p=direct_project(draft("ابزار خوب است. بعد ادامه بده."),"auto")
        self.assertTrue(p["events"])
        p["corrections"]=[dict(ids=["w4"],text="ببخشید")]
        self.assertFalse(compile_plan(p)["events"])
        p["corrections"]=[]
        p["events"].append(dict(kind="keyword",title="دستی",anchor="w1"))
        self.assertEqual([e["title"] for e in compile_plan(p)["events"]],["دستی"])

    def test_signed_decimal_and_user_confirmed_chart(self):
        event=dict(kind="stat",anchor="w2",title="درصد",value=-2.5,origin="manual",verified=True)
        p=draft("تغییر −۲٫۵ درصد است.",events=[event])
        self.assertEqual(compile_plan(p)["events"][0]["value"],-2.5)
        p["events"][0]["value"]=2.5
        self.assertFalse(compile_plan(p)["events"])
        p["events"]=[dict(kind="chart",anchor="w2",unit="درصد",origin="manual",verified=True,
                        items=[dict(label="اول",value=-2.5),dict(label="دوم",value=3)])]
        self.assertEqual(compile_plan(p)["events"][0]["unit"],"درصد")
        p["events"][0]["verified"]="true"
        with self.assertRaisesRegex(ValueError,"verified"):
            compile_plan(p)

    def test_unattributed_claims_quarantined_on_import(self):
        for event in [dict(kind="stat",anchor="w2",title="تومان",value=15),
                      dict(kind="chart",anchor="w2",unit="تومان",
                           items=[dict(label="اول",value=15),dict(label="دوم",value=30)])]:
            p=draft("قیمت ۱۵ تومان نبود.",events=[event])
            original=copy.deepcopy(p)
            plan=compile_plan(p)
            self.assertFalse(plan["events"])
            self.assertEqual(plan["review"][-1]["proposal"],event)
            updated=direct_project(p,"auto")
            self.assertFalse(updated["events"])
            self.assertIn(event,[r.get("proposal") for r in updated["review"]])
            self.assertEqual(direct_project(updated,"auto"),updated)
            self.assertEqual(p,original)

    def test_numeric_review_is_independent_of_transcript_review(self):
        for origin in ("supplied","model","aligned","reviewed"):
            for text in ("قیمت ۱۵ تومان نبود.","اگر ۱۵ تومان باشد.","هزینه ۱۰ تومان بود. ببخشید ۲۰ تومان بود.",
                         "زمان از ۳ ساعت به ۲ ساعت رسید.","زمان ۳ ساعت است."):
                with self.subTest(origin=origin,text=text):
                    data=direct_project(draft(text,transcript_source=origin),"auto")
                    self.assertFalse(data["events"])
                    self.assertEqual(data["direction"][0]["status"],"review")

    def test_only_explicit_verified_number_passes(self):
        cue=dict(kind="stat",title="تومان",anchor="w2",value=15,origin="manual")
        p=draft("قیمت ۱۵ تومان است.",events=[cue])
        self.assertFalse(compile_plan(p)["events"])
        cue["verified"]=True
        self.assertEqual(compile_plan(p)["events"][0]["value"],15)
        for key,value in [("value",16),("title","ساعت")]:
            altered={**p,"events":[{**cue,key:value}]}
            self.assertFalse(compile_plan(altered)["events"])
        p["corrections"]=[dict(ids=["w2"],text="۱۶")]
        self.assertFalse(compile_plan(p)["events"])
        self.assertEqual(cue["value"],15)

    def test_changed_text_rebuilds_only_affected_automatic_cue(self):
        p=draft("گام اول ذخیره کن. گام دوم ارسال کن.")
        for w in p["words"][4:]:
            w["start"]+=5
            w["end"]+=5
        p=direct_project(p,"auto")
        self.assertEqual(len(p["events"]),2)
        untouched=copy.deepcopy(p["events"][1])
        p["corrections"]=[dict(ids=["w3","w4"],text="بارگذاری کن.")]
        original=copy.deepcopy(p)
        plan=compile_plan(p)
        self.assertEqual(plan["events"][0]["title"],"بارگذاری کن")
        self.assertNotEqual(plan["events"][0]["basis"],p["events"][0]["basis"])
        self.assertEqual({k:v for k,v in plan["events"][1].items() if k not in ("start","end")},untouched)
        self.assertEqual(compile_plan(p),plan)
        self.assertEqual(p,original)

    def test_prior_director_event_without_fingerprint_is_refreshed(self):
        p=draft("گام اول ذخیره کن.",director="auto",
                events=[dict(kind="step",anchor="w1",origin="director",title="ذخیره کن")])
        p["corrections"]=[dict(ids=["w3"],text="بارگذاری")]
        self.assertEqual(compile_plan(p)["events"][0]["title"],"بارگذاری کن")
        p["corrections"]=[dict(ids=["w1","w2"],text="لطفاً")]
        self.assertFalse(compile_plan(p)["events"])

    def test_cut_manual_lock_and_no_resurrection(self):
        p=direct_project(draft("گام اول ذخیره کن. ادامه بده."),"auto")
        p["cuts"]=[dict(start=1.55,end=2.35)]
        plan=compile_plan(p)
        self.assertLessEqual(plan["events"][0]["end"],1.57)
        p["cuts"]=[dict(start=0,end=1.55)]
        self.assertFalse(compile_plan(p)["events"])
        p["cuts"]=[]
        p["events"]=[]
        self.assertFalse(compile_plan(p)["events"])
        p["events"]=[dict(kind="step",title="انتخاب من",anchor="w1",origin="manual")]
        p["corrections"]=[dict(ids=["w3"],text="بارگذاری")]
        saved=copy.deepcopy(p)
        plan=compile_plan(p)
        self.assertEqual(plan["events"][0]["title"],"انتخاب من")
        self.assertTrue(any("w1" in w for w in plan["warnings"]))
        self.assertEqual(p,saved)


if __name__=="__main__":
    unittest.main()
