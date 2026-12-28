"""Approved question lesson, isolated two-file handoff, unchanged ordinary video."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from smoke import call, cli
from release_110 import read
from release_120 import drive


def decoded(path):
    def stream(which,fmt):
        return call("ffmpeg","-v","error","-nostdin","-i",path,"-map",which,"-f",fmt,"-")
    return stream("0:v:0","rawvideo"),stream("0:a:0","s16le")


def offline(folder,mode="full"):
    result=subprocess.run(["node",Path(__file__).with_name("intake_browser.cjs"),"offline",
                           folder/"lesson.html",mode],capture_output=True,timeout=80)
    assert not result.returncode,result.stderr.decode("utf8","replace")[-1400:]


def main():
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp)
        src=root/"synthetic.mp4"
        call("ffmpeg","-v","error","-nostdin","-f","lavfi","-i","testsrc2=s=640x360:r=30",
             "-f","lavfi","-i","sine=frequency=550:sample_rate=48000","-t","4",
             "-c:v","libx264","-c:a","aac",src)
        words=root/"words.json"
        tokens="برای سنجش دقت پاسخ مهم است.".split()
        times=[(.06,.4),(.54,.94),(1.33,1.6),(1.9,2.34),(2.75,3.1),(3.4,4)]
        words.write_text(json.dumps([dict(w=t,s=a,e=b) for t,(a,b) in zip(tokens,times)]),encoding="utf8")
        project=root/"lesson"
        drive("questions","edit",src,project,"--words",words,"--reviewed")
        out,=(project/"renders").iterdir()
        report=read(out/"checks.json")
        assert report["approval"]=="approved" and report["applied_settings"]["question_count"]==3
        assert report["lesson"]["stops"]==[dict(after="w2",at=.94),dict(after="w4",at=2.34),dict(after="w6",at=4.)]
        assert report["lesson"]["sha256"]==hashlib.sha256((out/"lesson.html").read_bytes()).hexdigest()
        assert "quizAnswers" not in (out/"review.html").read_text(encoding="utf8")
        doc=read(project/"edit-brief.json")
        assert read(out/"edit-brief.json")==doc and len(doc["settings"]["questions"])==3
        assert len(list((project/"preview").iterdir()))==2
        print("PASS: RTL authoring, draft guard, duplicate, delete, revision, full preview and approval",flush=True)

        handoff=root/"درس مستقل"
        handoff.mkdir()
        for filename in ("video.mp4","lesson.html"):
            shutil.copyfile(out/filename,handoff/filename)
        offline(handoff)
        print("PASS: offline two-file lesson, three stops, skip, retry, keyboard, seek, replay and end",flush=True)

        def render(*args,fail=False):
            result=cli("render",project,"--width",360,*args,fail=fail)
            if not fail:
                return Path(result.splitlines()[-1])
        part=render("--preview","1.5")
        assert [q["at"] for q in read(part/"timeline.json")["questions"]]==[.94]
        assert not (part/"approval.json").exists()
        full=render()
        assert (full/"lesson.html").read_bytes()==(out/"lesson.html").read_bytes()
        (full/"lesson.html").write_text("changed",encoding="utf8")
        render("--approve-preview",full.name,fail=True)
        assert list((project/"renders").iterdir())==[out]
        changed=root/"choices.json"
        settings=doc["settings"]
        settings["questions"][0]["answer"]=1
        changed.write_text(json.dumps(doc),encoding="utf8")
        shutil.copyfile(out/"lesson.html",full/"lesson.html")
        render("--brief",changed,"--approve-preview",full.name,fail=True)
        settings["questions"][0]["after"]="missing"
        changed.write_text(json.dumps(doc),encoding="utf8")
        render("--brief",changed,fail=True)
        assert read(project/"edit-brief.json")==read(out/"edit-brief.json")
        print("PASS: partial timing, altered page, changed correct answer and absent anchor",flush=True)

        portrait=read(project/"edit-brief.json")
        changes=portrait["settings"]
        attack='</script><script>window.marker=77</script><img src=x>'
        changes.update(approval="auto",orientation="portrait",requested_takeaway=attack,notes="private-draft-here")
        changes["questions"][0].update(prompt=attack,options=["C++","ب"*120,"AI","۳"],answer=3)
        changed.write_text(json.dumps(portrait),encoding="utf8")
        vertical=render("--brief",changed)
        assert "private-draft-here" not in (vertical/"lesson.html").read_text(encoding="utf8")
        offline(vertical,"portrait")
        missing=root/"missing"
        missing.mkdir()
        shutil.copyfile(vertical/"lesson.html",missing/"lesson.html")
        offline(missing,"missing")
        print("PASS: mixed Persian and Latin portrait layout, untrusted markup as text, missing media",flush=True)

        settings.pop("questions")
        settings.update(approval="auto")
        changed.write_text(json.dumps(doc),encoding="utf8")
        linear=render("--brief",changed)
        assert "questions" not in read(linear/"timeline.json")
        assert "quizAnswers" not in (linear/"lesson.html").read_text(encoding="utf8")
        assert decoded(linear/"video.mp4")==decoded(out/"video.mp4")
        assert list((project/"renders").iterdir()) and (out/"lesson.html").is_file()
        print("PASS: legacy clickable text, identical decoded video and audio with questions off",flush=True)


if __name__=="__main__":
    main()
