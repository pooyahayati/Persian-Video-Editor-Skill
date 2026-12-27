"""Offline end-to-end rendering check with a synthetic source and timed words."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ENTRY = Path(__file__).resolve().parents[1] / "skills/persian-video-editor/scripts/pve.py"


def call(*args, fail=False):
    p = subprocess.run([str(x) for x in args], capture_output=True, timeout=160)
    if bool(p.returncode) != fail:
        raise AssertionError((p.returncode, p.stdout[-300:], p.stderr[-1300:]))
    return p.stdout


def cli(*args, fail=False):
    return call(sys.executable, "-B", ENTRY, *args, fail=fail).decode("utf8").strip()


def frame(video, t):
    return call("ffmpeg", "-v", "error", "-ss", str(t), "-i", video,
                "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-")


def colored(frame_data, xs, ys, channel):
    # Contrast over the other channel distinguishes the mint and coral marks
    # from white glyphs, skin-independent in this flat-background fixture.
    for y in ys:
        for x in xs:
            p = (360*y+x)*3
            r, g, _ = frame_data[p:p+3]
            if max(r, g) > 155 and (g-r if channel == "mint" else r-g) > 48:
                yield x


def test(root):
    original = root/"آزمون تدوین.mp4"
    call("ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=0x203446:s=360x640:d=5:r=30",
         "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono:d=5",
         "-c:v", "libx264", "-c:a", "aac", original)
    old = hashlib.sha256(original.read_bytes()).digest()
    project, words = root/"تدوین", root/"words.json"
    words.write_text(json.dumps([
        {"text":"با","start":.5,"end":.85},
        {"text":"GPT-4.1","start":.9,"end":1.1},
        {"text":"می‌توانیم","start":1.13,"end":1.7},
        {"text":"۲","start":3.1,"end":3.27},
        {"text":"ساعت","start":3.31,"end":3.9}]), encoding="utf8")
    cli("plan", original, project, "--words", words)
    cli("plan", original, project, "--words", words, fail=True)
    file = project/"edit.json"
    data = json.loads(file.read_text(encoding="utf8"))
    assert len(data["cuts"]) == 1 and data["events"] == []
    assert data["cuts"][0]["enabled"] is False and data["experimental"] == []
    opt = root/"quiet"
    cli("plan",original,opt,"--words",words,"--apply-quiet-cuts")
    explicit = json.loads((opt/"edit.json").read_text(encoding="utf8"))
    assert explicit["cuts"][0]["enabled"] is True and "quiet-cuts" in explicit["experimental"]
    assert any(r["proposal"]["anchor"]=="w4" and r["proposal"]["value"]==2
               for r in data["review"] if "proposal" in r)
    data["cuts"] = [{"start":0,"end":.3},{"start":4.3,"end":5}]
    data["events"] = [
        {"kind":"chart","origin":"manual","verified":True,"anchor":"w1","title":"مقایسه", "unit":"ساعت", "duration":1.35,
         "items":[{"label":"قبل","value":-2},{"label":"فعلی","value":0},{"label":"بعد","value":3}]},
        {"kind":"zoom","anchor":"w3","scale":1.12,"duration":.6},
        {"kind":"step","title":"مرحله دوم","anchor":"w4","index":"۲","duration":1,"sound":"pop"}]
    file.write_text(json.dumps(data),encoding="utf8")
    result = Path(cli("render",project,"--allow-silent","--width",360))
    video = result/"video.mp4"
    report = json.loads((result/"checks.json").read_text(encoding="utf8"))
    assert len(report["warnings"])==1 and "سکوت" in report["warnings"][0]
    for field in ("audio_seconds","video_seconds"):
        assert abs(report["media"][field]-4) <= 1/30
    assert (result/"review.html").is_file()
    text = (result/"captions.srt").read_text(encoding="utf-8-sig")
    assert "00:00:02,800" in text and "می‌توانیم" in text and "GPT-4.1" in text
    # Compare an active caption and the clean hold. Check actual colored pixels.
    on, off = frame(video,.72), frame(video,2)
    assert len(on) == len(off) == 360*640*3
    assert sum(abs(a-b)>45 for a,b in zip(on[360*420*3:],off[360*420*3:]))>500
    assert sum(abs(a-b)>45 for a,b in zip(on[:360*250*3],off[:360*250*3]))>500
    # Highlight travels right to left with the retained words at .2, .6 and .83.
    centers = []
    for picture in (frame(video,.35), on, frame(video,1.05)):
        xs = list(colored(picture, range(40,320), range(410,510), "mint"))
        assert xs
        centers.append(sum(xs)/len(xs))
    assert centers[0] > centers[1]+15 and centers[1] > centers[2]+15, centers
    # Horizontal bars share a zero origin. The middle row really is empty.
    def bar(y, hue):
        return set(colored(on, range(115,240), range(y-6,y+7), hue))
    negative, positive = bar(123,"coral"), bar(174,"mint")
    assert not bar(149,"mint") and not bar(149,"coral")
    assert 41 < len(negative) < 54 and 65 < len(positive) < 78
    # Lossy 4:2:0 encoding can blend one or two pixels at the origin.
    assert abs(max(negative)-min(positive)) <= 2 and 162 <= min(positive) <= 168
    # No narration in this fixture. The effect belongs to the retained fourth word.
    pcm = call("ffmpeg","-v","error","-i",video,"-map","0:a","-ar","8000","-ac","1","-f","s16le","-")
    import array
    samples = array.array("h",pcm)
    assert max(map(abs,samples[:21000])) < 120
    assert max(map(abs,samples[22400:23000])) > 150
    assert hashlib.sha256(original.read_bytes()).digest() == old
    # Repeat with a local labeled image and a deliberately fast phrase in
    # two layouts. Check the browser's measurements and the decoded picture.
    call("ffmpeg","-v","error","-f","lavfi","-i","color=c=0xb82e5a:s=300x136",
         "-frames:v","1",project/"نمونه.png")
    cli("assets",project,"نمونه.png","--license","Generated for this test")
    data["events"] = [dict(kind="focus",anchor="w1",file="نمونه.png",duration=.9,
                            x=.5,y=.52,label="جای دکمه")]
    data["phrases"] = [["w1"],["w2","w3"],["w4","w5"]]
    data["corrections"] = [dict(ids=["w1"],text="بخش آموزشی کوتاه")]
    sizes = []
    for layout in ("classic","lower"):
        data["layout"] = layout
        file.write_text(json.dumps(data),encoding="utf8")
        pack = Path(cli("render",project,"--allow-silent","--width",360,"--preview",1.7,"--phone"))
        stats = json.loads((pack/"checks.json").read_text(encoding="utf8"))["phone"]
        assert stats["captions"] == 2 and (pack/"phone.png").stat().st_size>10000
        assert {f["reason"] for f in stats["flags"]} == {"fast caption"}, stats
        sizes.append(stats["min_font_px"])
        shot = frame(pack/"video.mp4",.45)
        assert sum(shot[i]>145 and shot[i+1]<90 for i in range(0,len(shot),3))>7000
    assert sizes[1]>sizes[0]>=14, sizes
    print("Phone text sizes",sizes)
    data["source"]["sha256"] = "0"*64
    file.write_text(json.dumps(data), encoding="utf8")
    cli("render",project,fail=True)
    assert video.exists()
    print("PASS: Persian path, one keep, word highlights, signed and zero bars, sound, source protection")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        test(Path(d))
