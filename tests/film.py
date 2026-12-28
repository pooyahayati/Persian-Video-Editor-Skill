"""Opt-in local test. Supply a portrait recording, speech lines, recipe and model paths."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ENTRY = Path(__file__).resolve().parents[1] / "skills/persian-video-editor/scripts/pve.py"


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def cli(*args):
    cmd = [sys.executable, "-B", str(ENTRY), *map(str, args)]
    return subprocess.check_output(cmd, timeout=540, encoding="utf8").strip()


def fingerprint(file):
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def test(args):
    # All media, timings and reviewed lines stay outside this repository.
    lines, recipe = read(args.dialogue), read(args.recipe)
    sections = []
    pos = 0
    for start, end, first, stop in recipe["windows"]:
        assert first == pos and pos < stop <= len(lines)
        sections.append(dict(start=start, end=end, lines=lines[first:stop]))
        pos = stop
    assert pos == len(lines)
    old = fingerprint(args.source)
    args.dest.mkdir(parents=True, exist_ok=False)
    dialogue, project = args.dest/"windows.json", args.dest/"project"
    dialogue.write_text(json.dumps(sections, ensure_ascii=False), encoding="utf8")
    cli("plan", args.source, project, "--model", args.model, "--dialogue", dialogue,
        "--reference", args.reference, "--face-model", args.models/"face.onnx", "--auto-cues", "--reviewed")
    file = project/"edit.json"
    data = read(file)
    assert data["source"]["sha256"] == old
    assert data["transcript_source"] == "aligned"
    assert [w["text"] for w in data["words"]] == " ".join(lines).split()
    assert len(data["phrases"]) == len(lines)
    assert data["reference"]["sha256"] == fingerprint(args.reference)
    assert data["reference"]["sample_count"] == 12
    assert data["motion"] == data["reference"]["motion"]
    assert data["accent"] == data["reference"]["accent"]
    assert data["fit"] == "crop" and data["framing"]["detections"] >= 6
    assert data["layout"] == "lower"
    assert any(e["kind"] == "illustration" for e in data["events"])
    for idea in data["ideas"]:
        assert (idea["proposal"] in data["events"]) != idea["needs_review"]
    data["events"].extend(recipe["events"])
    data["motion"] = recipe.get("motion", data["motion"])
    file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf8")
    pack = Path(cli("render", project, "--width", args.width,
                    "--portrait-model", args.models/"portrait.onnx"))
    plan = read(pack/"timeline.json")
    assert not plan["warnings"]
    assert plan["motion"] == data["motion"]
    assert .02 < plan["portrait"]["mean_coverage"] < .975
    frames = sum(e["start"] <= i/plan["fps"] < e["end"] for e in plan["events"]
                 if e["kind"] == "backdrop" for i in range(plan["frames"]))
    assert plan["portrait"]["frames"] == frames > 0
    assert [w["id"] for w in plan["words"]] == [w["id"] for w in data["words"]]
    checks = read(pack/"checks.json")["media"]
    assert checks["width"] == args.width and checks["height"] == args.width*16//9
    assert abs(checks["video_seconds"]-checks["audio_seconds"]) <= 1/plan["fps"]+.001
    assert len(plan["captions"]) == len(lines)
    assert (pack/"captions.srt").read_text(encoding="utf-8-sig").count(" --> ") == len(lines)
    subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-nostdin", "-i", str(pack/"video.mp4"),
                    "-map", "0:v", "-map", "0:a", "-f", "null", "-"], timeout=90, check=True)
    assert fingerprint(args.source) == old
    print(f"PASS: {len(plan['words'])} words, {len(lines)} phrases, {frames} masks, {checks['duration']} s")
    print(pack)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "dialogue", "recipe", "model", "models", "reference", "dest"):
        parser.add_argument("--"+name, type=Path, required=True)
    parser.add_argument("--width", type=int, default=540)
    test(parser.parse_args())
