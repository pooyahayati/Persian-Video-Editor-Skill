"""Camera motion, word-boundary comparisons and labeled teaching aids."""
from pathlib import Path
import sys
import tempfile
import unittest
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/persian-video-editor/scripts"))
from media import crop_focus
from pve import preview
from timeline import camera_path, compile_plan, insert_box, transcript
from timing import compare, quiet_intervals, refine
from vision import follow_faces


def row(x):
    return [[x-.05, .1, x+.05, .39]]


def base():
    words = transcript([dict(w="قدم",s=.18,e=.5),dict(w="دوم",s=3.1,e=4.)], 5)
    return dict(schema=1, style="educational", words=words, events=[], cuts=[],
                source=dict(duration=5), fit="crop", layout="lower")


class Motion(unittest.TestCase):
    def test_follow_and_interpolate_short_gap(self):
        path = [row(.21+i*.027) for i in range(20)]
        path[9] = []
        result = follow_faces(path, 16/9, 4)
        self.assertEqual(result["follow_status"], "active")
        self.assertEqual(len(result["tracking"]), 19)
        for key in result["tracking"]:
            left = key["focus_x"]*(1-81/256)
            box = path[key["frame"]//6][0]
            self.assertTrue(left <= box[0] and left+81/256 >= box[2])
        self.assertEqual(follow_faces(path, 9/16, 4)["tracking"], [])

    def test_do_not_follow_wrong_subject(self):
        for result in ([[]]*10, [row(.24)+row(.73)]*10, [row(.23)]*6+[row(.7)]*5,
                       [row(.31)]*8+[[]]*3+[row(.4)]*9, [[[.2,.1,.7,.5]]]*10):
            decision = follow_faces(result, 16/9, len(result)*.2)
            self.assertEqual((decision["fit"],decision["tracking"]), ("contain", []))
        steady = follow_faces([row(.52+i%2*.001) for i in range(12)],16/9,2.4)
        self.assertEqual((steady["fit"],steady["tracking"]),("crop",[]))

    def test_cut_boundaries_are_adjacent_and_preview_clamps(self):
        data = base()
        data["tracking"] = [dict(frame=0,focus_x=0.),dict(frame=120,focus_x=1.)]
        data["cuts"] = [dict(start=1,end=3)]
        plan = compile_plan(data)
        self.assertEqual([x["frame"] for x in plan["tracking"]],[0,29,30,60,89])
        self.assertAlmostEqual(plan["tracking"][1]["focus_x"],29/120,6)
        self.assertEqual(plan["tracking"][2]["focus_x"],.75)
        short = preview(plan,1.5)
        self.assertEqual(short["tracking"][-1],dict(frame=44,focus_x=.866667))
        self.assertIn("lt(n,30)",crop_focus(plan))
        self.assertEqual(crop_focus(dict(focus_x=.7)),"0.7")

    def test_reject_unsafe_crop_arguments(self):
        for frame,x in ((-1,.5),(60,.5),(True,0),(0,"1),other"),(0,float("nan")),(1,1.1)):
            with self.assertRaises(ValueError):
                camera_path([dict(frame=frame,focus_x=x)],[],2)
        with self.assertRaises(ValueError):
            camera_path([dict(frame=3,focus_x=.5)]*2,[],2)
        data = base()
        data.update(fit="contain",tracking=[dict(frame=5,focus_x=.5)])
        with self.assertRaisesRegex(ValueError,"tracking"):
            compile_plan(data)

    def test_board_keeps_face_clear(self):
        data = base()
        data["framing"] = {"face_bounds":[.2,.1,.6,.51]}
        cue = dict(kind="board", label="روی تخته", anchor="w1", region=[.6,.1,.4,.6])
        data["events"] = [cue]
        box = compile_plan(data)["events"][0]["box"]
        self.assertGreater(box["y"]/1920,.51)
        self.assertLessEqual(box["y"]+box["h"]+98,1330)
        data["framing"]["face_bounds"][3]=.71
        with self.assertRaisesRegex(ValueError,"space"):
            insert_box(data,True)

    def test_board_region(self):
        for region in ([-.1,.1,.3,.2],[0,0,.001,.1],[.8,0,.4,.2],[0,0,.2,"bad"],[1,2]):
            data = base()
            data["events"]=[dict(kind="board", anchor="w1",label="درس",region=region)]
            with self.assertRaises(ValueError):
                compile_plan(data)


class TimingAudit(unittest.TestCase):
    def test_compare_partial_checked_marks(self):
        result = compare(base()["words"],[dict(id="w1",text="قدم",start=.1),
                        dict(id="w2",text="دوم",end=4.12)],100)
        self.assertEqual([r["delta_ms"] for r in result["measurements"]], [80,-120])
        self.assertEqual(result["mean_abs_ms"],100)
        self.assertEqual(result["p95_abs_ms"],120)
        self.assertEqual(result["over_tolerance"],1)

    def test_bad_marks(self):
        mark=dict(id="w1",text="قدم",start=.2)
        for marks in ([], [mark,mark], [dict(mark,text="سوم")], [dict(mark,id="x")],
                      [dict(mark,end=.18)], [dict(mark,start=-1)], [dict(mark,start=float("nan"))]):
            with self.assertRaises(ValueError):
                compare(base()["words"],marks,100)

    def test_pcm_and_optional_refinement(self):
        with tempfile.TemporaryDirectory() as d:
            wav=Path(d)/"voice.wav"
            with wave.open(str(wav),"wb") as target:
                target.setparams((1,2,16000,0,"NONE","NONE"))
                target.writeframes(bytes(6400)+bytes([0,24])*11200+bytes(6400))
            pauses=list(quiet_intervals(wav))
        self.assertEqual(pauses, [(0.,.2),(.9,1.1)])
        words=[dict(id="w1",start=.01,end=1.)]
        self.assertEqual(refine(words,pauses), [dict(id="w1",start=.01,end=1.)])
        self.assertEqual(words[0],dict(id="w1",start=.185,end=.915))
        self.assertEqual(refine(words,pauses),[])
        for w in ([dict(id="a",start=0.,end=.22)], [dict(id="b",start=.1,end=.15)]):
            self.assertFalse(refine(w,pauses))


if __name__ == "__main__":
    unittest.main()
