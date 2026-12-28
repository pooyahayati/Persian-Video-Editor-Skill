"""Decode real output to check the moving bounds, overlap, preserved source and late excerpts."""
from array import array
import json
from pathlib import Path
import tempfile

from release_110 import read
from smoke import call,cli,frame


def write(file,data):
    file.write_text(json.dumps(data,ensure_ascii=False),encoding="utf8")


def pictures(movie,indices):
    indices=sorted(set(indices))
    select="+".join(f"eq(n,{n})" for n in indices)
    raw=call("ffmpeg","-v","error","-nostdin","-i",movie,"-an","-vf","select='"+select+"'",
             "-fps_mode","passthrough","-f","rawvideo","-pix_fmt","rgb24","-")
    size=640*360*3
    assert len(raw)==len(indices)*size
    return {n:memoryview(raw)[i*size:(i+1)*size] for i,n in enumerate(indices)}


def verify_motion(out,wide):
    plan=read(out/"timeline.json")
    report=read(out/"checks.json")
    width=640 if wide else 360
    assert len(plan["panels"])==2 and report["panels"]==plan["panels"]
    assert report["phone"]["ltr_runs"]>=1
    assert not [r for r in report["phone"]["flags"] if r["reason"] in
                ("graphic overlap","technical token order","edge clearance","caption content")],report["phone"]
    for i,scene in enumerate(plan["panels"]):
        lateral=scene["speaker_position"] in ("left","right")
        wide_axis=width if lateral else (360 if wide else 640)
        a,b=scene["start_frame"],scene["stop_frame"]
        mid=(a+b)//2
        k=scene["transition_frames"]
        shots=pictures(out/"video.mp4",[*range(a-1,a+k+1),mid,*range(b-k-1,b+1)])
        def rgb(n,x,y):
            j=3*(y*width+x)
            return tuple(shots[n][j:j+3])
        def exposed(n):
            line=[rgb(n,j,5) if lateral else rgb(n,5,j) for j in range(wide_axis)]
            return sum(r<33 and b>r+15 and g<70 for r,g,b in line)
        intro=[exposed(n) for n in range(a-1,a+k+1)]
        outro=[exposed(n) for n in range(b-k-1,b+1)]
        expected=wide_axis*(100-scene["speaker_percent"])/100
        assert intro[0]==outro[-1]==0 and abs(exposed(mid)-expected)<=5,(i,intro,outro,exposed(mid))
        for values in (intro,outro[::-1]):
            assert len(set(values))>=k-1 and all(v>=u-2 for u,v in zip(values,values[1:])),values
        assert abs(intro[-1]-expected)<=5 and abs(outro[0]-expected)<=5,(intro,outro)
        box=scene["speaker_box"]
        x=round((box["x"]+box["w"]/2)/3)
        y1=round(box["y"]/3)
        y2=round((box["y"]+box["h"])/3)
        # Both safety bands at opposite source edges must survive a contained resize.
        stripe=[rgb(mid,x,y) for y in range(y1,y2)]
        assert any(r>185 and g>185 and b<55 for r,g,b in stripe)
        assert any(r<60 and g>185 and b<55 for r,g,b in stripe)
        if i==0:
            current=[e for e in plan["events"] if e["start"]<=mid/30<e["end"]]
            assert len(current)==2
            for event in current:
                cell=event["content_box"]
                points=(rgb(mid,x,y) for x in range(cell["x"]//3,(cell["x"]+cell["w"])//3)
                        for y in range(cell["y"]//3,(cell["y"]+cell["h"])//3))
                assert sum(g>175 and b>140 for _,g,b in points)>30,event["anchor"]
    print("PASS: transitions, preserved source edges, simultaneous graphics, RTL/LTR",
          plan["orientation"],[p["speaker_position"] for p in plan["panels"]],flush=True)


def exercise(root,wide,stacked=False):
    root.mkdir()
    width,height=(640,360) if wide else (360,640)
    src=root/"recording.mp4"
    source=(f"color=c=0xd33828:s={width}x{height}:r=30,"
            f"drawbox=x=10:y=10:w={width-20}:h=24:t=fill:c=yellow,"
            f"drawbox=x=10:y={height-34}:w={width-20}:h=24:t=fill:c=lime")
    tone="aevalsrc='0.1*sin(2*PI*if(lt(t,4.5),330,880)*t)':s=48000"
    call("ffmpeg","-v","error","-nostdin","-f","lavfi","-i",source,"-f","lavfi","-i",tone,
         "-t","8.6","-c:v","libx264","-c:a","aac",src)
    words=root/"words.json"
    tokens="حالا این تصویر را با AI tools روی صفحه برای شما به آرامی نمایش می‌دهیم.".split()
    write(words,[dict(w=w,s=.5+i*.5,e=.87+i*.5) for i,w in enumerate(tokens)])
    pr=root/"edit"
    cli("plan",src,pr,"--words",words,"--reviewed","--orientation","landscape" if wide else "portrait")
    data=read(pr/"edit.json")
    data["cuts"]=[dict(start=0,end=.4)]
    data["events"]=[dict(kind="illustration",title="تصویر",icon="bolt",anchor="w3",duration=2.3),
                    dict(kind="keyword",title="ابزار AI",anchor="w5",duration=1.6),
                    dict(kind="board",label="بخش دوم",region=[.22,.21,.55,.44],anchor="w11",duration=1.75)]
    write(pr/"edit.json",data)
    ranges=root/"panels.json"
    write(ranges,[
        dict(first="w3",last="w8",speaker_percent=40,speaker_position="right" if wide and not stacked else "bottom",
             transition_frames=6,anchors=["w3","w5"]),
        dict(first="w10",last="w15",speaker_percent=60,speaker_position="left" if wide and not stacked else "top",
             transition_frames=10,caption_position="top")])
    before=(pr/"edit.json").read_bytes()
    options=["--panels",ranges,"--width",360,"--phone"]
    out=Path(cli("render",pr,*options).splitlines()[-1])
    verify_motion(out,wide)
    assert (pr/"edit.json").read_bytes()==before
    if wide:
        return
    late=Path(cli("render",pr,*options,"--preview-word","w12","--before",.4,"--after",.35).splitlines()[-1])
    plan=read(late/"timeline.json")
    assert len(plan["panels"])==1 and plan["panels"][0]["start_frame"]==12
    assert not [r for r in read(late/"checks.json")["phone"]["flags"]
                if r["reason"] in ("graphic overlap","technical token order","edge clearance","caption content")]
    assert plan["keeps"][0]["first"]==138 and plan["excerpt"]["first_frame"]==126
    assert plan["tracking"]==[] and not (late/"approval.json").exists()
    assert read(late/"checks.json")["excerpt"]==plan["excerpt"]
    assert abs(plan["events"][0]["start"]-.9)<1e-6 and plan["events"][0]["kind"]=="board"
    assert 0<=plan["captions"][0]["start"]<.5 and plan["captions"][-1]["end"]<=plan["frames"]/30
    pcm=array("h",call("ffmpeg","-v","error","-i",late/"video.mp4","-t","0.3","-ar","16000",
                       "-ac","1","-f","s16le","-"))
    hz=sum(a<0<=b for a,b in zip(pcm,pcm[1:]))/.3
    assert 855<hz<905,hz
    print("PASS: late excerpt, panel context, board and audio after a cut",flush=True)
    cli("render",pr,*options,"--preview-word","w999",fail=True)
    cli("render",pr,*options,"--before",1,fail=True)
    assert len(list((pr/"preview").iterdir()))==1
    # The excerpt begins midway through a registered clip. Its first part is blue.
    clip=pr/"detail.mp4"
    call("ffmpeg","-v","error","-nostdin","-f","lavfi","-i",
         "color=blue:s=320x200:r=30,drawbox=c=lime:t=fill:enable='gte(t,1.4)'",
         "-t","4","-c:v","libx264",clip)
    cli("assets",pr,clip.name,"--license","Generated for this test")
    data["events"]=[dict(kind="inset",file=clip.name,offset=.1,anchor="w3",duration=3.5,sound="tap")]
    write(pr/"edit.json",data)
    sub=Path(cli("render",pr,"--width",360,"--preview-word","w7","--before",.25,"--after",.6).splitlines()[-1])
    e,=read(sub/"timeline.json")["events"]
    assert e["skip_frames"]==52 and "sound" not in e
    pic=frame(sub/"video.mp4",.2)
    where=3*(round((e["box"]["y"]+e["box"]["h"]/2)/3)*360+180)
    assert pic[where+1]>200 and pic[where+2]<60
    print("PASS: insert starts at its retained offset, no repeated effect",flush=True)


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as work:
        for name in ("portrait","landscape","stacked"):
            exercise(Path(work)/name,name!="portrait",name=="stacked")
