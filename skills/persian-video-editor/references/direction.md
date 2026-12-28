# Semantic direction

Work from source-timed words and the speaker's full argument. Identify each passage as a definition, action, demonstration, measured change, alternatives, caveat or conclusion. Give the viewer one reason to look away from the speaker. Prefer a useful existing asset over a generic symbol. For the unrecognized or rhetorical parts, use the surrounding argument to improve the plan manually.

## How the agent chooses a shot

| Evidence in the recording | First choice | Stop or adapt when |
| --- | --- | --- |
| A definition, including «منظور از ...» | A short term with the speaker's explanation | The displayed text would only repeat the caption |
| An explicit action or «اول از همه» plus a command | A step, actual board region or registered screenshot | The speaker is hypothesizing, reversing an instruction or describing another person's claim |
| Named alternatives, a comparison or misconception | Two source-grounded labels in speaking order | The negation or qualification comes later. Wait for the complete contrast. |
| A metaphor, concrete example or demonstration | One matching visual, optionally in a split panel | A symbol would imply a claim not made. Prefer a licensed real insert when available. |
| A measurement or change | A stat or chart only after checking sign, amount, unit and context | Never invent units, a baseline, missing digits or a percentage. Keep uncertain claims in review. |
| A question, personal story, pause, or conclusion | Speaker and clear captions | A panel earns its place only if it teaches something extra. |

The local rules recognize some colloquial and written forms. They deliberately do not infer general intent from every Persian phrase. Inspect missed paraphrases yourself. Spoken integers through 999 are parsed conservatively for proposals. «از ده ساعت به دو ساعت» stays a proposal. Treat ambiguous homographs (for example «نه») as review material. Keep the exact transcript and preserve identifier spelling.

## Standalone mode

Run from the skill folder. These commands read JSON only. They neither open a recording nor modify an input.

```sh
python -B scripts/pve.py direct words.json --duration 16 --mode suggest
python -B scripts/pve.py direct words.json --duration 16 --mode auto --reviewed --output choices.json
python -B scripts/pve.py direct project/edit.json --mode auto --visuals visuals.json --output project/candidate.json
```

A word list requires the original duration. A complete project retains its source, cuts and corrections. A transcript-only result has no source path and cannot be rendered as-is. Use its decisions with the corresponding media plan. Passing `--reviewed` asserts that a person or agent has actually checked the words and timing. For new media plans use `--director suggest` or `--director auto` instead of the legacy `--auto-cues`. Raw model text never automatically promotes visuals.

The `direction` list contains original IDs, edited anchor time, excerpt, intent, status and reason. A `selected` proposal is already in `events`. A `suggested` one is available for inspection. A `review` entry needs judgment and a `hold` leaves the shot free. Numeric change charts require two explicit matching units, e.g. «از ۱۰ ساعت به ۲ ساعت». They remain for review. Do not turn a correction or a question into an asserted fact. Check digits against the recording even after transcription review.

The engine uses contextual Persian patterns and a bounded cue budget. It does not call an external language model. Explicit redirection can select new automatic cues. Rendering refreshes selected automatic cues with changed evidence, including older director cues without a fingerprint. Source IDs, merged captions, corrected text, cut boundaries and subsequent corrections determine the current evidence. Deleting a cue does not request another cue. For a manual lock set `"origin":"manual"` and remove the generated `basis`. Existing untagged nonnumeric events take precedence. For numeric approval follow [the event rules](editing.md#cut-and-caption-decisions). Review the candidate before using it as the project root's `edit.json`. Keep the prior file for rollback.

## Review and coverage

New plans default to suggestions. `--director auto` promotes eligible, checked suggestions. Supplied timestamps and alignment do not establish review. Pass `--reviewed` for checked words or dialogue, or use `render --reviewed-auto` on a fully checked saved edit to redraft only the export snapshot. The Boolean `transcript_reviewed` is independent of `transcript_source`. A historical source labeled `reviewed` is still recognized. Older supplied-only automatic choices need review. Manual decisions stay locked.

Inspect `review_queue` in the project and exported checks. It combines source and language flags, pending directions, legacy ideas and timeline warnings. The original arrays remain available. Suggestions survive a refresh. Explicitly redraft to select new visuals. A style override during render changes the look and preserves a valid existing selection. To select new shots for a different style, use `direct --style minimal --mode auto` on a working copy.

For each passage inspect `coverage` with its first and last source IDs, evidence fingerprint, actual events and disposition. For a deliberate uninterrupted shot add a mapping to the saved project, copying the entire current `basis` from that row. The placeholder below must be replaced.

```json
{"speaker_notes":{"w1":{"basis":"COPY_CURRENT_BASIS","reason":"حالت چهره هنگام پرسش برای فهم منظور گوینده مهم است."}}}
```

Changing the evidence invalidates this decision. Inspect the new passage before renewing it. Do not set these notes automatically. Remove the note to reopen that passage for redrafting. The checks file marks the editorial scope as `full_project`, even when preview playback is shorter. In an explicitly directed educational, lecture or workshop plan an empty visual track with unresolved passages blocks the complete export. Previews remain available. A manual zoom or subject treatment alone does not count as a teaching visual. Resolve all remaining pending passages as an editorial obligation even when a partial plan can render.

## Split framing and orientation

```sh
python -B scripts/pve.py plan "lesson.mp4" "portrait-edit" --words "words.json" --reviewed --director auto --split --speaker-percent 40 --speaker-position bottom
python -B scripts/pve.py render "portrait-edit" --phone --preview 10 --width 540
python -B scripts/pve.py render "portrait-edit" --orientation landscape --split --speaker-percent 57 --speaker-position right --width 1280 --phone
```

Use the review flag only after checking the recording. These settings work on plan, edit, direct and render. Render overrides affect the snapshot. Save orientation as `portrait` or `landscape`. The optional project field is `"composition":{"enabled":true,"speaker_percent":50,"speaker_position":"top"}`. Use whole percentages from 40 to 60 inclusive. Top and bottom allocate height. Left and right allocate width in landscape. The default split position is top for portrait, right for landscape. Omit all split options for full frame. Pass `--no-split` to disable a saved split.

For a continuous shot see [word-anchored panels](panels.md). Keep a single interval around a progressive reveal and review the actual frames with `--preview-word`.

In the original per-event mode, the panel follows the educational event's anchor and duration after cuts. No extra event kind is needed. It ends before a cut. The speaker returns to full frame between panels. Set `"split":false` on an individual event to keep the ordinary overlay. A simultaneous zoom or subject effect falls back to the full-frame overlay with a warning. A behind-subject title never splits. Landscape uses classic framing and does not run portrait tracking, alpha export, behind-subject titles or portrait effects. Use a fresh plan for tracked footage. Inspect `speaker_box`, each actual `panel`, the phone report and the first, middle and last frames of a split. The video itself contains timed graphics. Clickable questions need a separate player.

## Visual matches

Provide an array of rules in `visuals.json`. A longer whole phrase takes precedence. Event types are `focus`, `inset` and `board`. Only choose actual assets inside the project. Register [project-local inserts](editing.md#local-insert-manifest) and their permission before rendering. Existence, containment, duration and content are checked again at render. Direction never imports a file or follows a web link.

```json
[
  {"match":"دکمه ذخیره","event":{"kind":"focus","file":"assets/save.png","x":0.68,"y":0.45,"label":"ذخیره"}},
  {"match":"روی تخته","event":{"kind":"board","region":[0.52,0.12,0.45,0.4],"label":"مثال کلاس"}}
]
```

The example requires suitable source positions. Check the real rectangle and the timeline after cuts. See [event rules](editing.md).
