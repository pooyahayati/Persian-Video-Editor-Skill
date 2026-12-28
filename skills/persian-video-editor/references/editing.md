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

New `plan` and `edit` projects list proposed quiet cuts with `enabled: false`. Review each join before enabling it. `--apply-quiet-cuts` opts into applying all those suggestions for an experimental run. Existing plans retain their saved flags. The `render --reviewed-auto` option explicitly reselects cues from the corrected wording after the operator has checked the entire passage. It rewrites only the exported snapshot and may select new cues, including previously deleted proposals. Use normal `render` to respect existing selections. Inspect `experimental`, `warnings` and the phone review in `checks.json`.

- `cuts` is a list of removals, e.g. `{"start":2.4,"end":3.1,"reason":"duplicate take","enabled":true}`. Use JSON booleans only. Set `"enabled":false` to restore an interval. An omitted flag defaults to true. A string such as `"false"`, a number or null is rejected. Times must be finite seconds in the source range and span at least one frame after rounding, even for disabled cuts. A cut may hide a known anchor. An unknown ID is an error with the field path. Keep the actual time between words and the audible attack of the next word. A frame-snapped cut crossing a word is an error. For repeated takes keep the clean, intended statement. Review the joins by ear. A cut covering a whole phrase also removes events anchored to it.
- `review` records repeat candidates. No repeated word is automatically deleted. Check the full text for phrases missed by adjacent-token comparison, including corrections and intentional repetition. Protect «نه»، «نمی‌شود»، «فقط» and units.
- With local ASR, review includes digit tokens and common quantity terms, words with model probability below 0.65 and tokens without usable duration. These hints use source seconds. They cannot certify the other words. Repair omissions from the recording with real timings. Across ASR, aligned dialogue, supplied text and older projects, numeric graphics stay proposals until separately checked. Inspect `review`, `direction` and the next sentence for corrections. To approve a stat or chart, copy the checked event to `events` and explicitly set `"origin":"manual","verified":true`. Only do so after checking the evidence. A stat must still match its signed value and adjacent unit at the effective anchor. Use a chart only for independently verified, same-unit values. Unattributed or unverified numeric events are withheld and retained in review, including legacy ones. Check `checks.json` for warnings and proposals.
- `corrections` replaces **display** text for contiguous IDs. For instance `[{"ids":["w8","w9","w10"],"text":"API"}]`. Use a single replacement for split «می» + «شود» → «می‌شود». The merged caption spans the original words. Do not alter the claim. Avoid conflicting spans or crossing cuts. Fully cut corrections sleep until restored. Partial removal of a merged caption requires fixing the span. Automatic cues use effective caption text and source IDs. Check manual cues after corrections. The render snapshot and timeline contain the refreshed decisions. The root project stays unchanged.
- `caption_position` is bottom or top. Graphics take the other zone. `fit` is crop or contain. Prefer contain for full screen recordings and wide sources. In crop mode set `focus_x` to 0 for the left edge, 0.5 for centre or 1 for the right edge. Examine the actual result.
- Use one of the seven [style IDs](styles.md) for `style`. Use `match` on the command line to resolve a reference recommendation. Change it in the plan or use `--style` on render. Style changes the presentation. Revisit the list of events separately to change storytelling.

## Meaning, framing and style

- `beats` records source IDs, passages and possible roles. Boundaries use pauses, punctuation, cut edges and a 36-word cap. Read across boundaries before interpreting a contrast or correction. `ideas` contains an excerpt and an anchored `proposal`. Local Persian rules cover examples, comparisons, tools, steps and other common teaching cues. Manually add missing visuals or drop misleading suggestions.
- `--auto-cues` can add neutral illustrations on supplied or aligned words. Raw recognition and minimal style keep them as ideas. Questions, contrasts, conditions and common quantities stay for review. Review source excerpts, measurements and units when promoting a suggestion. The snapshot is created at planning time. Check spacing and meaning again after changing cuts.
- `--face-model` samples 12 points, selects a single crop using the median face center, or requests containment when coverage is weak or faces compete. On full-frame 9:16 input isolated secondary detections are counted separately. This default uses a static crop. A high face can select `lower`. Override ambiguous placement after inspection.
- `layout` is `classic` by default without face analysis. `lower` reserves a dark lower caption zone near 76% height and moves graphics below the face. The gradient can cover old subtitles in this zone. It cannot remove arbitrary burned-in text. Set `caption_position` to `bottom` with that layout. `motion` is `color`, `lift` or `underline`. Latin runs keep left-to-right reading order.
- `--reference` infers a light accent from saturated colors and estimates pacing from candidate scene changes. It chooses motion and the minimum spacing between proposed illustrations. Check the reference sheet for flashes, large backgrounds or false cuts. Override `accent` with a readable six-digit hex value or null. Explicit `--motion` wins. No reference footage, captions or soundtrack enter the mix.

## Follow a speaker

Add `--follow` to `plan` or `edit` with `--face-model` for one moving presenter on wide footage. The local detector samples about five times a second, up to 300 samples. The path smooths small movements and bridges short gaps. Check `framing.follow_status` and `tracking` in the project. Each key contains an original 30 fps `frame` and a `focus_x` fraction of the available horizontal travel. The renderer maps the keys around cuts and uses the same pan for the subject mask. Set `tracking` to an empty list to restore manual framing before changing `fit`.

Multiple faces, abrupt movement, prolonged loss, weak coverage or a face wider than the crop favor containment. The ordinary crop is kept for small movements and footage with no horizontal space. There is no identity recognition. Check who is visible at each turn, especially with moving cameras, busy backgrounds or long recordings.

## Timing audit

Use source-time marks, in seconds, for the current uncut recording. Each needs one original word ID, matching source text, and a checked start or end or both. Use one entry per ID.

```json
[{"id":"w1","text":"برای","start":0.31},{"id":"w2","text":"مثال","start":0.63,"end":0.98}]
```

```sh
python -B scripts/pve.py timing "my-edit" --marks "marks.json" --tolerance-ms 100
```

Positive differences mean the planned boundary is late. The mean, median, 95th percentile and maximum use absolute milliseconds. The default command reports deviations without failing. A reference mismatch always fails, including wrong signs, decimal points or units. Persian, Arabic and ASCII digits, the two decimal points and the two minus glyphs are compared consistently.

For an enforceable threshold, add `--strict --min-coverage 0.9`. This example needs at least 90% of the original word IDs. Strict mode defaults to full word coverage. Each unique ID with at least one checked boundary counts once. `boundary_coverage` separately shows the fraction of all possible edges. The JSON report includes `passed`. The process exits with 2 for a strict miss, 1 for invalid reference data and 0 for a valid measurement outside strict mode. Record which boundaries were checked and whether they were selected for known issues. Never use the same inferred timings as ground truth.

`--snap-pauses` optionally trims an edge that lands inside a quiet stretch of at least 150 ms. It keeps a 15 ms cushion, skips changes over 450 ms and avoids collapsing short words. The audio itself is unchanged by this option. Normal silence and edit decisions still apply, so review cuts after planning. Original values for changed IDs are in `timing_adjustments`. Replan without the option to restore the baseline. Avoid applying this to manually approved timings.

## Mixed text and uncertainty

Technical names and adjacent versions, such as `Visual Studio 2022` and `Python 3.12`, retain their recorded digits and run direction. Ordinary standalone digits in Persian prose are localized. Authored corrections keep their spelling and digits. Confirm ambiguous version, unit and punctuation boundaries against the recording. `origin: language` review items point to likely missing half-spaces, punctuation issues or negation. These rules are conservative hints. They never authorize rewriting speech. Check the effective captions and phone sample after any correction.

## Local insert manifest

For each project-local `inset` or `focus`, including older projects, first place the authorized file in the project and register its actual permission. Run from the skill folder. Paths after the project argument are relative to the project. Register files together only if they share the same usage basis.

```sh
python -B scripts/pve.py assets "my-edit" "assets/demo.mp4" "assets/button.png" --license "Recorded by the project owner for this lesson"
```

The example note must be replaced with accurate information. No permission is inferred or verified automatically. `assets.json` pins the SHA-256, license note, type and usable duration on the output frame grid. Stills have no intrinsic duration. Use a fresh filename and register it again when replacing an insert. The editor rejects a changed file, missing registration, invalid offsets and short videos before composition. The original source and root edit are never rewritten. No extra entry is needed for a `board` cropped from the pinned source.

An optional `offset` in seconds selects a position in the muted clip, rounded to the closest 30 fps frame. Leave enough footage through the last requested frame. A preview also checks the untruncated length of each insert it shows. `checks.json` and `timeline.json` list the verified files, offsets and output intervals for this run. Keep both project files and the original media together.

## Anchored graphics

Replace the suggestion list in `events` with events tied to the edited story. Anchor = the original word ID where the graphic appears. Duration is in **edited** seconds. Use one graphic at a time outside [timed teaching panels](panels.md). A timed panel has two separate slots for simultaneous graphics. Zoom and [subject effects](subject.md) each have an independent lane. No overlap within one lane. Keep cards and faces in separate, non-overlapping areas. Reduce duration if a later cut brings anchors closer. Use only a few sounds, or omit sound altogether.

Examples for different projects (choose real IDs, timings, evidence and local filenames):

```json
[
  {"kind":"keyword","anchor":"w1","title":"یک نکتهٔ مهم","duration":1.3},
  {"kind":"zoom","anchor":"w1","scale":1.1,"duration":1.4},
  {"kind":"stat","origin":"manual","verified":true,"anchor":"w7","title":"ساعت","value":10,"duration":1.4,"sound":"pop"},
  {"kind":"chart","origin":"manual","verified":true,"anchor":"w15","title":"زمان تدوین","unit":"ساعت","items":[{"label":"قبل","value":10},{"label":"بعد","value":2}],"duration":2.3,"sound":"click"},
  {"kind":"step","anchor":"w23","title":"انتخاب تصویر","index":"۲","duration":1.6},
  {"kind":"compare","anchor":"w35","title":"روند کار","right":"دستی","left":"خودکار","duration":2},
  {"kind":"inset","anchor":"w50","file":"assets/demo.mp4","duration":2.4,"sound":"swish"},
  {"kind":"focus","anchor":"w62","file":"assets/button.png","x":0.65,"y":0.4,"duration":1.8},
  {"kind":"illustration","anchor":"w70","icon":"clock","title":"زمان","detail":"مدت انجام کار","duration":2,"sound":"tap"},
  {"kind":"backdrop","anchor":"w78","title":"مرحلهٔ بعد","duration":1.9,"sound":"swish"}
]
```

A chart requires 2–4 same-unit numeric values. Never fake an axis or add a nonzero floor. Enter negative values as numbers. A comparison uses right then left reading order. An inset defaults to the first frame and is muted. Check the [registered clip](#local-insert-manifest) and duration. The focus ring uses fractions of the padded insert rectangle, measured from its top left. Stills are held. A short video requires an edit before rendering. Use only local media inside the project, no web links. Available icons are `clock`, `search`, `bolt`, `steps`, `note`, `mail`, `tools` and `compare`. Optional sound names are `click`, `pop`, `swish`, `tick`, `tap` and `paper`.

`backdrop` requires `fit: crop`, bottom captions, no overlapping zoom, and a local portrait model at render. Limit the title to 15 characters. Each active frame gets its own subject mask in the edited crop, behind the normal captions. Missing or unusable masks stop rendering. Inspect hair, fingers and title contrast. For a poor result remove the event or choose a regular title. The overlay and mask are temporary. `timeline.json` reports frame count and average coverage.

## Board and labeled inserts

A board uses a static rectangle in the original displayed frame, before horizontal reframing. It stays synchronized with the speech through cuts. The four fractions are left, top, width and height. Choose them from an uncut frame. Use a short label. Verify the rectangle through the entire event if the camera moves. For local inserts and focus rings, `label` is optional.

```json
[
  {"kind":"board","anchor":"w4","label":"نکتهٔ روی تخته","region":[0.61,0.12,0.36,0.30],"duration":2.4},
  {"kind":"focus","anchor":"w18","file":"assets/step.png","label":"محل ذخیره","x":0.65,"y":0.4,"duration":2}
]
```

The lower layout places labeled details under the sampled face where possible. If there is too little space, choose a different shot, shorten the label or reposition the graphic by changing layout.

## Review

Add `--phone` on render to save `phone.png` with up to four frames from the encoded video. Each is scaled to 360 by 640. The browser reports caption sizes at that width, character rate and possible collisions in `checks.json` under `phone`. Inspect flags below 14 px, above 20 characters per second, near the edges or overlapping a graphic. These are adjustable editorial decisions. A clean sheet cannot certify readability on every device. The checks do not read text already inside the video.


Check an exported frame at each important word, the frames on both sides of each cut, plus the first and last second. Inspect mixed-direction strings, small dots, negative signs, displayed values and number units. Compare the rendered speech against the intended statement. Listen for chopped consonants, abrupt noise changes, pops and SFX masking. Review page buttons seek to each caption. Check the MP4 again after any changes. The diagnostics measure stream lengths and dimensions; they cannot judge editorial intent or spoken accuracy.
