"""Temporary synthetic A/V and old-project regression tests, no model or user footage."""
from array import array
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1]/"skills/persian-video-editor/scripts"
sys.path.insert(0,str(SCRIPTS))
import media
import pve
from unittest.mock import patch
from timeline import FPS


def run(*cmd, fail=False):
    p=subprocess.run(list(map(str,cmd)), capture_output=True, timeout=100)
    if bool(p.returncode)!=fail:
        raise AssertionError((p.returncode,p.stdout[-200:],p.stderr.decode("utf8","replace")[-800:]))
    return p.stderr if fail else p.stdout


def ff(*args):
    return run("ffmpeg","-v","error","-nostdin",*args)


def cli(*args, fail=False):
    return run(sys.executable,"-B",SCRIPTS/"pve.py",*args,fail=fail).decode("utf8").strip()


def save(path,data):
    path.write_text(json.dumps(data,ensure_ascii=False),encoding="utf8")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def samples(path):
    values=array("h",ff("-i",path,"-map","0:a:0","-ar",16000,"-ac",1,"-f","s16le","-"))
    if sys.byteorder!="little":
        values.byteswap()
    return values


def onset(path):
    return next(i for i,v in enumerate(samples(path)) if abs(v)>500)/16000


def frequency(path):
    pcm=samples(path)[8000:16000]
    return 2*sum(a<=0<b for a,b in zip(pcm,pcm[1:]))


class ReleaseChecks(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.source=self.root/"ورودی.mp4"
        self.words=self.root/"words.json"
        save(self.words,[dict(w="آزمون",s=.3,e=.7)])

    def plan(self,tag,*opts):
        p=self.root/tag
        cli("plan",self.source,p,"--words",self.words,*opts)
        return p

    def export(self,folder,*opts):
        return Path(cli("render",folder,"--width",360,*opts).splitlines()[-1])

    def tracks(self,tones,default=None):
        args=["-f","lavfi","-i","color=c=0x203446:s=180x320:r=30:d=3"]
        for hz in tones:
            sound=f"sine=frequency={hz}:sample_rate=48000:duration=3" if hz else "anullsrc=r=48000:cl=mono:d=3"
            args.extend(["-f","lavfi","-i",sound])
        args.extend(["-map","0:v"])
        for i in range(len(tones)):
            args.extend(["-map",f"{i+1}:a","-disposition:a:"+str(i),"default" if i==default else "0"])
        ff(*args,"-c:v","libx264","-c:a","aac",self.source)

    def test_offsets_cuts_and_variable_frame_rate(self):
        # A black-to-white frame edge crosses at video time 1.0; a tone starts at audio time 1.0.
        for n,(audio,video,codec,vfr) in enumerate([(0,0,"aac",False),(.6,0,"pcm_s16le",False),
                                                    (.6,0,"aac",True),(0,.6,"aac",True)]):
            with self.subTest(audio=audio,video=video,codec=codec):
                self.source=self.root/f"delay{n}.mov"
                vf=f"drawbox=w=iw:h=ih:c=white:t=fill:enable='gte(t,{1+video})'"
                if vfr:
                    vf+=f",select='gte(t,{1+video})+not(mod(n,2))'"
                ff("-itsoffset",video,"-f","lavfi","-i",f"color=black:s=180x320:r=30:d={3-video}",
                   "-itsoffset",audio,"-f","lavfi","-i",f"sine=frequency=600:sample_rate=48000:duration={2-audio}",
                   "-af","adelay=1000:all=1","-vf",vf,"-fps_mode","vfr","-c:v","libx264","-c:a",codec,self.source)
                timing=media.probe(self.source)
                self.assertAlmostEqual(timing["audio_tracks"][0]["start"]-timing["video_start"],
                                       audio-video,delta=1/FPS)
                if vfr:
                    pts=json.loads(run("ffprobe","-v","error","-select_streams","v:0","-show_entries",
                                       "frame=pts_time","-of","json",self.source))["frames"]
                    times=[float(v["pts_time"]) for v in pts]
                    self.assertGreater(len({round((b-a)*FPS) for a,b in zip(times,times[1:])}),1)
                wav=self.root/f"raw{n}.wav"
                pauses=media.extract(self.source,wav)
                t=onset(wav)
                self.assertAlmostEqual(t,1+audio,delta=1/FPS)
                self.assertAlmostEqual(pauses[0][1],t,delta=1/FPS)
                save(self.words,[dict(w="زمان",s=t,e=t+.34)])
                folder=self.plan(f"plan{n}")
                data=read(folder/"edit.json")
                data["cuts"]=[dict(start=.2,end=.4)]
                save(folder/"edit.json",data)
                dest=self.export(folder)
                out=dest/"video.mp4"
                label=read(dest/"timeline.json")["captions"][0]["start"]
                sound=onset(out)
                pixels=ff("-i",out,"-vf","crop=32:32:0:0,scale=1:1,format=gray","-an","-f","rawvideo","-")
                edge=next(i for i,v in enumerate(pixels) if v>128)/FPS
                self.assertAlmostEqual(label,sound,delta=1/FPS)
                self.assertAlmostEqual(sound,1+audio-.2,delta=1/FPS)
                self.assertAlmostEqual(edge,1+video-.2,delta=1/FPS)
                print(f"offset {audio-video:+.1f}s {codec} VFR={vfr} | voice-caption {(sound-label)*1000:.2f} ms | video {(edge+.2-1-video)*1000:.2f} ms")

    def test_multi_stream_identity_and_override(self):
        self.tracks([0,630],1)
        p=self.plan("دو صدا")
        data=read(p/"edit.json")
        self.assertEqual(data["audio"]["track"],1)
        checks=self.export(p)
        self.assertEqual(read(checks/"checks.json")["audio"]["track"],1)
        self.assertAlmostEqual(frequency(checks/"video.mp4"),630,delta=8)
        bad=cli("plan",self.source,self.root/"bad","--words",self.words,"--audio-track",4,fail=True)
        self.assertIn("audio-track",bad)
        self.source=self.root/"reverse.mp4"
        self.tracks([520,0],0)
        self.assertAlmostEqual(frequency(self.export(self.plan("reverse"))/"video.mp4"),520,delta=8)
        self.source=self.root/"override.mp4"
        self.tracks([440,740],0)
        p=self.plan("selected","--audio-track",1)
        self.assertEqual(read(p/"edit.json")["audio"]["track"],1)
        self.assertAlmostEqual(frequency(self.export(p)/"video.mp4"),740,delta=8)

    def test_same_waveform_for_recognition_alignment_and_mix(self):
        # Only the speech decoder is stubbed. All file I/O, selection, PCM and FFmpeg are real.
        self.tracks([440,740],0)
        raw=[dict(w=w,s=i*.4,e=i*.4+.34,probability=.98) for i,w in enumerate("قیمت ۱۵ تومان نبود.".split())]
        heard=[]
        def recognizer(wav, path, dialogue):
            heard.append(frequency(wav))
            return raw, [], None
        for mode in ("model","aligned"):
            folder=self.root/mode
            argv=["pve.py","plan",str(self.source),str(folder),"--model","local","--audio-track","1"]
            if mode=="aligned":
                argv.extend(["--dialogue",str(self.words)])
            with patch.object(sys,"argv",argv), patch("pve.recognize",side_effect=recognizer):
                pve.main()
            data=read(folder/"edit.json")
            self.assertEqual(data["transcript_source"],mode)
            self.assertEqual(data["audio"]["track"],1)
            self.assertFalse(data["events"])
            self.assertTrue(any(r.get("proposal",{}).get("value")==15 for r in data["review"]))
            self.assertAlmostEqual(heard[-1],740,delta=8)
        self.assertAlmostEqual(frequency(self.export(folder)/"video.mp4"),740,delta=8)

    def test_cuts_cannot_hide_a_silent_voice_behind_effects(self):
        self.source=self.root/"tail.mov"
        ff("-f","lavfi","-i","color=black:s=180x320:r=30:d=3",
           "-f","lavfi","-i","sine=frequency=500:sample_rate=48000:duration=1",
           "-af","adelay=2000:all=1","-c:v","libx264","-c:a","pcm_s16le",self.source)
        folder=self.plan("tail")
        data=read(folder/"edit.json")
        self.assertGreater(data["audio"]["peak_db"],-40)
        data["cuts"]=[dict(start=1.6,end=3)]
        data["events"]=[dict(kind="keyword",anchor="w1",title="نمونه",sound="pop")]
        save(folder/"edit.json",data)
        self.assertIn("سکوت",cli("render",folder,"--width",360,fail=True))
        self.assertFalse(any((folder/"renders").glob("*")))

    def test_silence_block_even_with_sound_effects(self):
        self.tracks([0],0)
        p=self.plan("silent")
        data=read(p/"edit.json")
        data["events"]=[dict(kind="keyword",anchor="w1",title="نمونه",sound="pop")]
        save(p/"edit.json",data)
        self.assertIn("سکوت",cli("render",p,"--width",360,fail=True))
        self.assertFalse(any((p/"renders").glob("*")))
        dest=self.export(p,"--allow-silent")
        self.assertTrue(read(dest/"checks.json")["warnings"])

    def test_old_plan_safety_and_nonmutating_validation(self):
        self.tracks([440],0)
        for tag,text in [("neg","قیمت ۱۵ تومان نبود."),("change","هزینه ۱۰ تومان بود. ببخشید ۲۰ تومان بود."),
                         ("if","اگر ۱۵ تومان بود.")]:
            save(self.words,[dict(w=w,s=i*.33,e=i*.33+.28) for i,w in enumerate(text.split())])
            p=self.plan(tag)
            data=read(p/"edit.json")
            self.assertFalse(data["events"])
            self.assertTrue(any("proposal" in row for row in data["review"]))
        data.pop("audio",None)
        data["events"]=[dict(kind="stat",anchor="w2",value=15,title="تومان")]
        data["review"]=[]
        save(p/"edit.json",data)
        before=(p/"edit.json").read_bytes()
        dest=self.export(p)
        self.assertFalse(read(dest/"timeline.json")["events"])
        self.assertTrue(read(dest/"checks.json")["source_review"])
        self.assertEqual(before,(p/"edit.json").read_bytes())
        data["cuts"]=[dict(enabled="false",start=.3,end=.62)]
        save(p/"edit.json",data)
        before=(p/"edit.json").read_bytes()
        previous=set((p/"renders").iterdir())
        self.assertIn("cuts[0].enabled",cli("render",p,fail=True))
        self.assertEqual(previous,set((p/"renders").iterdir()))
        self.assertEqual(before,(p/"edit.json").read_bytes())

    def test_render_refreshes_decisions_without_changing_original(self):
        self.tracks([440],0)
        save(self.words,[dict(w=w,s=i*.4,e=i*.4+.34) for i,w in enumerate("گام اول ذخیره کن.".split())])
        p=self.plan("اصلاح","--director","auto","--reviewed")
        data=read(p/"edit.json")
        data["corrections"]=[dict(ids=["w3"],text="بارگذاری")]
        save(p/"edit.json",data)
        before=(p/"edit.json").read_bytes()
        dest=self.export(p)
        for name in ("edit.json","timeline.json"):
            self.assertEqual(read(dest/name)["events"][0]["title"],"بارگذاری کن")
        self.assertEqual((p/"edit.json").read_bytes(),before)


if __name__=="__main__":
    unittest.main(verbosity=2)
