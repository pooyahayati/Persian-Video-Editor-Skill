# Style library

Run `python -B scripts/pve.py styles` for current parameters and Persian names. All seven styles keep the bundled Persian font and right-to-left shaping.

| ID | Suggested use | Typical emphasis |
| --- | --- | --- |
| educational | Concepts and examples | Mint cards, up to five words |
| minimal | Interview or quiet talk | Small neutral captions, hold automatic cues |
| energetic | Quick explanations | Yellow emphasis, three-word groups |
| lecture | Long explanations | Blue ruled panels and underlined words |
| workshop | Software or hands-on demos | Green tool cards, lifted words, four-word groups |
| documentary | Reflective storytelling | Warm restrained type, longer grouping |
| spotlight | Brief questions and emphasis | Heavy rose accents and short lifted groups |

The canonical parameters are in [styles.json](../assets/styles.json). The visual rules are in the packaged overlay stylesheet. A supplied phrase list takes precedence over automatic word limits. A cue's semantic need takes precedence over the style's density. Existing projects retain saved events.

## Reusable local profile

```sh
python -B scripts/pve.py reference "example.mp4" --output "look.json"
python -B scripts/pve.py direct "words.json" --duration 36 --profile "look.json" --style match
python -B scripts/pve.py plan "recording.mp4" "lesson" --words "words.json" --profile "look.json" --style workshop --motion underline --accent "#97DAFA"
```

The reference may be silent. The `reference` command prints JSON by default and refuses to overwrite an existing output. Use `--profile` to avoid probing the reference again. Alternatively use `--reference` on plan or edit, without a profile. Use `inspect` separately to see a source contact sheet. Its broader inspection report is not a style profile.

A named style selects the family. Only `--style match` adopts a recommendation. When planning, explicit accent and motion override the measured accent and motion. The style defaults supply missing values. Use the root edit file for later changes or render with a named style to recompute the look from the retained reference. Rendering leaves event choices alone.

## Interpret estimates

The tool samples 12 small RGB frames for a palette of up to three bright accents and normalized luma, contrast and saturation. A separate bounded grayscale pass measures median frame-to-frame change at approximately 5 Hz, up to 360 samples. The motion value also reflects edits and lighting. Short bright excursions that immediately return to the same image are marked as likely flashes. Scene candidates give mean and median shot duration. The median sets suggested spacing within 2.6 to 6 seconds.

A reference shorter than one second gets a conservative suggestion. For longer clips, fast cuts favor energetic or spotlight, frequent changes favor workshop, darker high-contrast footage favors documentary, low saturation and longer takes favor minimal, and stable long shots favor lecture. Review the actual reference for cuts, framing, caption pacing and meaningful visual cues. A busy background can dominate the measured palette. Profiles contain a file fingerprint and measurements only. Images, original text, typefaces, music and speech stay out of the profile.
