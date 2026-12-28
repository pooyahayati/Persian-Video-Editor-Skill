"""Diagnostic excerpts. All clocks refer to the resolved edit, never the source duration."""
import math

from timeline import FPS,camera_path,number,require
from panels import frame


def boundaries(plan,word,before=1.,after=1.):
    """Include the whole teaching beat and both transitions for a word in a panel."""
    require(all(number(n) and 0<=n<=30 for n in (before,after)),"Context must be 0 to 30 seconds")
    a,b=word["start"],word["end"]
    intervals=plan.get("panels")
    if intervals is None:
        intervals=[e for e in plan["events"] if "panel" in e]
    for r in intervals:
        if frame(word["start"])<frame(r["end"]) and frame(word["end"])>frame(r["start"]):
            a,b=min(a,r["start"]),max(b,r["end"])
    first=max(0,math.floor((a-before)*FPS+1e-7))
    stop=min(plan["frames"],frame(b+after))
    return first,stop


def choices(plan):
    """Label original word IDs with the edited display text, including merged words."""
    labels={i:w["text"] for c in plan["captions"] for w in c["words"] for i in w["ids"]}
    for word in plan["words"]:
        a,b=boundaries(plan,word)
        yield dict(id=word["id"],text=labels.get(word["id"],word["text"]),
                   start=a/FPS,end=b/FPS,at=word["start"],until=word["end"])


def around(plan,anchor,before=1.,after=1.):
    word=next((w for w in plan["words"] if w["id"]==anchor),None)
    require(word is not None,"واژهٔ انتخابی پیدا نشد یا پس از برش باقی نمانده است.")
    a,b=boundaries(plan,word,before,after)
    result=slice_plan(plan,a,b,keep_text=True)
    result["excerpt"]=dict(anchor=anchor,first_frame=a,stop_frame=b,full_frames=plan["frames"],
                           word_time=word["start"],before=before,after=after)
    return result


def preview(plan,seconds):
    require(number(seconds) and seconds>=1,"Preview must be at least one second")
    return slice_plan(plan,0,min(plan["frames"],round(seconds*FPS)))


def slice_plan(plan,first,stop,*,keep_text=False):
    require(0<=first<stop<=plan["frames"],"Invalid excerpt boundaries")
    keeps=[]
    for span in plan["keeps"]:
        a=max(first,span["dest"])
        b=min(stop,span["dest"]+span["stop"]-span["first"])
        if a<b:
            offset=span["first"]-span["dest"]
            keeps.append(dict(first=offset+a,stop=offset+b,dest=a-first))
    start,end=first/FPS,stop/FPS
    def clip(rows,*,events=False):
        result=[]
        for row in rows:
            a,b=row["start"],row["end"]
            if a>=end-1e-9 or b<=start+1e-9:
                continue
            copy=dict(row,start=max(0.,a-start),end=min(b,end)-start)
            if events:
                if a<start:
                    copy["phase_start"]=a-start
                    copy.pop("sound",None)
                if row["kind"] in ("focus","inset"):
                    copy.update(full_start=a,full_end=b,skip_frames=max(0,first-frame(a)))
                if row["kind"]=="subject":
                    copy.update(phase_start=a-start,phase_end=b-start)
            if "words" in row:
                if keep_text:
                    # Preserve the complete on-screen line even when playback starts mid-caption.
                    # Words outside the excerpt are visible but have no active highlight here.
                    copy["words"]=[dict(w,start=min(end,max(start,w["start"]))-start,
                                        end=min(end,max(start,w["end"]))-start,
                                        phase_start=w["start"]-start) for w in row["words"]]
                else:
                    copy["words"]=clip(row["words"])
            result.append(copy)
        return result

    tracking=camera_path(plan.get("tracking",[]),[dict(first=first,stop=stop,dest=0)],
                         plan["frames"]/FPS,resolved=True)
    words=clip(plan["words"])
    for w in words:
        w["group"]=max(i for i,s in enumerate(keeps) if s["dest"]<=w["start"]*FPS+1e-4)
    result=dict(plan,keeps=keeps,frames=stop-first,tracking=tracking,words=words,
                captions=clip(plan["captions"]),events=clip(plan["events"],events=True),preview=True)
    if "panels" in plan:
        result["panels"]=clip(plan["panels"])
        for r in result["panels"]:
            # Preserve the original transition phase when slicing through a neighboring interval.
            r["start_frame"]-=first
            r["stop_frame"]-=first
    return result
