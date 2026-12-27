"""Synthetic inputs for inserts, executable probes and 360-pixel subtitle checks."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from release_061 import cli, ff, read, save, SCRIPTS
from test_quality import EXAMPLES


def browser_check(path):
    env = dict(os.environ, PVE_CHROME=str(path))
    return subprocess.run([sys.executable,"-B",SCRIPTS/"pve.py","doctor"],env=env,
                          capture_output=True,timeout=60)


def fixture(root,seconds=3):
    source = root/"test.mp4"
    ff("-f","lavfi","-i",f"color=c=0x203446:s=180x320:r=30:d={seconds}",
       "-f","lavfi","-i",f"sine=frequency=550:sample_rate=48000:duration={seconds}",
       "-c:v","libx264","-c:a","aac",source)
    return source


class Environment(unittest.TestCase):
    def test_invalid_browser(self):
        with tempfile.TemporaryDirectory() as d:
            fake = Path(d)/"فایل.txt"
            fake.write_text("not a browser",encoding="utf8")
            fake.with_suffix(".exe").write_bytes(fake.read_bytes())
            for path in (fake,fake.with_suffix(".missing"),fake.with_suffix(".exe")):
                p = browser_check(path)
                self.assertNotEqual(p.returncode,0)
                self.assertNotIn(b"Traceback",p.stderr)

    def test_real_doctor(self):
        output = cli("doctor")
        for token in ("Vazirmatn","libx264","aac","qtrle","filters"):
            self.assertIn(token,output)
        with tempfile.TemporaryDirectory() as d:
            for model in ("--model","--face-model","--portrait-model"):
                self.assertNotIn("Traceback",cli("doctor",model,Path(d)/"missing",fail=True))


class VisualAssets(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.p = root/"پروژه"
        save(root/"words.json",[dict(w="نما",s=.3,e=.7)])
        cli("plan",fixture(root),self.p,"--words",root/"words.json")
        self.edit = self.p/"edit.json"
        data = read(self.edit)
        self.clip = self.p/"نما.mp4"
        data["events"] = [dict(kind="inset",anchor="w1",file=self.clip.name,label="نمونه",duration=1.7)]
        save(self.edit,data)

    def clip_file(self,seconds):
        # A long audio stream must not inflate the actual visual duration.
        ff("-y","-f","lavfi","-i",f"color=c=red:s=180x136:r=25:d={seconds}",
           "-f","lavfi","-i","sine=frequency=400:duration=4","-c:v","libx264","-c:a","aac",self.clip)

    def register(self):
        cli("assets",self.p,self.clip.name,"--license","Generated for this test")

    def test_short_or_unregistered(self):
        self.clip_file(.4)
        self.assertIn("assets",cli("render",self.p,"--width",360,fail=True))
        self.register()
        self.assertAlmostEqual(read(self.p/"assets.json")["files"][self.clip.name]["duration"],.4)
        self.assertIn("کوتاه",cli("render",self.p,"--width",360,fail=True))
        self.assertIn("کوتاه",cli("render",self.p,"--preview",1,"--width",360,fail=True))
        self.assertFalse(list(self.p.glob("*/*/video.mp4")))

    def test_changed_after_registration(self):
        self.clip_file(2)
        original = self.edit.read_bytes()
        self.register()
        manifest = self.p/"assets.json"
        prior = manifest.read_bytes()
        out = Path(cli("render",self.p,"--width",360))
        asset = read(out/"checks.json")["assets"][0]
        self.assertEqual(asset["sha256"],read(manifest)["files"][self.clip.name]["sha256"])
        self.assertEqual([asset["start"],asset["end"]],[.3,2.0])
        self.assertEqual(asset["license"],"Generated for this test")
        rgb = ff("-i",out/"video.mp4","-vf","select='eq(n,8)+eq(n,9)+eq(n,59)+eq(n,60)'",
                 "-fps_mode","passthrough","-pix_fmt","rgb24","-f","rawvideo","-")
        size = 360*640*3
        self.assertEqual(len(rgb),4*size)
        self.assertEqual([sum(v>205 for v in rgb[i:i+size:3])>4000 for i in range(0,len(rgb),size)],
                         [False,True,True,False])
        self.clip_file(2.4)
        self.assertIn("تغییر",cli("render",self.p,"--width",360,fail=True))
        self.assertIn("تغییر",cli("assets",self.p,self.clip.name,"--license","second",fail=True))
        self.assertEqual(manifest.read_bytes(),prior)
        self.assertEqual(self.edit.read_bytes(),original)
        self.assertEqual(len(list(self.p.glob("renders/*/video.mp4"))),1)

    def test_registration_rejects_bad_inputs(self):
        self.clip_file(2)
        for name,note in (("../test.mp4","ok"),(self.clip,"ok"),(self.clip.name,"   ")):
            self.assertNotIn("Traceback",cli("assets",self.p,name,"--license",note,fail=True))
        self.assertFalse((self.p/"assets.json").exists())
        self.register()
        data = read(self.edit)
        data["events"][0]["offset"] = .5
        save(self.edit,data)
        self.assertIn("کوتاه",cli("render",self.p,"--width",360,fail=True))
        data["events"][0]["offset"] = -.1
        save(self.edit,data)
        self.assertIn("offset",cli("render",self.p,"--width",360,fail=True))
        data["events"][0]["offset"] = 0
        save(self.edit,data)
        manifest = self.p/"assets.json"
        prior = manifest.read_bytes()
        for field,value in (("license",""),("duration",4),("sha256","")):
            data = read(manifest)
            data["files"][self.clip.name][field] = value
            save(manifest,data)
            self.assertIn(field,cli("render",self.p,"--width",360,fail=True))
            manifest.write_bytes(prior)


class Compatibility(unittest.TestCase):
    def test_legacy_and_damaged_project(self):
        # Made by v0.1.0 plan --words. Only the local media path and digest vary.
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source = fixture(root)
            digest = hashlib.sha256(source.read_bytes()).hexdigest()
            projects = read(Path(__file__).with_name("legacy_010.json"))
            self.assertEqual(len(projects),2)
            for i,data in enumerate(projects):
                project = root/str(i)
                project.mkdir()
                data["source"].update(path=str(source),sha256=digest)
                self.assertEqual([e["value"] for e in data["events"]],[15] if i else [])
                edit = project/"edit.json"
                save(edit,data)
                before = edit.read_bytes()
                out = Path(cli("render",project,"--width",360))
                # The CLI resolves the project path, but Windows TEMP may use an 8.3 alias.
                renders = (project/"renders").resolve(strict=True)
                self.assertEqual(before,edit.read_bytes())
                plan = read(out/"timeline.json")
                self.assertEqual(plan["events"],[])
                self.assertEqual(plan["frames"],90)
                self.assertEqual([w["text"] for w in plan["words"]],[w["text"] for w in data["words"]])
                if i:
                    self.assertTrue(any(f.get("proposal")==data["events"][0] for f in plan["review"]))
                for bad in (b"{", json.dumps(dict(data,schema=99)).encode(),
                            json.dumps(dict(data,words=[])).encode()):
                    edit.write_bytes(bad)
                    error = cli("render",project,"--width",360,fail=True)
                    self.assertNotIn("Traceback",error)
                    self.assertIn("Persian Video Editor",error)
                    self.assertEqual(edit.read_bytes(),bad)
                    self.assertEqual(list(renders.iterdir()),[out])
            self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(),digest)

    def test_all_presets(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            p = root/"matrix"
            save(root/"words.json",[dict(w="آزمون",s=.15,e=1.15)])
            cli("plan",fixture(root,1.4),p,"--words",root/"words.json")
            styles = json.loads(cli("styles"))
            self.assertGreaterEqual(len(styles),7)
            frames = set()
            for style in styles:
                with self.subTest(style=style):
                    out = Path(cli("render",p,"--style",style,"--width",360,"--phone"))
                    plan = read(out/"timeline.json")
                    checks = read(out/"checks.json")
                    self.assertEqual((plan["style"],plan["fps"]),(style,30))
                    self.assertEqual((checks["media"]["width"],checks["media"]["height"]),(360,640))
                    self.assertEqual(checks["phone"]["flags"],[])
                    frame = ff("-ss",.5,"-i",out/"video.mp4","-frames:v",1,
                               "-pix_fmt","rgb24","-f","rawvideo","-")
                    self.assertEqual(len(frame),360*640*3)
                    self.assertGreater(sum(x>160 for x in frame),100)
                    frames.add(hashlib.sha256(frame).digest())
            self.assertGreaterEqual(len(frames),5)


class PhoneCaptions(unittest.TestCase):
    def test_bilingual_phone_frames(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source = fixture(root,2*len(EXAMPLES))
            words, phrases = [], []
            for index, phrase in enumerate(EXAMPLES):
                ids = []
                terms = phrase.split()
                for j,term in enumerate(terms):
                    start = 2*index + j*1.9/len(terms)
                    words.append(dict(w=term,s=start,e=start+1.9/len(terms)))
                    ids.append("w"+str(len(words)))
                phrases.append(ids)
            save(root/"words.json",dict(words=words,phrases=phrases))
            p = root/"phone"
            out = Path(cli("edit",source,p,"--words",root/"words.json","--width",360,
                           "--phone","--motion","color").splitlines()[-1])
            report = read(out/"checks.json")["phone"]
            self.assertEqual(report["captions"],len(EXAMPLES))
            self.assertGreaterEqual(report["ltr_runs"],len(EXAMPLES))
            self.assertEqual(report["flags"],[])
            sub = (out/"captions.srt").read_text(encoding="utf-8-sig")
            plain = sub.translate({ord(c):None for c in "\u200e\u200f\u2066\u2069"})
            self.assertEqual(plain.splitlines()[2::4],EXAMPLES)
            # Sample every phrase from the encoded file, not just the contact sheet.
            frames = ff("-i",out/"video.mp4","-vf","select='eq(mod(n,60),30)',crop=360:140:0:390",
                        "-fps_mode","passthrough","-pix_fmt","gray","-f","rawvideo","-")
            size = 360*140
            self.assertEqual(len(frames),size*len(EXAMPLES))
            for i,phrase in enumerate(EXAMPLES):
                frame = frames[i*size:(i+1)*size]
                self.assertGreater(sum(x>145 for x in frame),100,phrase)
                self.assertLess(max(frame[x::360][j] for x in (0,359) for j in range(140)),120)
            if os.environ.get("PVE_TEST_SHEET"):
                ff("-i",out/"video.mp4","-vf","select='eq(mod(n,60),30)',crop=360:130:0:380,tile=4x9",
                   "-frames:v","1",os.environ["PVE_TEST_SHEET"])
            print("Bilingual:",report["captions"],"phone frames,",report["ltr_runs"],
                  "technical runs, min px",report["min_font_px"],"peak cps",report["peak_chars_per_sec"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
