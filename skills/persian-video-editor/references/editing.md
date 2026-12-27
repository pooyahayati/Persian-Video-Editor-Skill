# Editing a plan

Project time starts at zero in the **source**. Do not edit the source hash, duration, word IDs or timestamps. All changes go in the project root's `edit.json`. Render writes a resolved `timeline.json` in output time. A local render is repeatable with the same input media and versions. Do not overwrite or import resolved output timings as source timings.

## Transcript

Use a JSON list of individual timed words or an object containing `words` or `segments[].words`. Each needs `text`, `start`, `end` in seconds. Aliases `word` and `w/s/e` are accepted. Times must increase and stay inside the recording. Correct an invalid transcript at its source before planning. Use one transcript for the original media, not a previous edit.

## Cut and caption decisions

- `cuts` is a list of removals, e.g. `{"start":2.4,"end":3.1,"reason":"duplicate take","enabled":true}`. Set enabled false to restore an interval. Keep the actual time between words and the audible attack of the next word. A frame-snapped cut crossing a word is an error. For repeated takes keep the clean, intended statement. Review the joins by ear. A cut covering a whole phrase also removes events anchored to it.
- `review` records repeat candidates. No repeated word is automatically deleted. Check the full text for phrases missed by adjacent-token comparison, including corrections and intentional repetition. Protect «نه»، «نمی‌شود»، «فقط» and units.
- With local ASR, review includes digit tokens, words with model probability below 0.65 and tokens without usable duration. These hints use source seconds. They cannot certify the other words. Repair omissions from the recording with real timings. Number cards inferred from ASR stay in `review[].proposal` until you check the figure, unit and context. Copy only verified proposals to `events`. Correct the event value independently of the caption. The direct supplied-words path assumes the supplied timing and values were checked. Review findings are copied to `checks.json` for reference.
- `corrections` replaces **display** text for contiguous IDs. For instance `[{"ids":["w8","w9","w10"],"text":"API"}]`. Use a single replacement for split «می» + «شود» → «می‌شود». The merged caption spans the original words. Do not alter the claim. Avoid conflicting spans or crossing cuts.
- `caption_position` is bottom or top. Graphics take the other zone. `fit` is crop or contain. Prefer contain for full screen recordings and wide sources. In crop mode set `focus_x` to 0 for the left edge, 0.5 for centre or 1 for the right edge. Examine the actual result.
- `style` is educational, minimal or energetic. Change it in the plan or use `--style` on render. Style changes the presentation. Revisit the list of events separately to change storytelling.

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
  {"kind":"focus","anchor":"w62","file":"assets/button.png","x":0.65,"y":0.4,"duration":1.8}
]
```

A chart requires 2–4 same-unit numeric values. Never fake an axis or add a nonzero floor. Enter negative values as numbers. A comparison uses right then left reading order. An inset plays from its first frame, muted. Trim or prepare the evidenced segment before adding it. Supply enough source duration. The focus ring uses fractions of the padded insert rectangle, measured from its top left. Stills are held; videos stop at their end. Use only local media inside the project, no web links. Replace any unsupported depth request with a reviewed alternative only after discussing the difference.

## Review

Check an exported frame at each important word, the frames on both sides of each cut, plus the first and last second. Inspect mixed-direction strings, small dots, negative signs, displayed values and number units. Compare the rendered speech against the intended statement. Listen for chopped consonants, abrupt noise changes, pops and SFX masking. Review page buttons seek to each caption. Check the MP4 again after any changes. The diagnostics measure stream lengths and dimensions; they cannot judge editorial intent or spoken accuracy.
