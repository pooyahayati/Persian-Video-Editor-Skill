"""Isolation, overlap and mask safety tests. No media or external services."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"skills/persian-video-editor/scripts"))
from direction import direct_project
from timeline import compile_plan, transcript
from vision import spans, window, effect_mask, refine_mask, MASK_WIDTH, MASK_HEIGHT, matte_frames


def base(**options):
    words=transcript([dict(w=t,s=i*.4,e=i*.4+.3)
                      for i,t in enumerate("گام اول وارد شو.".split())],3)
    cue=dict(kind="subject",effect="blur",duration=1.,anchor="w1")
    return dict(schema=1,source=dict(duration=3),words=words,style="lecture",
                events=[dict(cue,**options)],cuts=[],transcript_source="supplied")


class Subject(unittest.TestCase):
    def test_graphic_and_background_share_one_inference(self):
        data=base()
        data["events"].append(dict(kind="backdrop",title="نمونه",anchor="w2",duration=1.))
        plan=compile_plan(data)
        self.assertEqual(spans(plan),[(0,42)])
        self.assertEqual(spans(dict(plan,cutout=True)),[(0,90)])
        data["events"].append(dict(kind="subject",effect="mono",anchor="w2"))
        with self.assertRaisesRegex(ValueError,"Overlapping"):
            compile_plan(data)

    def test_invalid_effects(self):
        for config in (dict(effect="other"),dict(strength=True),dict(strength=-1),dict(fade=2.1),
                       dict(color="#000000"),dict(effect="solid",color="red:filter")):
            with self.assertRaises(ValueError):
                compile_plan(base(**config))
        with self.assertRaisesRegex(ValueError,"crop"):
            compile_plan(dict(base(),fit="contain"))
        with self.assertRaisesRegex(ValueError,"portrait-model"):
            matte_frames(None,compile_plan(base()),None,None,"")

    def test_fractional_grid(self):
        self.assertEqual(window(dict(start=.1+.2,end=.3+.3)),(9,18))
        self.assertEqual(spans({"events":[dict(start=.07,end=.23,kind="subject"),
                                           dict(start=.5,end=.65,kind="subject")]}),[(3,7),(15,20)])

    def test_director_keeps_subject_lane(self):
        result=direct_project(base(),"auto")
        self.assertEqual([x["kind"] for x in result["events"]],["subject","step"])


try:
    import numpy as np
except ImportError:
    np=None


@unittest.skipIf(np is None,"Optional vision runtime")
class MaskMath(unittest.TestCase):
    def setUp(self):
        self.raw=np.zeros((MASK_HEIGHT,MASK_WIDTH),np.float32)
        self.raw[:,90:190]=1

    def test_soft_edges_and_fade(self):
        for kind in ("mono","dim","blur","solid","outline","glow"):
            event=dict(start=0,end=1,effect=kind,fade=.2,strength=.8)
            full=effect_mask(np,self.raw,event,14)
            start=effect_mask(np,self.raw,event,0)
            end=effect_mask(np,self.raw,event,29)
            self.assertEqual(full.shape,self.raw.shape)
            self.assertLess(start.max(),full.max())
            self.assertTrue(np.array_equal(start,end))
            self.assertEqual(full[200,140],0)
            self.assertGreater(full[200,89],100)
            if kind in ("outline","glow"):
                self.assertEqual(full[200,10],0)

    def test_invalid_masks_and_motion(self):
        for raw in (np.zeros((2,2)),np.full(self.raw.shape,float("nan"))):
            with self.assertRaisesRegex(ValueError,"Invalid subject"):
                refine_mask(np,raw)
        adjusted=refine_mask(np,self.raw,np.full_like(self.raw,.1))
        self.assertEqual(adjusted[100,100],1.)
        self.assertTrue(0 < adjusted[100,5] < .05)


if __name__=="__main__":
    unittest.main()
