"""Real loopback browser, renderer and replay. No user media or network services."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from smoke import call, cli, ENTRY, frame
from release_110 import read, check_pixels


def drive(mode,*args):
    rendering=[] if args[0]=="plan" else ["--width","360"]
    proc=subprocess.Popen([sys.executable,"-B","-X","utf8",ENTRY,*args,
                           "--interactive","--no-browser",*rendering],
                          stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    try:
        private=proc.stdout.readline()
        assert private.startswith(b"http://127.0.0.1:"),private[:12]
        result=subprocess.run(["node",Path(__file__).with_name("intake_browser.cjs"),mode],
                              input=private,capture_output=True,timeout=185)
        if result.returncode:
            raise AssertionError(result.stderr.decode("utf8","replace")[-1400:])
        _,errors=proc.communicate(timeout=10)
        assert not proc.returncode,errors
    except Exception:
        proc.kill()
        print(proc.communicate()[1].decode("utf8","replace")[-1500:],file=sys.stderr)
        raise


def browser(src,project,words):
    drive("proof","edit",src,project,"--words",words,"--reviewed")
    outputs=list((project/"renders").iterdir())
    proofs=list((project/"preview").iterdir())
    assert len(outputs)==1 and len(proofs)==2
    out=outputs[0]
    doc=read(project/"edit-brief.json")
    assert doc==read(out/"edit-brief.json")
    assert sorted(read(p/"edit-brief.json")["settings"]["speaker_percent"] for p in proofs)==[57,60]
    settings=doc["settings"]
    assert settings["notes"]=="این یک یادداشت است." and settings["speaker_percent"]==60
    assert settings["captions"]=="sidecar" and not settings["allow_zoom"] and not settings["sound_effects"]
    assert not settings["group_panels"] and len(settings["panel_ranges"])==1
    scene,=read(out/"timeline.json")["panels"]
    assert (scene["first"],scene["last"],scene["transition_frames"])==("w1","w6",10)
    assert any(read(p/"edit-brief.json")["settings"]["group_panels"] for p in proofs)
    check_pixels(out/"video.mp4",640,360,60,"bottom")
    report=read(out/"checks.json")
    actual=report["applied_settings"]
    assert report["approval"]=="approved" and actual["style"]=="workshop" and actual["panel_count"]==1,actual
    assert actual["sound_count"]==actual["zoom_count"]==0 and (out/"captions.srt").exists()
    assert "&lt;b&gt;" in (out/"lesson.html").read_text(encoding="utf8")
    print("PASS: browser, RTL layout, two real previews, revision and approved landscape output",flush=True)
    drive("resume","render",project,"--brief",project/"edit-brief.json")
    assert len(list((project/"preview").iterdir()))==2
    latest,=[p for p in (project/"renders").iterdir() if p!=out]
    assert read(latest/"checks.json")["approval"]=="auto"
    assert read(project/"edit-brief.json")["settings"]["orientation"]=="portrait"
    assert read(out/"edit-brief.json")==doc
    check_pixels(latest/"video.mp4",360,640,40,"top")
    print("PASS: saved briefing, impossible target recovery and automatic portrait render",flush=True)
    return doc


def replay(root,src,words,doc):
    opts=doc["settings"]
    opts.pop("panel_ranges")
    opts.update(orientation="portrait",speaker_position=None,speaker_percent=None,composition="single",group_panels=False,
                goal="talk",style="auto",destination="course",captions="none",requested_takeaway="",notes="")
    saved=root/"config.json"
    saved.write_text(json.dumps(doc),encoding="utf8")
    project=root/"تایید"
    cli("plan",src,project,"--words",words,"--reviewed","--brief",saved)
    def render(*args,fail=False):
        result=cli("render",project,"--width",360,*args,fail=fail)
        if not fail:
            return Path(result.splitlines()[-1])
    diagnostic=render("--preview-word","w4","--before",10,"--after",10)
    assert read(diagnostic/"checks.json")["excerpt"]["first_frame"]==0
    assert not (diagnostic/"approval.json").exists()
    render("--approve-preview",diagnostic.name,fail=True)
    partial=render("--preview","1")
    assert not (partial/"approval.json").exists()
    render("--approve-preview",partial.name,fail=True)
    full=render()
    assert (full/"approval.json").is_file() and not (project/"renders").exists()
    proof=full/"video.mp4"
    raw=proof.read_bytes()
    proof.write_bytes(raw+b"changed")
    render("--approve-preview",full.name,fail=True)
    proof.write_bytes(raw)
    plan=project/"edit.json"
    snapshot=plan.read_bytes()
    changed=read(plan)
    changed["words"][1]["text"]="واژه"
    plan.write_text(json.dumps(changed),encoding="utf8")
    render("--approve-preview",full.name,fail=True)
    plan.write_bytes(snapshot)
    assert not (project/"renders").exists()
    final=render("--approve-preview",full.name)
    assert read(final/"checks.json")["approval"]=="approved" and not (final/"captions.srt").exists()
    assert not (final/"lesson.html").exists()
    assert read(final/"timeline.json")["style"]=="minimal"
    def pixels(folder):
        return frame(folder/"video.mp4",1.3)
    reference=pixels(final)
    assert len(reference)==360*640*3
    opts.update(approval="auto",captions="sidecar")
    saved.write_text(json.dumps(doc),encoding="utf8")
    other=render("--brief",saved)
    assert read(other/"checks.json")["approval"]=="auto"
    assert (other/"captions.srt").is_file() and pixels(other)==reference
    opts.update(captions="simple")
    saved.write_text(json.dumps(doc),encoding="utf8")
    simple=pixels(render("--brief",saved))
    opts.update(captions="synced")
    saved.write_text(json.dumps(doc),encoding="utf8")
    synced=pixels(render("--brief",saved))
    assert reference!=simple and simple!=synced and reference!=synced
    assert (project/"edit.json").read_bytes()==snapshot and read(project/"edit-brief.json")==doc
    print("PASS: file replay, source edits, proof tampering, direct output and caption pixels",flush=True)


def main():
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp)
        src=root/"sample.mp4"
        call("ffmpeg","-v","error","-nostdin","-f","lavfi","-i",
             "color=c=0xd33828:s=640x360:r=30","-f","lavfi","-i","sine=frequency=550:sample_rate=48000",
             "-t","3.3","-c:v","libx264","-c:a","aac",src)
        words=root/"words.json"
        tokens="مرحلهٔ اول فایل را باز کن.".split()
        words.write_text(json.dumps([dict(w=t,s=.6+i*.35,e=.9+i*.35) for i,t in enumerate(tokens)]),encoding="utf8")
        template=root/"template.json"
        cli("brief",src,"--output",template)
        assert read(template)["settings"]["orientation"]=="landscape"
        cli("brief",src,"--output",template,fail=True)
        # A raw recording opens the form before any transcription or project writes.
        drive("bare","plan",src,root/"cancelled","--model",root/"unused-model")
        assert not (root/"cancelled").exists()
        # The agent overlays only supplied choices on a source-bound template.
        partial=read(template)
        known=dict(style="educational",orientation="portrait",speaker_position="top",sound_effects=False)
        partial["settings"].update(known)
        draft=root/"partial.json"
        draft.write_text(json.dumps(partial),encoding="utf8")
        planned=root/"planned"
        drive("partial","plan",src,planned,"--words",words,"--brief",draft)
        saved=read(planned/"edit-brief.json")["settings"]
        assert all(saved[k]==v for k,v in dict(known,destination="course",approval="preview").items())
        assert not list((planned/"renders").glob("*/video.mp4"))
        project=root/"lesson"
        doc=browser(src,project,words)
        replay(root,src,words,doc)


if __name__=="__main__":
    main()
