"""Compile optional word-anchored teaching intervals on the retained frame grid."""
import math

from timeline import FPS, regions, require


EXCLUDED = {"zoom","subject","backdrop"}
MEDIA = {"inset","focus","board"}
KEYS = {"first","last","anchors","speaker_position","speaker_percent",
        "caption_position","transition_frames","fallback"}


def frame(t):
    return math.ceil((t-1e-9)*FPS)


def validate_ranges(rows,original,orientation):
    require(isinstance(rows,list) and 1<=len(rows)<=200,"Specify 1 to 200 composition ranges")
    order={w["id"]:i for i,w in enumerate(original)} if original is not None else None
    previous=-1
    for r in rows:
        require(isinstance(r,dict) and set(r)<=KEYS,"Unknown composition range option")
        a,b=r.get("first"),r.get("last")
        require(all(isinstance(x,str) and x and (order is None or x in order) for x in (a,b)),
                "واژهٔ آغاز یا پایان بازه در گفتار وجود ندارد.")
        if order is not None:
            require(previous<order[a]<=order[b],"بازه‌ها باید به‌ترتیب گفتار و بدون هم‌پوشانی باشند.")
            previous=order[b]
        if "anchors" in r:
            ids=r["anchors"]
            require(isinstance(ids,list) and ids and all(isinstance(x,str) and x and
                    (order is None or x in order and order[a]<=order[x]<=order[b]) for x in ids)
                    and len(ids)==len(set(ids)),
                    "Panel content must refer to distinct words inside its range")
        percent=r.get("speaker_percent",50)
        require(type(percent) is int and 40<=percent<=60,"Panel speaker share must be 40 to 60")
        sides=("top","bottom") if orientation=="portrait" else ("left","right","top","bottom")
        require(r.get("speaker_position","top") in sides,"Panel speaker position incompatible with orientation")
        require(r.get("caption_position","bottom") in ("top","bottom"),"Invalid panel caption position")
        require(r.get("fallback","full") in ("full","skip"),"Invalid panel fallback")
        n=r.get("transition_frames",8)
        require(type(n) is int and 6<=n<=10,"Panel transition must be 6 to 10 frames")


def grouped(events,by_id):
    """Only join active compatible cues, never across a removed gap."""
    groups=[]
    for e in events:
        if e["kind"] in EXCLUDED or not e.get("split",True):
            continue
        word=by_id[e["anchor"]]
        if (groups and word["group"]==groups[-1]["segment"] and
                e["start"]-groups[-1]["end"]<=1.6 and e["end"]-groups[-1]["start"]<=12):
            g=groups[-1]
            g.update(last=word["id"],end=max(g["end"],e["end"]))
            g["items"].append(e)
        else:
            groups.append(dict(first=word["id"],last=word["id"],segment=word["group"],
                               start=e["start"],end=e["end"],items=[e]))
    return groups


def content_boxes(panel,position,dual):
    compact=panel["h"]<=650
    reserve=164 if compact else 265
    x,y,w,h=(panel[k] for k in ("x","y","w","h"))
    if position=="top":
        y+=reserve
    h-=reserve
    if not dual:
        return [dict(x=x,y=y,w=w,h=h)]
    # Separate simultaneous cues. Wide shelves read from the right, tall ones from the top.
    if w>=h*1.35:
        half=w//2-10
        return [dict(x=x+w-half,y=y,w=half,h=h),dict(x=x,y=y,w=half,h=h)]
    half=h//2-10
    return [dict(x=x,y=y,w=w,h=half),dict(x=x,y=y+h-half,w=w,h=half)]


def compile_ranges(project,events,words,warnings,orientation,options):
    source=project["words"]
    rows=options.get("ranges")
    if "ranges" in options:
        validate_ranges(rows,source,orientation)
    by_id={w["id"]:w for w in words}
    candidates=[]
    skipped=set()
    def fallback(r,items,reason):
        skip=r.get("fallback")=="skip"
        action="توضیح کنار گذاشته شد" if skip else "قاب کامل حفظ شد"
        warnings.append(f"بازهٔ {r['first']} تا {r['last']} — {reason}، {action}.")
        if skip:
            skipped.update(map(id,items))
            return
        # A full frame only has one graphic lane. Respect independent/locked items,
        # retain the earliest compatible card, and keep every original cue in edit.json.
        selected=set(map(id,items))
        occupied=[e for e in events if id(e) not in selected and id(e) not in skipped
                  and e["kind"] not in ("zoom","subject")]
        for item in items:
            if any(item["start"]<e["end"]-1e-6 and item["end"]>e["start"]+1e-6 for e in occupied):
                skipped.add(id(item))
                warnings.append(f"تصویر {item['anchor']} در قاب کامل جا نمی‌گیرد و برای بازبینی کنار گذاشته شد.")
            else:
                occupied.append(item)

    if rows is None:
        candidates=grouped(events,by_id)
    else:
        source_index={w["id"]:i for i,w in enumerate(source)}
        for r in rows:
            a,b=r["first"],r["last"]
            items=[e for e in events if e["kind"] not in EXCLUDED and e.get("split",True)
                   and source_index[a]<=source_index[e["anchor"]]<=source_index[b]
                   and ("anchors" not in r or e["anchor"] in r["anchors"])]
            if a not in by_id or b not in by_id:
                fallback(r,items,"تکیه‌گاه پس از برش باقی نمانده است")
                continue
            if not items:
                fallback(r,items,"توضیح معتبری در بازه پیدا نشد")
                continue
            missing=set(r.get("anchors",[]))-{e["anchor"] for e in items}
            if missing:
                warnings.append("توضیح‌های در دسترس نبودند — "+"، ".join(sorted(missing)))
            if by_id[a]["group"]!=by_id[b]["group"]:
                warnings.append(f"زمان پنل {a} تا {b} پس از برش داخلی دوباره محاسبه شد.")
            candidates.append(dict(r,start=by_id[a]["start"],end=by_id[b]["end"],items=items))

    result=[]
    evidence=project.get("framing",{})
    for r in candidates:
        items=r["items"]
        a,b=frame(r["start"]),frame(r["end"])
        fade=r.get("transition_frames",8)
        if not options["enabled"]:
            fallback(r,items,"نمای دونیمه غیرفعال است")
            continue
        if b-a<2*fade+6:
            fallback(r,items,"فرصت کافی برای ورود و خروج وجود ندارد")
            continue
        if evidence.get("multiple_faces") or evidence.get("large_motion"):
            fallback(r,items,"چند چهره یا حرکت زیاد به بازبینی نیاز دارد")
            continue
        selected=set(map(id,items))
        if any(id(e) not in selected and e["start"]<r["end"] and e["end"]>r["start"]
               for e in events if id(e) not in skipped):
            fallback(r,items,"تداخل حرکت، افکت یا تصویر دیگری در بازه")
            continue
        side=r.get("speaker_position",options["speaker_position"])
        percent=r.get("speaker_percent",options["speaker_percent"])
        caption=r.get("caption_position",project.get("caption_position","bottom"))
        speaker,panel=regions(orientation,dict(speaker_position=side,speaker_percent=percent))
        slots=[]
        occupied=[-1.,-1.]
        for e in items:
            free=[i for i,t in enumerate(occupied) if t<=e["start"]+1e-6]
            require(free,"At most two graphics may be visible together in a teaching panel")
            slot=free[0]
            slots.append(slot)
            occupied[slot]=min(e["end"],r["end"])
        if any(min(b-fade+1,frame(e["end"]))<=max(a+fade-1,frame(e["start"])) for e in items):
            fallback(r,items,"زمان نمایش یکی از عناصر با ورود یا خروج تداخل دارد")
            continue
        boxes=content_boxes(panel,caption,1 in slots)
        scene=dict(first=r["first"],last=r["last"],start=a/FPS,end=b/FPS,
                   start_frame=a,stop_frame=b,transition_frames=fade,caption_position=caption,
                   speaker_box=speaker,panel=panel,speaker_position=side,speaker_percent=percent,
                   anchors=[e["anchor"] for e in items],fallback=r.get("fallback","full"))
        for index,(e,slot) in enumerate(zip(items,slots)):
            box=boxes[slot]
            end=min(e["end"],r["end"])
            if rows is None and index+1<len(items) and e["kind"] not in MEDIA and 1 not in slots:
                end=max(end,items[index+1]["start"])
            e.update(panel=panel,content_box=box,slot=slot,end=end)
            if e["kind"] in MEDIA:
                margin=12 if box["h"]<=300 else 26
                h=box["h"]-2*margin-(92 if e.get("label") else 0)
                require(h>=96,"Panel insert too small. Shorten the label or separate the cues.")
                w=min(box["w"]-2*margin,round(h*2.15))
                e["box"]=dict(x=box["x"]+(box["w"]-w)//2,y=box["y"]+margin,w=w,h=h)
        result.append(scene)
    events[:]=[e for e in events if id(e) not in skipped]
    return result
