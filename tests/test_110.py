"""Language, editorial accountability, speaker position and geometry regressions."""
from copy import deepcopy
import unittest

from test_direction import draft
from direction import direct_project, legacy_cues, resolve_project
from editorial import negated
from timeline import build_timeline, compile_plan
from pve import preview


class PersianDecisions(unittest.TestCase):
    def auto(self, text, **kwargs):
        return direct_project(draft(text,**kwargs),"auto")

    def test_equivalent_phrasings(self):
        for a,b,kind in [
            ("مرحلهٔ اول فایل را باز کن.","اول از همه فایل را باز کن.","step"),
            ("گام اول وارد شوید.","ابتدا وارد شوید.","step"),
            ("رزولوشن یعنی تعداد پیکسل‌ها.","منظور از رزولوشن، تعداد پیکسل‌هاست.","keyword"),
            ("روش دستی در برابر روش خودکار.","فرق روش دستی با روش خودکار را ببین.","compare"),
            ("نسخه اول در برابر نسخه دوم.","تفاوت نسخه اول با نسخه دوم رو ببین.","compare"),
        ]:
            with self.subTest(b=b):
                events=[self.auto(t)["events"][0] for t in (a,b)]
                self.assertEqual([e["kind"] for e in events],[kind,kind])
                for field in ("title","index","right","left"):
                    self.assertEqual(events[0].get(field),events[1].get(field))
        self.assertFalse(self.auto("اول از همه سلامت باشیم.")["events"])
        self.assertFalse(self.auto("منظور از این واژه چیست؟")["events"])

    def test_colloquial_and_negative_pairs(self):
        for t in ("نشون","نشون داد","نشان داد","نشون می‌دهد"):
            self.assertFalse(negated(t))
        for t in ("نشو","نشوید","نشان نده","نشون نده","نشون نمی‌ده","ندارم","نکن"):
            self.assertTrue(negated(t),t)
        self.assertEqual(self.auto("پژوهش تازه نشون داده زمان کمتر شده.")["events"][0]["icon"],"search")
        for t in ("تمرین را نشون نده.","هوش مصنوعی ابزاره، نه جایگزین.",
                  "اول از همه وارد شو. نه، صبر کن.","فرق ابزار دستی با خودکار چیه؟",
                  "اگر ابزار دارید، ابتدا وارد شوید.","ایمیل را بفرست. ببخشید، صبر کن."):
            self.assertFalse(self.auto(t)["events"],t)

    def test_specific_examples_and_merged_corrections(self):
        e=self.auto("برای مثال برق به دستگاه توان می‌دهد.")["events"][0]
        self.assertEqual((e["icon"],e["anchor"]),("bolt","w3"))
        e=self.auto("یک پیش‌نویس نامه بساز.")["events"][0]
        self.assertEqual(e["icon"],"mail")
        p=self.auto("اصلاح واژه فایل را باز کن.",
                    corrections=[dict(ids=["w1","w2"],text="اول از همه")])
        self.assertEqual(p["events"][0]["anchor"],"w1")
        self.assertEqual(p["events"][0]["title"],"فایل را باز کن")

    def test_quantities_review_only(self):
        for sentence,values in [
            ("از ده ساعت به دو ساعت رسید.",[10,2]),
            ("از ۱۰ ساعت به ۲ ساعت رسید.",[10,2]),
            ("از بیست و پنج روز به هفده روز رسید.",[25,17]),
            ("از منفی سه درصد به مثبت دو درصد رسید.",[-3,2]),
            ("از صد و دو نفر به سیصد و چهل و شش نفر رسید.",[102,346]),
        ]:
            p=self.auto(sentence)
            self.assertFalse(p["events"])
            d=p["direction"][0]
            self.assertEqual(d["status"],"review")
            self.assertEqual([x["value"] for x in d["proposal"]["items"]],values)
        for t in ("از ده روز به دو ساعت رسید.","از ده به دو روز رسید.",
                  "از بیست و سی ساعت به دو ساعت رسید.","از ده روز به دو رسید.",
                  "از ده هزار و دو ساعت به پنج ساعت رسید."):
            self.assertNotEqual(self.auto(t)["direction"][0].get("proposal",{}).get("kind"),"chart")
        for t in ("دو ساعت گذشته.","پانزده نفر آمدند.","سه درصد بود."):
            p=self.auto(t)
            self.assertFalse(p["events"])
            self.assertEqual(p["direction"][0]["proposal"]["kind"],"stat")

    def test_trust_is_independent_of_file_kind(self):
        for src in ("supplied","aligned","model","unverified",None):
            args=draft("تمرین را انجام بده.",transcript_source=src)
            for func in (legacy_cues, lambda p:direct_project(p,"auto")):
                self.assertFalse(func(args)["events"])
                self.assertTrue(func(dict(args,transcript_reviewed=True))["events"])
        for bad in ("true",1,None):
            with self.assertRaisesRegex(ValueError,"transcript_reviewed"):
                self.auto("تمرین را انجام بده.",transcript_reviewed=bad)

    def test_queue_and_suggestion_survive_snapshot(self):
        p=direct_project(draft("آیا پیش‌نویس درست است؟ سپس تمرین را انجام بده."),"suggest")
        snapshot,plan=resolve_project(p)
        self.assertEqual([x["status"] for x in snapshot["direction"]],["review","suggested"])
        self.assertEqual(snapshot["review_queue"],plan["review_queue"])
        self.assertEqual([x["anchor"] for x in plan["review_queue"] if x["source"]=="direction"],["w1","w5"])
        self.assertFalse(plan["events"])
        self.assertEqual(snapshot,resolve_project(snapshot)[0])

    def test_mixed_queue_and_manual_lock(self):
        p=draft("ابزار لازم نیست. متن بعدی.",
                events=[dict(kind="keyword",anchor="w1",title="دیدگاه گوینده",origin="manual")],
                review=[dict(first="w1",reason="check")])
        result=self.auto("ابزار لازم نیست.")
        self.assertTrue({"direction","language"} <= {r["source"] for r in result["review_queue"]})
        out=direct_project(p,"auto")
        self.assertEqual(out["coverage"][0]["decision"],"visual")
        self.assertEqual(out["coverage"][0]["events"][0]["origin"],"manual")
        self.assertEqual(out["coverage"][1]["decision"],"pending")
        self.assertIn("transcript",{r["source"] for r in out["review_queue"]})
        self.assertEqual(compile_plan(out)["events"][0]["title"],"دیدگاه گوینده")

    def test_manual_visual_does_not_hide_risky_decision(self):
        p=self.auto("آیا باید این کار را انجام دهیم؟",
                    events=[dict(kind="keyword",anchor="w1",title="پرسش",origin="manual")])
        self.assertEqual(p["coverage"][0]["decision"],"visual")
        self.assertTrue(any("preserve context" in row["reason"] for row in p["review_queue"]))

    def test_spoken_stat_rejects_partial_match(self):
        for text,anchor in [("بیست و پنج نفر آمدند.","w3"),("منفی پنج درصد بود.","w2")]:
            event=dict(kind="stat",title="نفر" if anchor=="w3" else "درصد",
                       origin="manual",verified=True,anchor=anchor,value=5)
            self.assertFalse(compile_plan(draft(text,events=[event]))["events"])
            event.update(anchor="w1",value=25 if anchor=="w3" else -5)
            self.assertTrue(compile_plan(draft(text,events=[event]))["events"])

    def test_restyle_keeps_selection_but_redraft_reconsiders(self):
        out=self.auto("تمرین را انجام بده.")
        out["style"]="minimal"
        self.assertEqual(compile_plan(out)["events"][0]["kind"],"illustration")
        redo=direct_project(out,"auto")
        self.assertFalse(redo["events"])
        self.assertEqual(resolve_project(redo)[0]["direction"][0]["status"],"review")

    def test_speaker_reason_stale_after_change(self):
        p=self.auto("ایمیل را بفرست.")
        p["speaker_notes"]={"w1":dict(basis=p["coverage"][0]["basis"],reason="دست گوینده مهم است")}
        planned=direct_project(p,"auto")
        self.assertFalse(planned["events"])
        self.assertEqual(planned["coverage"][0]["decision"],"speaker")
        planned["corrections"]=[dict(ids=["w2"],text="همین حالا")]
        result=direct_project(planned,"auto")
        self.assertEqual(result["coverage"][0]["decision"],"pending")
        self.assertIn("recheck speaker",result["review_queue"][-1]["reason"])
        p["speaker_notes"]["w1"]["reason"]="  "
        with self.assertRaises(ValueError):
            direct_project(p,"auto")


class Composition(unittest.TestCase):
    def scene(self,orientation="portrait",side="top",share=50):
        return draft("واژه دوم برای آموزش.",
                     orientation=orientation,composition=dict(enabled=True,speaker_position=side,speaker_percent=share),
                     events=[dict(kind="keyword",anchor="w2",title="تصویر")])

    def test_all_integer_shares_and_sides(self):
        for orientation,w,h in [("portrait",1080,1920),("landscape",1920,1080)]:
            for side in (["top","bottom"] if w<h else ["left","right","top","bottom"]):
                for share in range(40,61):
                    data=self.scene(orientation,side,share)
                    plan=compile_plan(data)
                    a=plan["speaker_box"]
                    b=plan["events"][0]["panel"]
                    self.assertEqual(a["w"]*a["h"]+b["w"]*b["h"],w*h)
                    k,v=("x","w") if side in ("left","right") else ("y","h")
                    self.assertAlmostEqual(a[v]*100/(a[v]+b[v]),share,delta=.1)
                    self.assertEqual(a[k],0 if side in ("left","top") else b[v])
                    self.assertEqual(b[k],a[v] if side in ("left","top") else 0)

    def test_bad_values_and_unknown_settings(self):
        for t in (39,61,True,40.5,"50",None):
            with self.assertRaises(ValueError):
                build_timeline(self.scene(share=t))
        for args in (("wide","top"),("portrait","left"),("landscape","auto")):
            with self.assertRaises(ValueError):
                build_timeline(self.scene(*args))
        p=self.scene()
        p["composition"]["extra"]=0
        with self.assertRaises(ValueError):
            build_timeline(p)

    def test_conflict_off_and_removed_anchor(self):
        data=self.scene()
        data["events"].append(dict(kind="zoom",anchor="w1",duration=1))
        plan=compile_plan(data)
        self.assertNotIn("panel",plan["events"][-1])
        self.assertTrue(plan["warnings"])
        data["events"].pop()
        data["events"][0].update(split=False,panel=dict(w=1))
        self.assertNotIn("panel",compile_plan(data)["events"][0])
        data["cuts"]=[dict(start=.48,end=.95)]
        self.assertFalse(compile_plan(data)["events"])

    def test_board_contained_preview_and_cut(self):
        p=self.scene("landscape","bottom",60)
        p["events"]=[dict(kind="board",anchor="w1",label="درس",region=[0,0,.4,.4])]
        p["cuts"]=[dict(start=1.46,end=1.49)]
        original=deepcopy(p)
        plan=compile_plan(p)
        e=plan["events"][0]
        self.assertLessEqual(e["end"],1.5)
        self.assertLessEqual(e["box"]["y"]+e["box"]["h"]+92,e["panel"]["h"]-164)
        self.assertEqual(preview(plan,1)["events"][0]["end"],1)
        self.assertEqual(p,original)

    def test_default_project_is_still_single_portrait(self):
        p=compile_plan(draft("محتوای ساده."))
        self.assertEqual(p["orientation"],"portrait")
        self.assertFalse(p["composition"]["enabled"])


if __name__=="__main__":
    unittest.main()
