# Semantic direction

Work from source-timed words and the speaker's full argument. Identify each passage as a definition, action, demonstration, measured change, alternatives, caveat or conclusion. Give the viewer one reason to look away from the speaker. Prefer a useful existing asset over a generic symbol. For the unrecognized or rhetorical parts, use the surrounding argument to improve the plan manually.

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

## Visual matches

Provide an array of rules in `visuals.json`. A longer whole phrase takes precedence. Event types are `focus`, `inset` and `board`. Only choose actual assets inside the project. Register [project-local inserts](editing.md#local-insert-manifest) and their permission before rendering. Existence, containment, duration and content are checked again at render. Direction never imports a file or follows a web link.

```json
[
  {"match":"دکمه ذخیره","event":{"kind":"focus","file":"assets/save.png","x":0.68,"y":0.45,"label":"ذخیره"}},
  {"match":"روی تخته","event":{"kind":"board","region":[0.52,0.12,0.45,0.4],"label":"مثال کلاس"}}
]
```

The example requires suitable source positions. Check the real rectangle and the timeline after cuts. See [event rules](editing.md).
