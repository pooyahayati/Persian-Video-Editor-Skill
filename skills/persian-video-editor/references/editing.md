# Editing a plan

Project time starts at zero in the **source**. Do not edit the source hash, duration, word IDs or timestamps. All changes go in the project root's `edit.json`. Render writes a resolved `timeline.json` in output time. A local render is repeatable with the same input media and versions. Do not overwrite or import resolved output timings as source timings.

## Transcript

Use a JSON list of individual timed words or an object containing `words` or `segments[].words`. Each needs `text`, `start`, `end` in seconds. Aliases `word` and `w/s/e` are accepted. Times must increase and stay inside the recording. Correct an invalid transcript at its source before planning. Use one transcript for the original media, not a previous edit.

## Reviewed speech

`--dialogue` takes a list of nonoverlapping windows in source seconds with `--model`. Each holds up to 29 seconds of checked dialogue. Match each line to actual speech, including pauses between windows. The local model estimates token boundaries and the editor joins split pieces back to the exact supplied words. Missing or zero-duration words need corrected windows or measured `--words` input. A successful alignment alone cannot detect an incorrect script.

```json
[{"start":0,"end":6.3,"lines":["برای مثال،","با این ابزار کار می‌کنیم."]}]
```

The optional `phrases` field in a timed transcript or project lists every original ID once in order, e.g. `[["w1","w2"],["w3","w4","w5","w6"]]`. Corrected word spans must stay within one row. Cuts split or remove rows. Without authored lines, captions use the style's automatic grouping.

## Cut and caption decisions

- `cuts` is a list of removals, e.g. `{"start":2.4,"end":3.1,"reason":"duplicate take","enabled":true}`. Set enabled false to restore an interval. Keep the actual time between words and the audible attack of the next word. A frame-snapped cut crossing a word is an error. For repeated takes keep the clean, intended statement. Review the joins by ear. A cut covering a whole phrase also removes events anchored to it.
- `review` records repeat candidates. No repeated word is automatically deleted. Check the full text for phrases missed by adjacent-token comparison, including corrections and intentional repetition. Protect «نه»، «نمی‌شود»، «فقط» and units.
- With local ASR, review includes digit tokens and common quantity terms, words with model probability below 0.65 and tokens without usable duration. These hints use source seconds. They cannot certify the other words. Repair omissions from the recording with real timings. Number cards inferred from ASR stay in `review[].proposal` until you check the figure, unit and context. Copy only verified proposals to `events`. Correct the event value independently of the caption. The direct supplied-words path assumes the supplied timing and values were checked. Review findings are copied to `checks.json` for reference.
- `corrections` replaces **display** text for contiguous IDs. For instance `[{"ids":["w8","w9","w10"],"text":"API"}]`. Use a single replacement for split «می» + «شود» → «می‌شود». The merged caption spans the original words. Do not alter the claim. Avoid conflicting spans or crossing cuts.
- `caption_position` is bottom or top. Graphics take the other zone. `fit` is crop or contain. Prefer contain for full screen recordings and wide sources. In crop mode set `focus_x` to 0 for the left edge, 0.5 for centre or 1 for the right edge. Examine the actual result.
- `style` is educational, minimal or energetic. Change it in the plan or use `--style` on render. Style changes the presentation. Revisit the list of events separately to change storytelling.

## Meaning, framing and style

- `beats` records source IDs, passages and possible roles. Boundaries use pauses, punctuation, cut edges and a 36-word cap. Read across boundaries before interpreting a contrast or correction. `ideas` contains an excerpt and an anchored `proposal`. Local Persian rules cover examples, comparisons, tools, steps and other common teaching cues. Manually add missing visuals or drop misleading suggestions.
- `--auto-cues` can add neutral illustrations on supplied or aligned words. Raw recognition and minimal style keep them as ideas. Questions, contrasts, conditions and common quantities stay for review. Review source excerpts, measurements and units when promoting a suggestion. The snapshot is created at planning time. Check spacing and meaning again after changing cuts.
- `--face-model` samples 12 points, selects a single crop using the median face center, or requests containment when coverage is weak or faces compete. On full-frame 9:16 input isolated secondary detections are counted separately. No face identity or tracking. A high face can select `lower`. Override ambiguous placement after inspection.
- `layout` is `classic` by default without face analysis. `lower` reserves a dark lower caption zone near 76% height and moves graphics below the face. The gradient can cover old subtitles in this zone. It cannot remove arbitrary burned-in text. Set `caption_position` to `bottom` with that layout. `motion` is `color`, `lift` or `underline`. Latin runs keep left-to-right reading order.
- `--reference` infers a light accent from saturated colors and estimates pacing from candidate scene changes. It chooses motion and the minimum spacing between proposed illustrations. Check the reference sheet for flashes, large backgrounds or false cuts. Override `accent` with a readable six-digit hex value or null. Explicit `--motion` wins. No reference footage, captions or soundtrack enter the mix.

## Anchored graphics

Replace the suggestion list in `events` with events tied to the edited story. Anchor = the original word ID where the graphic appears. Duration is in **edited** seconds. One graphic at a time, optionally with a separate non-overlapping zoom lane. Never overlap cards or collide with a face. Reduce duration if a later cut brings anchors closer. Use only a few sounds, or omit sound altogether.

Examples for different projects (choose real IDs, timings, evidence and local filenames):

```json
[
  {"kind":"keyword","anchor":"w1","title":"یک نکتهٔ مهم","duration":1.3},
  {"kind":"zoom","anchor":"w1","scale":1.1,"duration":1.4},
  {"kind":"stat","anchor":"w7","title":"ساعت","value":10,"duration":1.4,"sound":"pop"},
  {"kind":"chart","anchor":"w15","title":"زمان تدوین","unit":"ساعت","items":[{"label":"قبل","value":10},{"label":"بعد","value":2}],"duration":2.3,"sound":"click"},
  {"kind":"step","anchor":"w23","title":"انتخاب تصویر","index":"۲","duration":1.6},
  {"kind":"compare","anchor":"w35","title":"روند کار","right":"دستی","left":"خودکار","duration":2},
  {"kind":"inset","anchor":"w50","file":"assets/demo.mp4","duration":2.4,"sound":"swish"},
  {"kind":"focus","anchor":"w62","file":"assets/button.png","x":0.65,"y":0.4,"duration":1.8},
  {"kind":"illustration","anchor":"w70","icon":"clock","title":"زمان","detail":"مدت انجام کار","duration":2,"sound":"tap"},
  {"kind":"backdrop","anchor":"w78","title":"مرحلهٔ بعد","duration":1.9,"sound":"swish"}
]
```

A chart requires 2–4 same-unit numeric values. Never fake an axis or add a nonzero floor. Enter negative values as numbers. A comparison uses right then left reading order. An inset plays from its first frame, muted. Trim or prepare the evidenced segment before adding it. Supply enough source duration. The focus ring uses fractions of the padded insert rectangle, measured from its top left. Stills are held; videos stop at their end. Use only local media inside the project, no web links. Available icons are `clock`, `search`, `bolt`, `steps`, `note`, `mail`, `tools` and `compare`. Optional sound names are `click`, `pop`, `swish`, `tick`, `tap` and `paper`.

`backdrop` requires `fit: crop`, bottom captions, no overlapping zoom, and a local portrait model at render. Limit the title to 15 characters. Each active frame gets its own subject mask in the edited crop, behind the normal captions. Missing or unusable masks stop rendering. Inspect hair, fingers and title contrast. For a poor result remove the event or choose a regular title. The overlay and mask are temporary. `timeline.json` reports frame count and average coverage.

## Review

Check an exported frame at each important word, the frames on both sides of each cut, plus the first and last second. Inspect mixed-direction strings, small dots, negative signs, displayed values and number units. Compare the rendered speech against the intended statement. Listen for chopped consonants, abrupt noise changes, pops and SFX masking. Review page buttons seek to each caption. Check the MP4 again after any changes. The diagnostics measure stream lengths and dimensions; they cannot judge editorial intent or spoken accuracy.
