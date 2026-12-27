import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/persian-video-editor/scripts"))
from timeline import compile_plan, transcript, suggest, srt, norm, speech_review


def fixture():
    return dict(schema=1, style="educational", source={"duration": 6}, cuts=[],
                words=transcript([dict(w=t, s=a, e=b) for t, a, b in [
                    ("من،", .3, .46), ("من", .5, .61), ("می‌گم", .63, 1),
                    ("۲", 3.2, 3.35), ("ساعت", 3.36, 4), ("کافیه؟", 4.1, 4.8)]], 6),
                events=[dict(kind="stat", anchor="w4", value=2, sound="pop")])


class Timing(unittest.TestCase):
    def test_asr_review_even_for_confident_numbers(self):
        words = fixture()["words"]
        raw = [dict(probability=.99) for _ in words]
        raw[1]["probability"] = .34
        _, _, events = suggest(words, [], "educational")
        flags, active = speech_review(raw, words, events)
        self.assertEqual([x["anchor"] for x in flags], ["w2", "w4"])
        self.assertEqual(flags[1]["proposal"]["value"], 2)
        self.assertFalse(active)

    def test_unknown_mask_is_never_silently_rendered(self):
        p = fixture()
        p["events"] = [dict(kind="mask", anchor="w1")]
        with self.assertRaisesRegex(ValueError, "Unknown visual"):
            compile_plan(p)

    def test_require_real_word_timings(self):
        row = dict(text="دو ساعت", start=.2, end=.9)
        with self.assertRaisesRegex(ValueError, "Sentence timestamps"):
            transcript({"segments":[row]}, 1)
        row["words"] = [dict(word="دو", start=.2, end=.42), dict(word="ساعت", start=.42, end=.9)]
        self.assertEqual(len(transcript({"segments":[row]}, 1)), 2)

    def test_quiet_cut_cannot_stack_stat_cards(self):
        words = transcript([dict(text=t, start=a, end=b) for t, a, b in [
            ("۱۰", .1, .32), ("ساعت", .32, .62), ("۲", 3.1, 3.3), ("روز", 3.4, 3.9)]], 4)
        cuts, _, events = suggest(words, [(.7, 3.05)], "educational")
        self.assertEqual(len(cuts), 1)
        self.assertEqual([e["anchor"] for e in events], ["w1"])

    def test_persian_repeat_is_a_review_not_a_cut(self):
        p = fixture()
        cuts, flags, events = suggest(p["words"], [(1, 3.2)], "educational")
        self.assertEqual(norm("مي‌كنم!"), norm("می‌کنم"))
        self.assertEqual(flags[0]["first"], "w1")
        self.assertEqual(events[0]["anchor"], "w4")
        self.assertEqual(len(cuts), 1)
        self.assertGreater(cuts[0]["start"], 1)
        self.assertLess(cuts[0]["end"], 3.2)
        p["words"][2]["text"] = "جدی؟"
        self.assertFalse(suggest(p["words"], [(1, 3.2)], "minimal")[0])

    def test_retime_and_restore(self):
        p = fixture()
        p["events"][0].update(origin="manual", verified=True, title="ساعت")
        p["cuts"] = [dict(start=1.1, end=3.1)]
        plan = compile_plan(p)
        self.assertEqual(plan["events"][0]["start"], 1.2)
        word = next(w for row in plan["captions"] for w in row["words"] if w["ids"] == ["w4"])
        self.assertEqual((word["start"], word["end"]), (1.2, 1.35))
        self.assertIn("00:00:01,200", srt(plan["captions"]))
        p["cuts"][0]["enabled"] = False
        self.assertEqual(compile_plan(p)["events"][0]["start"], 3.2)

    def test_removed_anchor_no_retarget(self):
        p = fixture()
        p["cuts"] = [dict(start=1.1, end=6)]
        plan = compile_plan(p)
        self.assertEqual(plan["frames"], 33)
        self.assertFalse(plan["events"])
        self.assertIn("w4", plan["warnings"][0])

    def test_one_retained_range_and_display_alias(self):
        p = fixture()
        p["cuts"] = [dict(start=0, end=2), dict(start=5, end=6)]
        p["corrections"] = [dict(ids=["w4","w5"], text="GPT-4.1")]
        plan = compile_plan(p)
        self.assertEqual(plan["frames"], 90)
        label = plan["captions"][0]["words"][0]
        self.assertEqual((label["start"], label["end"]), (1.2, 2))
        self.assertIn("\u2066GPT-4.1\u2069", srt(plan["captions"]))

    def test_reject_broken_edits(self):
        for start, end in [(.4, 1.1), (0, 6), (-1, 2), (0, 8)]:
            p = fixture()
            p["cuts"] = [dict(start=start, end=end)]
            with self.assertRaises(ValueError):
                compile_plan(p)
        p = fixture()
        p["events"] = [dict(kind="chart", anchor="w1", unit="ساعت",
                            items=[dict(label="الف", value=2), dict(label="ب", value=1, unit="روز")])]
        with self.assertRaises(ValueError):
            compile_plan(p)


if __name__ == "__main__":
    unittest.main()
