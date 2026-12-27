"""0.2 regression tests. No browser, model, network, GPU or real media needed."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/persian-video-editor/scripts"))
from editorial import attach_text, direct
from media import effects, reference_profile
from pve import preview, review_page
from timeline import compile_plan, speech_review, srt, transcript
from vision import framing, matte_frames, session


def project(text="مثال ساده برای همه", **kwargs):
    rows = [dict(w=s, s=i, e=i+.6) for i, s in enumerate(text.split())]
    p = dict(schema=1, style="educational", words=transcript(rows, 30),
             cuts=[], source={"duration": 30}, events=[])
    return {**p, **kwargs}


class Editorial(unittest.TestCase):
    def ideas(self, text):
        return direct(project(text)["words"], [], 30, [])[1]

    def test_punctuation_and_split_alignment(self):
        parts = [dict(word=w, start=s, end=e) for w, s, e in
                 [(" می", .1, .2), ("‌شه", .2, .5), ("؟", .5, .5), (" API", .55, 1.)]]
        self.assertEqual(attach_text(["می‌شه؟", "API"], parts, 5, 6), [
            dict(text="می‌شه؟", start=5.1, end=5.5), dict(text="API", start=5.55, end=6.)])
        for bad in (parts[:2], parts+parts, [dict(word="الف", start=0, end=0)]):
            with self.assertRaises(ValueError):
                attach_text(["می‌شه؟ API"], bad, 5, 6)
        with self.assertRaisesRegex(ValueError, "No measured duration"):
            attach_text(["واژه"], [dict(word="واژه", start=0, end=0)], 5, 6)

    def test_preserve_claim_and_qualifier(self):
        for phrase in ("ابزار لازم نیست", "اگر ابزار داشتی", "ایمیل را فرستادی؟",
                       "نود درصد خطا", "مقایسه با ۳ نفر", "از این ابزار برای این کار به هیچ وجه استفاده نکن"):
            self.assertTrue(self.ideas(phrase)[0]["needs_review"], phrase)
        idea = self.ideas("برای مثال اینجا را ببین")[0]
        self.assertEqual(idea["proposal"]["anchor"], "w1")
        self.assertFalse(idea["needs_review"])
        self.assertEqual(self.ideas("ابزارسازی درست است"), [])
        self.assertFalse(self.ideas("این چیست؟ ابزار لازم است.")[0]["needs_review"])

    def test_edit_time_constraints(self):
        words = project("مثال این است سپس به برق نگاه کن")["words"]
        self.assertEqual(len(direct(words, [], 30, [], 4)[1]), 2)
        self.assertEqual(len(direct(words, [{"start":1,"end":4}], 30, [], 4)[1]), 1)
        self.assertEqual(len(direct(words, [], 30, [dict(anchor="w1",kind="keyword")])[1]), 1)
        self.assertEqual(len(direct(words, [], 30, [], 6)[1]), 1)
        words = project("برای همین مثال")["words"]
        beats, _, _ = direct(words, [dict(start=1,end=2)], 30, [])
        self.assertEqual([x["excerpt"] for x in beats], ["برای", "مثال"])

    def test_number_review(self):
        flags, active = speech_review([dict(probability=.98)]*2, project("نود درصد")["words"], [])
        self.assertEqual([f["anchor"] for f in flags], ["w1","w2"])
        self.assertFalse(active)

    def test_phrase_cut_and_mixed_text(self):
        data = project("AI is useful. خیلی خوب", cuts=[dict(start=3, end=4)],
                       phrases=[["w1","w2","w3","w4","w5"]], layout="lower", motion="underline")
        plan = compile_plan(data)
        self.assertEqual(len(plan["captions"]), 2)
        self.assertIn("\u200eAI is useful.", srt(plan["captions"]))
        self.assertEqual(plan["captions"][1]["start"], 3)
        self.assertEqual(plan["captions"][0]["end"], 2.6)
        self.assertEqual(preview(plan, 1.2)["captions"][0]["words"][-1]["end"], 1.2)
        self.assertNotIn("<img", review_page(compile_plan(project("تست <img>"))))
        data["phrases"] = [["w1"], ["w2","w3","w4","w5"]]
        data["corrections"] = [dict(ids=["w1","w2"], text="AB")]
        with self.assertRaisesRegex(ValueError, "break"):
            compile_plan(data)

    def test_invalid_layout_and_fields(self):
        for item in (dict(phrases=[["w1","w3"]]), dict(phrases=[]), dict(motion="scroll"),
                     dict(accent="url(http)"), dict(layout="lower", caption_position="top"),
                     dict(events=[dict(kind="illustration", anchor="w1", icon="x", title="مثال")])):
            with self.assertRaises(ValueError):
                compile_plan(project(**item))

    def test_sound_library(self):
        with tempfile.TemporaryDirectory() as d:
            output = Path(d)/"fx.wav"
            seen = set()
            for sound in ("pop", "tap", "paper", "tick", "click", "swish"):
                event = dict(kind="illustration", anchor="w2", title="نمونه", icon="note", sound=sound)
                plan = compile_plan(project(events=[event]))
                effects(plan, output)
                with wave.open(str(output), "rb") as wav:
                    self.assertFalse(any(wav.readframes(48000)))
                    fx = wav.readframes(12000)
                    self.assertTrue(any(fx))
                    seen.add(fx)
                    self.assertFalse(any(wav.readframes(500)))
            self.assertEqual(len(seen), 6)

    def test_measured_reference(self):
        from types import SimpleNamespace
        def result(log, rgb):
            return [SimpleNamespace(stderr=log), SimpleNamespace(stdout=bytes(rgb)*64*64*12)]
        with patch("media.run", side_effect=result(b"pts_time:1 pts_time:1.04 pts_time:2", [0,220,220])):
            fast = reference_profile("reference", 4)
        self.assertEqual(fast["cut_candidates"], [1.,2.])
        self.assertEqual(fast["motion"], "lift")
        self.assertEqual(fast["accent"], "#89fafa")
        with patch("media.run", side_effect=result(b"", [80]*3)):
            slow = reference_profile("reference", 10)
        self.assertIsNone(slow["accent"])
        self.assertGreater(slow["cue_spacing"], fast["cue_spacing"])


class Vision(unittest.TestCase):
    def test_crop_and_fallback(self):
        face, side = [.68,.1,.78,.32], [.1,.2,.2,.4]
        self.assertEqual(framing([[face],[],[],[]], 16/9)["fit"], "contain")
        single = framing([[face]]*6, 16/9)
        self.assertEqual(single["fit"], "crop")
        self.assertGreater(single["focus_x"], .74)
        for aspect in (9/16, 16/9):
            self.assertEqual(framing([[face,side]]*5, aspect)["fit"], "contain")
        transient = [[face]]*4 + [[face,side]]
        self.assertEqual(framing(transient, 16/9)["fit"], "contain")
        self.assertEqual(framing(transient, 9/16)["unconfirmed_secondary"], 1)
        self.assertEqual(framing(transient, 9/16)["fit"], "crop")

    def test_matte_guardrails(self):
        title = dict(kind="backdrop", title="درس", anchor="w1")
        zoom = dict(kind="zoom", anchor="w2")
        for p in (project(events=[title,zoom]), project(events=[title], fit="contain"),
                  project(events=[title], caption_position="top")):
            with self.assertRaisesRegex(ValueError, "Backdrop"):
                compile_plan(p)
        with self.assertRaisesRegex(ValueError, "--portrait-model"):
            matte_frames(None, compile_plan(project(events=[title])), None, None, "")
        with self.assertRaisesRegex(ValueError, "Unverified"):
            session(__file__, "face")
        self.assertIsNone(matte_frames(None, compile_plan(project()), None, None, ""))


if __name__ == "__main__":
    unittest.main()
