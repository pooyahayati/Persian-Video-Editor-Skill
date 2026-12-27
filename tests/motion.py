"""Opt-in controlled movement test using a local portrait excerpt, outside the repo."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ENTRY = Path(__file__).resolve().parents[1] / "skills/persian-video-editor/scripts/pve.py"

# A fixed board with hand-drawn vector strokes. The moving pen reveals the underline.
BOARD = r"""[Script Info]
ScriptType: v4.00+
PlayResX: 1152
PlayResY: 640
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Draw,Arial,40,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.00,0:01:00.00,Draw,,0,0,0,,{\an7\pos(0,0)\p1\c&H2F2510&}m 902 226 l 1142 226 1142 336 902 336
Dialogue: 1,0:00:00.00,0:01:00.00,Draw,,0,0,0,,{\an7\pos(0,0)\p1\c&H84EFFF&}m 924 305 l 951 246 958 246 974 305 967 305 954 257 931 305 m 934 284 l 966 281 966 288 932 291 m 985 248 l 1012 246 1011 253 1001 254 996 296 1008 296 1007 303 978 304 979 297 989 296 994 254 984 255
Dialogue: 1,0:00:00.00,0:01:00.00,Draw,,0,0,0,,{\an7\pos(0,0)\p1\c&HE8FBF7&}m 1027 275 l 1053 275 1046 267 1051 263 1065 278 1050 293 1045 289 1053 281 1027 281 m 1078 307 l 1083 288 1111 248 1126 259 1096 299 m 1084 300 l 1087 292 1092 296 1084 300
Dialogue: 2,0:00:00.00,0:01:00.00,Draw,,0,0,0,,{\an7\pos(0,0)\p1\c&HBFF782&\clip(920,307,921,329)\t(180,1570,\clip(920,307,1126,329))}m 924 317 b 977 308 1090 312 1122 316 l 1120 321 b 1056 318 951 317 924 322
"""


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def cli(*args):
    return subprocess.check_output([sys.executable, "-B", ENTRY, *map(str, args)],
                                   timeout=440, encoding="utf-8").strip()


def checksum(file):
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").digest()


def fixture(args):
    root, start, end, rate = args.dest, args.start, args.end, args.speed
    assert 0 <= start < end and 1 <= rate <= 1.8
    secs = (end-start)/rate
    assert 6 <= secs <= 18
    lines = read(args.words)
    rows = [dict(text=w["text"], start=round((w["start"]-start)/rate, 5),
                 end=round((w["end"]-start)/rate, 5))
            for w in lines if start <= w["start"] and w["end"] <= end]
    assert len(rows) >= 8
    root.mkdir(parents=True, exist_ok=False)
    (root/"strokes.ass").write_text(BOARD, encoding="utf8")
    (root/"words.json").write_text(json.dumps(rows,ensure_ascii=False), encoding="utf8")
    graph = (f"[0:v]setpts=(PTS-STARTPTS)/{rate},fps=30,scale=360:640,setsar=1[person];"
             f"color=c=0x20343e:size=1152x640:rate=30:duration={secs}[wall];"
             f"[wall][person]overlay=x='269-239*cos(2*PI*t/{secs})':y=0:shortest=1,"
             "ass=strokes.ass[out]")
    subprocess.run(["ffmpeg","-v","error","-nostdin","-ss",str(start),"-t",str(end-start),
                    "-i",str(args.source.resolve()),"-filter_complex",graph,"-map","[out]","-map","0:a:0",
                    "-af",f"atempo={rate}","-c:v","libx264","-crf","16","-preset","veryfast",
                    "-pix_fmt","yuv420p","-c:a","aac","wide.mp4"],cwd=root,check=True,timeout=90)
    return rows


def frame(path, second):
    return subprocess.check_output(["ffmpeg", "-v", "error", "-ss", str(second), "-i",
                                    path,"-frames:v","1","-vf","scale=360:640","-pix_fmt","rgb24",
                                    "-f","rawvideo","-"],timeout=30)


def test(args):
    root = args.dest
    old = checksum(args.source)
    rows = fixture(args)
    project = root/"lesson"
    cli("plan", root/"wide.mp4", project, "--words",root/"words.json","--follow","--face-model",
        args.face_model,"--layout","lower","--motion","lift")
    data = read(project/"edit.json")
    print("Framing:",data["framing"],flush=True)
    assert data["framing"]["follow_status"] == "active"
    x = [k["focus_x"] for k in data["tracking"]]
    assert max(x)-min(x) > .4
    assert max(abs(a-b) for a,b in zip(x,x[1:])) < .14
    data["events"] = [dict(kind="board", anchor="w1", region=[902/1152,226/640,240/1152,110/640],
                           label=args.label, duration=2.4, sound="tap")]
    if args.groups:
        groups, index = [], 0
        for n in args.groups:
            assert n > 0
            groups.append([f"w{i+1}" for i in range(index,index+n)])
            index += n
        assert index == len(rows)
        data["phrases"] = groups
    (project/"edit.json").write_text(json.dumps(data,ensure_ascii=False), encoding="utf8")
    dest = Path(cli("render",project,"--phone","--width",args.width))
    plan, checks = read(dest/"timeline.json"), read(dest/"checks.json")
    phone, event = checks["phone"], plan["events"][0]
    assert phone["captions"] == len(plan["captions"]) and (dest/"phone.png").stat().st_size>10000
    assert not any(x["reason"] == "graphic overlap" for x in phone["flags"])
    assert event["box"]["y"] >= 1920*data["framing"]["face_bounds"][3]
    # The source diagram is to the right of every portrait crop. Detect its yellow
    # ink in the encoded inset during the cue only, without relying on metadata.
    def ink(pixels):
        a,b = int(event["box"]["y"]/3), int((event["box"]["y"]+event["box"]["h"])/3)
        return sum(pixels[i]>185 and pixels[i+1]>175 and pixels[i+2]<165
                   for i in range(a*1080, b*1080, 3))
    video = dest/"video.mp4"
    assert ink(frame(video, 1))>65 and ink(frame(video, 3.3))<15
    # The wall is dark blue. A fixed crop at the first pose would miss the
    # speaker's face at the turn. Check skin pixels in the middle on all three.
    for fraction in (.06, .5, .92):
        pixels = frame(video,checks["media"]["duration"]*fraction)
        assert len(pixels)==360*640*3
        assert sum(pixels[i]>100 and pixels[i]-pixels[i+2]>26
                   for y in range(120,225) for i in range(y*1080+420,y*1080+660,3))>950
    assert old == checksum(args.source)
    print("PASS", phone, flush=True)
    print(dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source","words","face-model","dest"):
        parser.add_argument("--"+name, type=Path, required=True)
    parser.add_argument("--start",type=float,required=True)
    parser.add_argument("--end",type=float,required=True)
    parser.add_argument("--speed",type=float,default=1.25)
    parser.add_argument("--width",type=int,default=360)
    parser.add_argument("--groups",type=int,nargs="+")
    parser.add_argument("--label",default="جزئیات روی تخته")
    test(parser.parse_args())
