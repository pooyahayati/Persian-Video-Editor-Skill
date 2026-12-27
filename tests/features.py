"""Isolated integration probes using only temporary, generated signals and JSON."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

SCRIPTS = Path(__file__).resolve().parents[1]/"skills/persian-video-editor/scripts"
sys.path.insert(0,str(SCRIPTS))
from looks import BOOK


def cli(*args):
    return subprocess.check_output([sys.executable,"-B",SCRIPTS/"pve.py",*map(str,args)],
                                   encoding="utf-8", timeout=120).strip()


def probe(root):
    # Three known changes in a silent fixture. No personal inputs or downloads.
    ref = root/"test-pattern.mp4"
    subprocess.run(["ffmpeg","-v","error","-nostdin","-f","lavfi","-i",
                    "color=c=0x962cf5:size=160x256:rate=30:duration=1",
                    "-f","lavfi","-i","color=c=0xf5f5f5:size=160x256:rate=30:duration=1",
                    "-filter_complex","[0][1][0][1]concat=n=4:v=1:a=0","-c:v","libx264",
                    "-pix_fmt","yuv420p",ref],check=True,timeout=45)
    saved=root/"style.json"
    cli("reference",ref,"--output",saved)
    raw=saved.read_text(encoding="utf8")
    measured=json.loads(raw)
    assert measured["cut_candidates"]==[1,2,3] and measured["motion_samples"]==20
    assert measured["median_shot"]==1 and measured["accent"].startswith("#")
    assert str(root) not in raw and ref.name not in raw and len(raw)<4096
    assert json.loads(cli("styles"))==BOOK
    words=root/"words.json"
    words.write_text(json.dumps([dict(w=t,s=i*.4,e=i*.4+.36) for i,t in
                     enumerate("گام اول پوشه را باز کن.".split())]),encoding="utf8")
    args=["direct",words,"--duration",4,"--reviewed","--mode","auto","--profile",saved]
    plan=json.loads(cli(*args,"--style","match"))
    assert plan["style"]==measured["recommended_style"] and plan["accent"]==measured["accent"]
    assert plan["events"][0]["kind"]=="step" and plan["direction"][0]["status"]=="selected"
    assert json.loads(cli(*args,"--style","lecture"))["style"]=="lecture"
    print("PASS: known cuts, silent reference, reusable profile, source-free direction and overrides")


def subject_probe(root):
    """Check actual encoded pixels and a clean alpha layer with a known geometric matte."""
    import numpy as np
    from unittest.mock import patch
    from timeline import compile_plan, transcript
    from media import render
    from vision import MASK_HEIGHT, MASK_WIDTH

    source = root/"pattern.mp4"
    subprocess.run(["ffmpeg","-v","error","-nostdin","-f","lavfi","-i",
                    "color=c=0xd15349:s=360x640:r=30:d=3,drawbox=x=36:y=0:w=14:h=640:c=white:t=fill",
                    "-f","lavfi","-i","sine=frequency=440:sample_rate=48000:duration=3",
                    "-map","0:v","-map","1:a","-c:v","libx264","-c:a","aac",source],
                   check=True,timeout=45)
    effects = ("blur","mono","dim","solid","outline","glow")
    words = [dict(w="درس",s=round(.3+i*.4,2),e=round(.51+i*.4,2)) for i in range(len(effects))]
    events = [dict(kind="subject",effect=kind,anchor=f"w{i+1}",duration=.32,fade=0)
              for i,kind in enumerate(effects)]
    for e in events[3:]:
        e["color"]="#17ef55"
    events += [dict(kind="backdrop",title="نمونه",anchor="w1",duration=.3),
               dict(kind="illustration",icon="bolt",title="مثال",anchor="w2",duration=.3)]
    data=dict(schema=1,style="workshop",layout="lower",source=dict(duration=3),events=events,
              cuts=[dict(start=0,end=.2)],words=transcript(words,3))
    saved=root/"style.json"
    transcript_file=root/"verified.json"
    transcript_file.write_text(json.dumps(words),encoding="utf8")
    project=root/"autoplan"
    cli("plan",source,project,"--words",transcript_file,"--profile",saved,"--style","match",
        "--director","auto","--accent","#ffbadd","--motion","underline")
    actual=json.loads((project/"edit.json").read_text(encoding="utf8"))
    assert actual["style"]==json.loads(saved.read_text())["recommended_style"]
    assert actual["accent"]=="#ffbadd" and actual["motion"]=="underline"
    assert actual["director"]=="auto" and "direction" in actual
    missing=subprocess.run([sys.executable,"-B",SCRIPTS/"pve.py","render",project,"--cutout"],
                           capture_output=True, timeout=30)
    assert missing.returncode!=0 and b"--portrait-model" in missing.stderr
    assert not list((project/"renders").glob("*/video.mp4"))
    plan=compile_plan(data)
    plan.update(cutout=True,phone_review=True)
    mask=np.zeros((1,1,MASK_HEIGHT,MASK_WIDTH),np.float32)
    mask[:,:,50:460,90:198]=1
    class Geometry:
        calls=0
        def run(self,outputs,tensors):
            self.calls+=1
            assert tensors["input"].shape==(1,3,MASK_HEIGHT,MASK_WIDTH)
            return [mask]

    fake=Geometry()
    work=root/"work"
    work.mkdir()
    with patch("vision.session",return_value=(np,fake)):
        info=render(source,root,plan,work,360,root/"result.mp4",root/"stub.onnx")
    assert fake.calls==plan["portrait"]["frames"]==84
    assert len(list(work.glob("mask-*.png")))==9
    assert abs(info["duration"]-2.8)<.034 and (root/"phone.png").is_file()
    assert plan["phone"]["captions"]>0
    def pixels(file,fmt,channels):
        data=subprocess.check_output(["ffmpeg","-v","error","-xerror","-nostdin","-i",root/file,
                                      "-an","-f","rawvideo","-pix_fmt",fmt,"-"],timeout=45)
        return np.frombuffer(data,dtype=np.uint8).reshape((84,640,360,channels))
    plate=pixels("subject.mov","rgba",4)
    assert plate[:,300,180,3].min()==255 and plate[:,300,24,3].max()==0
    assert plate[:,300,180,0].min()>175 and plate[:,300,180,1].max()<110
    assert plate[:,490,100:260,0].std()<5
    main=pixels("result.mp4","rgb24",3)
    # Inspect representative pixels at known edited times, including the gap after the last effect.
    assert main[:,300,180,0].min()>175 and main[:,300,180,1].max()<115
    samples=main[[7,19,31,43,55,67,81]].astype(int)
    blur,mono,dim,solid,outline,glow,base=samples
    assert blur[300,42,1]+25 < base[300,42,1], "blur"
    assert np.ptp(mono[300,78])<15, "mono"
    assert dim[300,78,0]<115 and base[300,78,0]>175, "dim"
    assert solid[300,78,1]>185 and solid[300,78,0]<75, "solid"
    assert outline[300,107:114,1].max()>160, "outline"
    assert glow[300,106,1]>base[300,106,1]+15 and glow[300,70,0]>175, "glow"
    print("PASS: cut-aligned masks, six effects, foreground colors, clean alpha, concurrent graphics")


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as d:
        probe(Path(d))
        subject_probe(Path(d))
