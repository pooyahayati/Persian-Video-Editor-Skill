"""Local looks and portable reference measurements. No paths or media in profiles."""
from pathlib import Path
import json
import math
import re
from statistics import median

BOOK = json.loads((Path(__file__).resolve().parents[1]/"assets/styles.json").read_text(encoding="utf8"))
STYLES = tuple(BOOK)
SCHEMA = "pve-reference-1"
MOTIONS = ("color","lift","underline")


def color(value):
    if not isinstance(value, str) or not re.fullmatch(r"#[a-fA-F0-9]{6}",value):
        raise ValueError("Expected #RRGGBB")
    return value


def choose_style(mean, motion, brightness, saturation, contrast):
    """Match measured tendencies only. No font or speaker identity inference."""
    if mean < 2.4:
        return ("spotlight" if saturation >= .40 else "energetic"), "rapid cuts"
    if motion > .12:
        return "workshop", "frequent visual changes"
    if brightness < .32 and contrast > .12:
        return "documentary", "dark high-contrast footage"
    if saturation < .15 and mean >= 6:
        return "minimal", "quiet palette and long shots"
    if mean >= 8 and motion < .055:
        return "lecture", "stable long shots"
    return "educational", "moderate pace"


def enrich(basic, duration, pixels, hz):
    """Use a second bounded luma stream for motion independent of color palette votes."""
    size = 64*36
    if len(pixels) < size or len(pixels)%size:
        raise ValueError("Incomplete reference measurement")
    frames = [pixels[i:i+size] for i in range(0,len(pixels),size)]
    differences = [sum(abs(a-b) for a,b in zip(left,right))/(size*255)
                   for left,right in zip(frames,frames[1:])]
    # One bright/dark frame followed by a near return to the original is likely a flash.
    flashes = []
    for i in range(1,len(frames)-1):
        if min(differences[i-1:i+1]) < .28:
            continue
        recovery = sum(abs(a-b) for a,b in zip(frames[i-1],frames[i+1]))/(size*255)
        if recovery < .06:
            flashes.append((i+.5)/hz)
    cuts = [t for t in basic["cut_candidates"] if all(abs(t-flash) > .85/hz for flash in flashes)]
    lengths = [b-a for a,b in zip([0.,*cuts], [*cuts,duration])]
    mean, middle = duration/len(lengths), median(lengths)
    # Median sample difference rejects isolated cuts. This is not optical flow.
    movement = median(differences or [0.])
    if len(frames) < 3 or duration < 1:
        style, reason = "educational", "short sample"
    else:
        style, reason = choose_style(middle, movement, basic["brightness"],
                                     basic["saturation"],basic["contrast"])
    return dict(basic, schema=SCHEMA, duration=round(duration,6), cut_candidates=cuts,
                mean_shot=round(mean,3), median_shot=round(middle,3),
                flash_candidates=[round(t,3) for t in flashes],
                movement=round(movement,4), motion_samples=len(frames), sample_hz=round(hz,4),
                recommended_style=style, reason=reason,
                cue_spacing=round(min(6.,max(2.6,middle*.7)),2),
                motion="lift" if middle<3 or movement>.12 else "underline" if middle<8 else "color")


def checked_profile(profile):
    """Validate measurements, including those from JSON, before routing the edit."""
    if not isinstance(profile,dict) or profile.get("schema") != SCHEMA:
        raise ValueError("Use a profile exported with the reference command")
    if profile.get("recommended_style") not in STYLES or profile.get("motion") not in MOTIONS:
        raise ValueError("Unknown reference style or motion")
    allowed = {"schema","recommended_style","motion","accent","palette","sha256","reason",
               "duration","mean_shot","median_shot","cue_spacing","brightness","saturation",
               "movement","contrast","sample_count","sample_hz","motion_samples",
               "cut_candidates","flash_candidates"}
    if not set(profile) <= allowed:
        raise ValueError("Unsupported profile fields")
    def finite(x):
        return type(x) in (float,int) and math.isfinite(x)
    for key in ("cue_spacing","duration","mean_shot","median_shot","sample_hz"):
        if not finite(profile.get(key)) or profile[key] <= 0:
            raise ValueError("Invalid reference "+key)
    if not 1 <= profile["cue_spacing"] <= 30:
        raise ValueError("Invalid reference spacing")
    for key in ("sample_count","motion_samples"):
        if type(profile.get(key)) is not int or profile[key] <= 0:
            raise ValueError("Invalid sample count")
    for key in ("movement","contrast","brightness","saturation"):
        if not finite(profile.get(key)) or not 0 <= profile[key] <= 1:
            raise ValueError("Invalid reference "+key)
    for key in ("cut_candidates","flash_candidates"):
        times = profile.get(key)
        if not isinstance(times,list) or not all(finite(t) and 0 <= t <= profile["duration"] for t in times):
            raise ValueError("Invalid reference times")
        if times != sorted(set(times)):
            raise ValueError("Repeated or unordered reference times")
    if not isinstance(profile.get("reason"),str) or len(profile["reason"])>96:
        raise ValueError("Invalid recommendation")
    if "sha256" in profile and (not isinstance(profile["sha256"],str) or
                                not re.fullmatch("[a-f0-9]{64}",profile["sha256"])):
        raise ValueError("Invalid reference fingerprint")
    if profile.get("accent") is not None:
        color(profile["accent"])
    if not isinstance(profile.get("palette"), list) or len(profile["palette"]) > 3:
        raise ValueError("Invalid reference palette")
    for value in profile["palette"]:
        color(value)
    return profile


def resolve(requested, profile, motion=None, accent=None):
    if requested == "match":
        if not profile:
            raise ValueError("Matching requires --reference or --profile")
        requested = profile["recommended_style"]
    style = requested or "educational"
    if style not in BOOK:
        raise ValueError("Unknown style")
    look = BOOK[style]
    return dict(style=style, motion=motion or profile.get("motion") or look["motion"],
                accent=color(accent) if accent else profile.get("accent") or look["accent"])
