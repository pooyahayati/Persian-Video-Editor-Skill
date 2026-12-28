"""Synthetic speaker and reference colors. No user media, network or optional models."""
import json
from pathlib import Path
import tempfile

from smoke import call, cli, frame


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def check_pixels(movie,w,h,share,side):
    def red(pixels,x,y):
        offset = (y*w+x)*3
        r,g,b = pixels[offset:offset+3]
        return r > b+60 and r > g+60

    for t in (.15,3.05):
        picture = frame(movie,t)
        assert len(picture)==w*h*3
        assert all(red(picture,x,y) for x in (10,w-11) for y in (10,h-11)), (t,side)
    picture = frame(movie,1.3)
    horizontal = side in ("left","right")
    total = w if horizontal else h
    marks = [red(picture,n,12) if horizontal else red(picture,12,n) for n in range(total)]
    if side in ("right","bottom"):
        marks.reverse()
    boundary = total*share/100
    assert all(marks[:int(boundary)-5]) and not any(marks[int(boundary)+5:]), (side,share,sum(marks),total)


def exercise(root,orientation,side,share):
    w,h = (640,360) if orientation=="landscape" else (360,640)
    path=root/side
    src=root/(side+".mp4")
    call("ffmpeg","-v","error","-nostdin","-f","lavfi","-i",
         f"color=c=0xd33828:s={w}x{h}:r=30","-f","lavfi","-i","sine=frequency=550:sample_rate=48000",
         "-t","3.3","-c:v","libx264","-c:a","aac",src)
    words = root/"words.json"
    tokens = "مرحلهٔ اول فایل را باز کن.".split()
    words.write_text(json.dumps([dict(w=t,s=.6+i*.35,e=.9+i*.35) for i,t in enumerate(tokens)]),encoding="utf8")
    options = ["--orientation",orientation,"--split","--speaker-position",side,"--speaker-percent",share]
    cli("plan",src,path,"--words",words,"--director","auto",*options)
    raw = read(path/"edit.json")
    assert not raw["events"] and raw["transcript_reviewed"] is False
    assert any("verify transcript" in x["reason"] for x in raw["review_queue"])
    if side=="top":
        cli("render",path,"--width",w,fail=True)
        assert not (path/"renders").exists()
        checked = root/"rechecked.json"
        cli("direct",words,"--duration","3.3","--mode","auto","--output",checked)
        assert read(checked)["events"]==raw["events"]
    before=(path/"edit.json").read_bytes()
    out = Path(cli("render",path,"--reviewed-auto","--width",w,"--phone").splitlines()[-1])
    plan = read(out/"timeline.json")
    report = read(out/"checks.json")
    assert (path/"edit.json").read_bytes()==before
    assert (report["media"]["width"],report["media"]["height"])==(w,h)
    assert (report["phone"]["width"],report["phone"]["height"])==(w,h)
    assert not [r for r in report["phone"]["flags"] if r["reason"] in ("graphic overlap","edge clearance")]
    assert report["coverage"][0]["decision"]=="visual" and plan["events"][0]["panel"]
    assert plan["events"][0]["title"]=="فایل را باز کن"
    check_pixels(out/"video.mp4",w,h,share,side)
    if side=="bottom" and orientation=="portrait":
        # Reuse a portrait project for a landscape export and inspect a real board label.
        raw["events"]=[dict(kind="board",anchor="w1",label="درس",region=[.2,.2,.6,.6],duration=1.6)]
        (path/"edit.json").write_text(json.dumps(raw),encoding="utf-8")
        check=Path(cli("render",path,"--orientation","landscape","--speaker-position","right",
                       "--width",360,"--phone").splitlines()[-1])
        extra=read(check/"checks.json")
        assert extra["media"]["width"]==640 and extra["media"]["height"]==360
        assert not [r for r in extra["phone"]["flags"] if r["reason"]=="graphic overlap"]
        assert read(check/"timeline.json")["events"][0]["box"]["x"]<640
        assert read(path/"edit.json")["orientation"]=="portrait"
    print("PASS",orientation,side,share,flush=True)


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp:
        for i,(orientation,side,share) in enumerate((
                ("portrait","top",40),("portrait","bottom",60),
                ("landscape","top",60),("landscape","bottom",43),
                ("landscape","right",57),("landscape","left",40))):
            folder=Path(tmp)/str(i)
            folder.mkdir()
            exercise(folder,orientation,side,share)
