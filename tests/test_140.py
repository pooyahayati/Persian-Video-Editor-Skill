"""Question contracts, timeline alignment and privacy of standalone lessons."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from unittest.mock import patch
from test_direction import draft
import pve
import brief
import lesson
from excerpt import around,preview
from timeline import build_timeline


def question(after="w3", **changes):
    return {**dict(after=after,prompt="مقدار کدام است؟",options=["دو","سه"],answer=2,
                   correct="سه درست است.",incorrect="یک بار دیگر بشمار."),**changes}


def settings(*rows):
    return brief.validate(dict(brief.DEFAULTS,destination="web",questions=list(rows)))


class Lesson(unittest.TestCase):
    def setUp(self):
        self.data=draft("مرحله اول کتاب را از قفسه بیرون بیاور")
        self.plan=build_timeline(self.data)

    def test_legacy_and_optional(self):
        for old in (None,brief.DEFAULTS,dict(brief.DEFAULTS,destination="web"),settings()):
            self.assertEqual(lesson.schedule(old,self.plan),[])
        self.assertNotIn("questions",brief.validate(brief.DEFAULTS))
        for dest in ("reel","course"):
            with self.assertRaises(ValueError):
                brief.validate(dict(brief.DEFAULTS,destination=dest,questions=[question()]))

    def test_strict_settings(self):
        for bad in (None,True,{},dict(question(),exec="command"),question(""),question(" w3"),
                    question(prompt=None),question(incorrect=" "),question(correct="\u202e"),
                    question(prompt="ب"*241),question(options="۱۲۳"),question(options=["یک"]),
                    question(options=list("12345")),question(options=["A"," a "]),
                    question(options=["کی","كي"]),question(options=["2","۲"]),
                    question(options=["خوب","\u200c"]),question(correct="\u200b"),question(options=["x",""]),
                    question(answer=0),question(answer=3),question(answer=1.0),question(answer=True)):
            with self.subTest(bad=str(bad)[:40]),self.assertRaises(ValueError):
                settings(bad)
        for rows in ([question(),question()], [question(str(i)) for i in range(21)]):
            with self.assertRaises(ValueError):
                settings(*rows)
        for obj in (None,True,"",{}):
            with self.assertRaises(ValueError):
                brief.validate(dict(brief.DEFAULTS,destination="web",questions=obj))

    def test_roundtrip_preserves_author_choices(self):
        row=question(options=["C","C++","C#","زبان دیگر"],answer=3)
        x=settings(row)
        self.assertEqual(x["questions"],[row])
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/"edit-brief.json"
            brief.atomic_save(path,brief.document(x,"1"*64))
            self.assertEqual(brief.unpack(brief.load(path),"1"*64),x)
            with self.assertRaises(ValueError):
                brief.unpack(brief.load(path),"2"*64)

    def test_persisted_size_bound(self):
        with self.assertRaisesRegex(ValueError,"حجم"):
            settings(*(question(str(i),prompt="م"*240,correct="م"*240,incorrect="م"*240,
                                options=["ژ"*120,"آ"*120]) for i in range(20)))

    def test_sort_and_shift_after_cut(self):
        rows=settings(question("w7"),question("w1"))
        old=deepcopy(rows)
        cut=build_timeline(dict(self.data,cuts=[dict(start=.5,end=1.)]))
        stops=lesson.schedule(rows,cut)
        self.assertEqual([(s["after"],s["at"]) for s in stops],[("w1",.42),("w7",2.92)])
        self.assertEqual(rows,old)
        self.assertEqual(lesson.schedule(rows,self.plan)[1]["at"],3.42)

    def test_word_file_cannot_change_after_authoring(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            source=root/"test.mp4"
            source.touch()
            word_file=root/"words.json"
            word_file.write_text(json.dumps([dict(w="تغییر",s=0,e=.42)]),encoding="utf-8")
            from argparse import Namespace
            args=Namespace(project=root/"new",video=source,style="minimal",words=word_file,
                           initial_words=self.data["words"],reviewed=True,dialogue=None,model=None,
                           auto_cues=False,director=None,follow=False,reference=None,profile=None,
                           motion=None,accent=None,audio_track=None)
            with patch.object(pve,"apply_framing",return_value=dict(orientation="portrait")), \
                 patch.object(pve,"probe",return_value=dict(duration=40)), \
                 patch.object(pve,"choose_audio",return_value=dict(duration=40,peak_db=-8,track=0)), \
                 patch.object(pve,"extract",return_value=[]),self.assertRaisesRegex(ValueError,"زمان واژه"):
                pve.prepare(args)
            self.assertFalse(args.project.exists())

    def test_removed_and_unknown_word_fail(self):
        cut=build_timeline(dict(self.data,cuts=[dict(start=.5,end=1.)]))
        for anchor in ("w2","not-retained"):
            with self.assertRaisesRegex(ValueError,"واژه"):
                lesson.schedule(settings(question(anchor)),cut)
        with self.assertRaisesRegex(ValueError,"فریم"):
            lesson.schedule(settings(question("a"),question("b")),
                            dict(words=[dict(id="a",end=.5),dict(id="b",end=.52)]))

    def test_partial_clip_excludes_incomplete_anchor(self):
        stops=lesson.schedule(settings(question("w1"),question("w3"),question("w4")),self.plan)
        self.assertEqual([q["after"] for q in lesson.in_window(stops,preview(self.plan,1.3))],["w1"])
        cut=around(self.plan,"w3",before=0,after=.25)
        row,=lesson.in_window(stops,cut)
        self.assertEqual((row["after"],row["at"]),("w3",.42))
        self.assertEqual(stops[1]["at"],1.42)

    def test_escaped_minimal_learner_payload(self):
        unsafe='</script><script>window.marker=77</script><img src=x>'
        self.plan["captions"][0]["words"][0]["text"]=unsafe
        x=dict(settings(question(prompt=unsafe)),notes="private-draft-here",requested_takeaway=unsafe)
        stops=lesson.schedule(x,self.plan)
        page=lesson.page(self.plan,x,stops)
        self.assertNotIn(unsafe,page)
        self.assertNotIn(x["notes"],page)
        self.assertIn('src="video.mp4"',page)
        self.assertIn("SIL OPEN FONT LICENSE",page)
        parsed=json.loads(page.split('id="lessonData">')[1].split('</script>')[0])
        self.assertEqual(parsed["questions"][0]["prompt"],unsafe)
        self.assertNotIn("after",parsed["questions"][0])
        self.assertIn(unsafe,parsed["captions"][0]["text"])
        self.assertEqual(page,lesson.page(self.plan,x,stops))
