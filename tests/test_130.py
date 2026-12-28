"""Timing, layout, fallbacks and word excerpts without optional recognition models."""
from copy import deepcopy
import unittest

from test_direction import draft
import brief
from excerpt import around,choices,preview,slice_plan
from timeline import build_timeline,compile_plan
from vision import framing


def keyword(n,duration=1.2):
    return dict(kind="keyword",title="واژه",anchor="w"+str(n),duration=duration)


def example(**spec):
    row=dict(first="w3",last="w10")
    row.update(spec)
    return draft("ما در این نمونه تصویر را با AI بهتر می‌سازیم و تمام.",
                 source=dict(duration=7,width=360,height=640),
                 composition=dict(enabled=True,ranges=[row]),
                 events=[keyword(4),keyword(7)])


class Panels(unittest.TestCase):
    def test_simultaneous_text_persists_in_single_interval(self):
        data=example(speaker_percent=42,speaker_position="bottom",transition_frames=6)
        data["events"][0]["duration"]=2.25
        original=deepcopy(data)
        plan=compile_plan(data)
        r,=plan["panels"]
        a,b=plan["events"]
        self.assertEqual((r["start_frame"],r["stop_frame"],r["transition_frames"]),(30,148,6))
        self.assertEqual([a["slot"],b["slot"]],[0,1])
        self.assertEqual((r["speaker_box"]["y"],r["speaker_percent"]),(r["panel"]["h"],42))
        self.assertEqual(r["anchors"],["w4","w7"])
        self.assertEqual(data,original)
        self.assertEqual(a["panel"],b["panel"])

    def test_positions_caption_reserve_and_multiple_ranges(self):
        for orientation in ("landscape","portrait"):
            for side in (("left","right","top","bottom") if orientation=="landscape" else ("top","bottom")):
                for share in (40,60):
                    data=example(speaker_percent=share,speaker_position=side,caption_position="top")
                    data["orientation"]=orientation
                    data["events"][0].update(duration=2.3)
                    plan=build_timeline(data)
                    a,b=[e["content_box"] for e in plan["events"]]
                    r,=plan["panels"]
                    self.assertGreaterEqual(a["y"],r["panel"]["y"]+164)
                    self.assertTrue(a["x"]>=b["x"]+b["w"] or b["y"]>=a["y"]+a["h"])
        data=example(first="w2",last="w6",speaker_percent=40)
        data["composition"]["ranges"].append(dict(first="w7",last="w12",speaker_percent=60))
        self.assertEqual([r["speaker_percent"] for r in build_timeline(data)["panels"]],[40,60])

    def test_board_and_caption_share_geometry(self):
        data=example(caption_position="top")
        data["events"]=[dict(kind="board",region=[.1,.1,.6,.6],anchor="w5",label="درس")]
        e,=build_timeline(data)["events"]
        self.assertGreater(e["box"]["y"],e["panel"]["y"]+265)
        self.assertLessEqual(e["box"]["y"]+e["box"]["h"]+92,e["panel"]["y"]+e["panel"]["h"])

    def test_internal_cut_and_restoration(self):
        data=example()
        data["cuts"]=[dict(start=.46,end=.96),dict(start=2.46,end=2.96)]
        plan=build_timeline(data)
        scene,=plan["panels"]
        self.assertEqual((scene["start_frame"],scene["stop_frame"]),(15,118))
        self.assertEqual([round(e["start"],2) for e in plan["events"]],[1.,2.])
        self.assertTrue(any("داخلی" in w for w in plan["warnings"]))
        data["cuts"]=[]
        self.assertEqual(build_timeline(data)["panels"][0]["start_frame"],30)

    def test_dropped_boundaries_and_content(self):
        for start in (1.,4.5):
            data=example(fallback="skip")
            data["cuts"]=[dict(start=start,end=start+.46)]
            plan=build_timeline(data)
            self.assertFalse(plan["events"] or plan["panels"])
            self.assertTrue(any("تکیه‌گاه" in w for w in plan["warnings"]))
        data=example(anchors=["w4","w7"])
        data["cuts"]=[dict(start=1.5,end=1.96)]
        plan=build_timeline(data)
        self.assertEqual(plan["panels"][0]["anchors"],["w7"])
        self.assertTrue(any("w4" in w for w in plan["warnings"]))

    def test_conflict_fallback(self):
        for other in (dict(kind="zoom"),dict(kind="subject",effect="blur"),
                      dict(kind="keyword",title="مستقل",split=False)):
            data=example()
            data["events"].append(dict(other,anchor="w6",duration=.25))
            plan=build_timeline(data)
            self.assertFalse(plan["panels"])
            self.assertFalse(any("panel" in e for e in plan["events"]))
            self.assertTrue(any("تداخل" in w for w in plan["warnings"]))
        self.assertEqual([e["anchor"] for e in plan["events"]],["w6","w7"])
        self.assertEqual(len(data["events"]),3)
        data=example(first="w4",last="w4")
        self.assertFalse(build_timeline(data)["panels"])

    def test_face_and_movement_fallback(self):
        second=[(.03,.1,.26,.45),(.55,.1,.79,.51)]
        for detections in ([second]*4,[[second[i%2]] for i in range(6)]):
            data=example()
            data["framing"]=framing(detections,16/9)
            plan=build_timeline(data)
            self.assertFalse(plan["panels"])
            self.assertTrue(any("چهره" in m for m in plan["warnings"]))

    def test_strict_options_and_input_shape(self):
        for changes in (dict(first="none"),dict(first="w11"),dict(last="w1"),dict(unknown=1),
                        dict(transition_frames=11),dict(transition_frames=5),dict(transition_frames=8.),
                        dict(fallback="force"),dict(speaker_position="left"),dict(speaker_percent=True),
                        dict(anchors=["w4","w4"]),dict(anchors=["w2"]),dict(caption_position="side")):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                build_timeline(example(**changes))
        data=example()
        data["composition"]["ranges"].append(dict(first="w10",last="w12"))
        with self.assertRaises(ValueError):
            build_timeline(data)
        data=example()
        data["events"]=[keyword(3,3),keyword(4,3),keyword(5,2)]
        with self.assertRaises(ValueError):
            build_timeline(data)

    def test_group_only_nearby_graphics_and_keep_legacy_behavior(self):
        data=example()
        data["composition"]=dict(enabled=True)
        old=build_timeline(data)
        self.assertNotIn("panels",old)
        self.assertTrue(all("panel" in e for e in old["events"]))
        data["composition"]["grouped"]=True
        plan=build_timeline(data)
        self.assertEqual(len(plan["panels"]),1)
        self.assertEqual(plan["events"][0]["end"],plan["events"][1]["start"])
        data["cuts"]=[dict(start=2.46,end=2.96)]
        self.assertEqual(len(build_timeline(data)["panels"]),2)
        data["cuts"]=[]
        data["events"]=[keyword(1),keyword(11)]
        self.assertEqual(len(build_timeline(data)["panels"]),2)

    def test_intake_opt_in_and_explicit_ranges(self):
        x=brief.validate(dict(brief.DEFAULTS,group_panels=True))
        data=example()
        with self.assertRaises(ValueError):
            brief.apply(data,x)
        self.assertEqual(len(build_timeline(brief.apply(data,brief.DEFAULTS))["panels"]),1)
        data["composition"]={}
        plan=build_timeline(brief.apply(data,x))
        summary=brief.audit(plan,x)
        self.assertEqual((summary["panel_count"],summary["panel_cues"]),(1,2))
        with self.assertRaises(ValueError):
            brief.validate(dict(x,group_panels=1))


    def test_form_ranges_replay_revise_remove_and_reject_invalid(self):
        data=example()
        data["composition"]={}
        x=brief.validate(dict(brief.DEFAULTS,panel_ranges=[dict(first="w3",last="w10",speaker_percent=46)]))
        original=brief.apply(data,x)
        restored=brief.apply(original,x)
        self.assertEqual(build_timeline(restored)["panels"][0]["speaker_percent"],46)
        removed=brief.apply(original,brief.DEFAULTS)
        self.assertNotIn("ranges",removed["composition"])
        self.assertNotIn("panels",build_timeline(removed))
        for value in (None,[],["bad"],[dict(first="w1",last="w4",speaker_percent=61)]):
            with self.assertRaises(ValueError):
                brief.validate(dict(brief.DEFAULTS,panel_ranges=value))
        with self.assertRaises(ValueError):
            brief.validate(dict(x,group_panels=True))
        with self.assertRaises(ValueError):
            build_timeline(brief.apply(data,dict(x,panel_ranges=[dict(first="w88",last="w1")])))

    def test_full_frame_fallback_avoids_stacking(self):
        data=example()
        data["events"][0]["duration"]=2.5
        data["composition"]["enabled"]=False
        plan=build_timeline(data)
        self.assertEqual([e["anchor"] for e in plan["events"]],["w4"])
        self.assertFalse(plan["panels"])
        self.assertTrue(any("w7" in s for s in plan["warnings"]))
        data["composition"]["ranges"]=None
        with self.assertRaises(ValueError):
            build_timeline(data)


class Excerpts(unittest.TestCase):
    def test_whole_panel_context_and_ui_match(self):
        data=example()
        data["corrections"]=[dict(ids=["w7","w8"],text="با هوش مصنوعی")]
        plan=build_timeline(data)
        original=deepcopy(plan)
        shot=around(plan,"w8")
        self.assertEqual((shot["excerpt"]["first_frame"],shot["frames"]),(0,178))
        target=next(w for w in choices(plan) if w["id"]=="w8")
        self.assertEqual((target["text"],target["end"]),("با هوش مصنوعی",178/30))
        self.assertEqual(original,plan)
        shot=around(plan,"w8",.25,.25)
        self.assertEqual(shot["keeps"][0]["first"],22)
        self.assertEqual(shot["panels"][0]["start_frame"],8)
        self.assertEqual(shot["panels"][0]["stop_frame"],126)

    def test_deleted_word_limits_and_edges(self):
        data=example()
        data["cuts"]=[dict(start=2.46,end=2.96)]
        plan=build_timeline(data)
        for anchor in ("w6","w999","",None):
            with self.assertRaises(ValueError):
                around(plan,anchor)
        for n in (-1,31,False,float("nan"),float("inf")):
            with self.assertRaises(ValueError):
                around(plan,"w1",n)
        self.assertEqual(around(plan,"w1")["excerpt"]["first_frame"],0)
        self.assertEqual(around(plan,"w12",0,30)["excerpt"]["stop_frame"],plan["frames"])

    def test_slice_across_cuts_tracking_and_sound(self):
        data=example()
        data.update(cuts=[dict(start=2.46,end=2.96)],
                    tracking=[dict(frame=0,focus_x=.1),dict(frame=180,focus_x=.9)])
        data["events"][0].update(sound="pop")
        plan=build_timeline(data)
        shot=slice_plan(plan,50,110)
        self.assertEqual(shot["frames"],60)
        self.assertEqual(shot["keeps"],[dict(first=50,stop=74,dest=0),dict(first=89,stop=125,dest=24)])
        self.assertEqual([w["group"] for w in shot["words"]],[0,0,1,1,1])
        self.assertEqual((shot["tracking"][0]["frame"],shot["tracking"][-1]["frame"]),(0,59))
        self.assertNotIn("sound",shot["events"][0])
        self.assertEqual(shot["panels"][0]["start_frame"],-20)
        self.assertTrue(all(0<=c["start"]<c["end"]<=2 for c in shot["captions"]))
        self.assertEqual(preview(plan,1)["frames"],30)

    def test_word_clip_keeps_the_complete_caption_without_extra_speech(self):
        plan=build_timeline(draft("آموزش AI tools برای امروز."))
        line=plan["captions"][0]
        self.assertGreater(len(line["words"]),1)
        part=around(plan,"w2",0,0)
        self.assertEqual([x["id"] for x in part["words"]],["w2"])
        self.assertEqual([x["text"] for x in part["captions"][0]["words"]],
                         [x["text"] for x in line["words"]])
        self.assertEqual(part["captions"][0]["words"][0]["end"],0)
        self.assertLess(part["captions"][0]["words"][0]["phase_start"],0)

    def test_media_offset_for_mid_cue(self):
        data=example()
        data["composition"]={}
        data["events"]=[dict(kind="inset",file="local.mp4",anchor="w2",offset=.2,duration=4,sound="tap")]
        shot=around(build_timeline(data),"w6",.1,.4)
        e,=shot["events"]
        self.assertEqual((e["skip_frames"],e["full_start"],e["full_end"]),(57,.5,4.5))
        self.assertNotIn("sound",e)
        self.assertEqual(e["start"],0)
