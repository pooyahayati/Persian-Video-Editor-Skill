"""End-to-end field path on an isolated signal. No human, camera or ASR quality claims."""
import argparse
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

from test_field import field, inputs, m
import pve


def main(root):
    forms=inputs(root)
    code="E01"
    tokens="گام اول پوشه را باز کن. زمان را مدیریت کنید.".split()
    forms["reference"]["گفتار"][0][3]=" ".join(tokens)
    raw=[]
    for i,word in enumerate(tokens):
        raw.append(dict(text=word,start=2*i+.05,end=2*i+1.05,probability=.97))
        for j in (0,1):
            forms["reference"]["مرزها"][2*i+j][2]=word
    raw[2]["text"]="خانه"
    source=root/"media/E01.mp4"
    subprocess.run(["ffmpeg","-v","error","-nostdin","-f","lavfi","-i","color=c=0x203446:s=360x640:r=30",
                    "-f","lavfi","-i","sine=frequency=440:sample_rate=48000","-t","31","-c:v","libx264",
                    "-c:a","aac",source],check=True,timeout=60)
    args=argparse.Namespace(clip=code,model=root,audio_track=0,follow=False,face_model=None,
                            width=360,reviewed_auto=True,portrait_model=None,subject_effect=None)

    def cli(*args):
        buf=io.StringIO()
        with patch.object(sys,"argv",["pve.py",*map(str,args)]), redirect_stdout(buf):
            pve.main()
        return buf.getvalue()

    with patch.object(field,"load_forms",return_value=forms):
        with patch.object(field,"model_info",return_value=dict(version=m.VERSION)), \
             patch.object(pve,"recognize",return_value=(raw,[],None)), patch.object(field,"call",side_effect=cli):
            field.plan(args,root)
        project=root/"projects"/code/"edit.json"
        edit=field.read(project)
        assert edit["transcript_source"]=="model" and not edit["events"]
        edit["corrections"]=[dict(ids=["w3"],text=tokens[2])]
        project.write_text(json.dumps(edit),encoding="utf8")
        saved=project.read_bytes()
        field.render(args,root)
        assert project.read_bytes()==saved
        base,item,_=field.validate_record(root,forms,code)
        assert base["timing"]["word_edits"]==1 and base["timing"]["measured"]==18
        assert item["choices"] and {"asr","auto-cues"}<=set(item["experimental"]),item
        check=field.assess(root,forms)
        assert check["recordings"]==1 and check["p95_ms"]==50 and check["status"]=="pending"
        assert check["clips"][code]["missing"]==2
        try:
            field.render(args,root)
        except ValueError:
            pass
        else:
            raise AssertionError("Overwrote a registered result")
        print("PASS: synthetic field path, corrected cue, frozen raw timing and incomplete score",flush=True)


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as folder:
        main(Path(folder)/"trial")
