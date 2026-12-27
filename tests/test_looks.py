"""Portable style profiles and opt-in matching. Pure samples only."""
import copy
import unittest
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"skills/persian-video-editor/scripts"))
from looks import BOOK, checked_profile, choose_style, enrich, resolve
from timeline import compile_plan, transcript


def profile():
    raw=dict(accent="#89fafa",palette=["#89fafa"],cut_candidates=[1,2,3],brightness=.5,
             saturation=.52,contrast=.2,sample_count=12)
    return enrich(raw,4,b"".join(bytes([80+i%4])*(64*36) for i in range(20)),5)


class Looks(unittest.TestCase):
    def test_book_and_legacy(self):
        self.assertEqual(len(BOOK),7)
        data=dict(schema=1,source=dict(duration=7), cuts=[], events=[],
                  words=transcript([dict(w="درس",s=i,e=i+.8) for i in range(6)],7))
        for name,style in BOOK.items():
            plan=compile_plan(dict(data,style=name))
            self.assertEqual(plan["accent"],style["accent"])
            self.assertEqual(plan["motion"],style["motion"])
            self.assertLessEqual(len(plan["captions"][0]["words"]), style["words"])
        self.assertEqual([BOOK[k]["words"] for k in ("educational","minimal","energetic")], [5,5,3])

    def test_appearance_signals(self):
        self.assertEqual(choose_style(1,.02,.5,.5,.3)[0],"spotlight")
        self.assertEqual(choose_style(1,.02,.5,.15,.3)[0],"energetic")
        self.assertEqual(choose_style(6,.3,.5,.15,.3)[0],"workshop")
        self.assertEqual(choose_style(9,.02,.2,.4,.32)[0],"documentary")
        self.assertEqual(choose_style(10,.02,.5,.02,.1)[0],"minimal")
        self.assertEqual(choose_style(12,.02,.6,.35,.3)[0],"lecture")

    def test_flash_filter(self):
        raw=profile()
        raw["cut_candidates"]=[.4,1.2]
        frames=b"".join(bytes([c])*(64*36) for c in [20,20,245,21,21,20,145,145,145,145])
        out=enrich(raw,2,frames,5)
        self.assertEqual(out["cut_candidates"],[1.2])
        self.assertEqual(out["flash_candidates"],[.5])
        self.assertAlmostEqual(out["median_shot"],1.)
        with self.assertRaises(ValueError):
            enrich(raw,2,frames[:-1],5)

    def test_profile_precedence(self):
        ref=checked_profile(profile())
        self.assertEqual(resolve("match",ref)["style"],"spotlight")
        self.assertEqual(resolve("workshop",ref,"color","#ffaacc"),
                         dict(style="workshop",motion="color",accent="#ffaacc"))
        self.assertEqual(resolve("lecture",{})["motion"],"underline")
        self.assertEqual(resolve(None,ref)["style"],"educational")
        with self.assertRaises(ValueError):
            resolve("match",{})

    def test_unknown_profile_data(self):
        for key,value in (("path","local.mov"),("schema","x"),("motion","bad"),("brightness",True),
                          ("cut_candidates",[2,1]),("sample_count",0),("sample_hz",float("inf")),
                          ("cue_spacing",.0001),("palette",["url(file)"]),("accent","#ff69"),
                          ("recommended_style","unknown")):
            ref=copy.deepcopy(profile())
            ref[key]=value
            with self.assertRaises(ValueError):
                checked_profile(ref)


if __name__=="__main__":
    unittest.main()
