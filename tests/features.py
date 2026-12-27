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


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as d:
        probe(Path(d))
