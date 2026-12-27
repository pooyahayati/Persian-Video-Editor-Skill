# Subject effects and transparent export

Use a single presenter with clear edges. These features require the [verified local portrait model](setup.md#optional-local-vision), the optional vision runtime and `fit: crop`. Do not switch a protected wide shot to crop solely to enable an effect. Check the planned crop first. The model estimates foreground from pixels, without identifying a person or reading a green screen.

## Whole shot or timed effect

```sh
python -B scripts/pve.py render "lesson" --portrait-model "D:/models/portrait.onnx" --subject-effect blur
python -B scripts/pve.py render "lesson" --portrait-model "D:/models/portrait.onnx" --cutout
```

For a sustained treatment, choose one `--subject-effect`. To place effects on specific words, omit that global flag and add events to `edit.json`. These examples require suitable existing word IDs. Inspect each event on the subject and in the context of the lesson.

```json
[
  {"kind":"subject","anchor":"w4","effect":"blur","duration":2.1,"strength":0.8,"fade":0.18},
  {"kind":"subject","anchor":"w18","effect":"outline","color":"#9EF0DA","duration":1.5,"fade":0.1},
  {"kind":"subject","anchor":"w32","effect":"dim","duration":2.5,"strength":0.4}
]
```

| Effect | What changes |
| --- | --- |
| blur | Softens the background with a Gaussian blur |
| mono | Removes background saturation |
| dim | Darkens the background, default strength 0.65 |
| solid | Blends the background into a chosen flat color |
| outline | Draws a narrow outer contour using the accent or specified color |
| glow | Softly lights the outside edge with the accent or specified color |

`strength` is greater than zero and at most one. Except for dim it defaults to one. `fade` specifies up to two seconds at each end of a timed effect, default 0.12. It is shortened to fit a short event. Colors must be six-digit hex and are available only for solid, outline and glow. Global treatment has no fade. Use a single timed effect at any instant. Graphics and captions can share the time range. Backdrop titles may overlap subject effects, but may not overlap a zoom.

## What is delivered

`--cutout` adds a silent, 30 fps `subject.mov` using QuickTime Animation with straight alpha. This layer follows cuts, crop and horizontal tracking. It precedes digital zoom, graphics, captions, background treatments and audio. Keep the normal MP4 for playback. Check the layer on light and dark backgrounds in an alpha-aware editor. Transparent pixels can retain source RGB information, so an alpha layer does not redact sensitive background content.

Without cutout, only frames covered by a subject or backdrop cue require inference. With cutout, the full edited interval does. One shared 288 × 512 estimate is scaled to the output, with limited smoothing between similar adjacent frames. Smoothing resets across cuts and inactive spans. Temporary gray planes can each use about 265 MB per minute, in addition to the lossless layer and overlay. Use a short preview to check edge quality and disk needs.

The render fails on missing or unverified weights, nonfinite output or severely empty/full masks. Inspect hair, fingers, fast turns and the first frame after each cut. The timeline's `portrait` field summarizes frames and coverage. Coverage is a diagnostic only. If the scene fails, change the cue range, choose a clearer shot or remove the treatment.
