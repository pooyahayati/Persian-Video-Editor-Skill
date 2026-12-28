# راه‌اندازی در ویندوز

پیش‌نیازهای مشترک، پایتون نسخهٔ ۳٫۱۱ یا بالاتر، محیط `Node.js` از ۲۲٫۱۲ به همراه `npm`، مرورگر کروم یا اج و ابزارهای `FFmpeg` و `FFprobe` نسخهٔ ۸ یا بالاتر هستند. آزمون بسته روی پایتون ۳٫۱۲ و محیط `Node.js` نسخهٔ ۲۴ اجرا می‌شود. نصب وابستگی‌ها به اینترنت نیاز دارد. مسیر هر پروژهٔ تدوین را بیرون از پوشهٔ مهارت انتخاب کنید.

[راهنمای ارتقا، بازگشت و تغییرات ناسازگار](release.md)

در نمونه‌ها، پوشه‌های مدل، رسانه و خروجی هم‌سطح پوشهٔ مهارت هستند. مسیرها را متناسب با رایانهٔ خود انتخاب کنید. پیش از باز کردن بسته، شناسهٔ صحت آن را با [راهنمای بررسی نسخه](release.md) تطبیق دهید.

پس از نصب، [راهنمای صفحهٔ تعاملی](intake.md) را برای انتخاب تنظیمات و اجرای محلی بخوانید. صفحه با فرمان `--interactive` فعال می‌شود. به نصب سرویس، حساب کاربری یا باز کردن درگاه شبکهٔ عمومی نیاز ندارد.

## نصب از بستهٔ مهارت

بستهٔ کوچک مهارت را در پوشه‌ای تازه باز کنید. اگر از قبل نسخه‌ای نصب شده، ابتدا نسخهٔ تازه را در پوشهٔ آزمایشی بررسی و نسخهٔ قبلی را حفظ کنید. در نمونهٔ زیر از پوشهٔ دریافت فایل شروع می‌کنید. فرمان‌ها نصب فعال را تغییر نمی‌دهند.

```powershell
$trial = Join-Path $env:TEMP ("pve-" + [guid]::NewGuid())
Expand-Archive -LiteralPath '.\persian-video-editor-1.3.0.zip' -DestinationPath $trial
Set-Location -LiteralPath (Join-Path $trial 'persian-video-editor')
npm.cmd ci --ignore-scripts
python -B -X utf8 scripts/pve.py doctor
```

برای نصب تازه در کدکس، کل پوشهٔ آزمایش‌شده را با نام `persian-video-editor` در مسیر مهارت‌ها قرار دهید. مسیر پیش‌فرض در ویندوز `$HOME\.codex\skills` است. در صورت وجود پوشهٔ هم‌نام روی آن کپی نکنید. پس از انتقال، بررسی محیط را از مقصد اجرا و نشست کدکس را تازه کنید.

## نصب از مخزن یا بستهٔ کد منبع

وارد ریشه‌ای شوید که فایل راهنما، پوشهٔ مهارت‌ها و آزمون‌ها کنار هم قرار دارند. در بستهٔ کد منبع نام این پوشه `Persian-Video-Editor-source` است. از ثبت متناظر با نسخهٔ مدنظر استفاده کنید.

```powershell
Set-Location -LiteralPath '.\skills\persian-video-editor'
npm.cmd ci --ignore-scripts
python -B -X utf8 scripts/pve.py doctor
```

در هر دو روش، بررسی محیط باید مرورگر را باز کند، قلم وزیرمتن را بارگذاری کند و روی یک ورودی ساختگی، زیرنویس و صدا را رمزگذاری و دوباره بخواند. مسیر صریح اشتباه باعث توقف می‌شود. برای رفع خطای مرورگر مسیر واقعی دستگاه را جایگزین کنید.

```powershell
$env:PVE_CHROME = Join-Path $env:ProgramFiles 'Google\Chrome\Application\chrome.exe'
python -B -X utf8 scripts/pve.py doctor
```

برای تدوین با متن زمان‌دار، مدل لازم نیست. فقط مسیر مدل‌های موجود و موردنیاز را بدهید. آزمون گفتار از سکوت ساختگی و آزمون تصویر از آرایهٔ عددی استفاده می‌کند. این بررسی کیفیت تشخیص گفتار و مرز سوژه را نمی‌سنجد.

```powershell
python -B -X utf8 scripts/pve.py doctor --model "../models/small"
python -B -X utf8 scripts/pve.py doctor --face-model "../models/face.onnx" --portrait-model "../models/portrait.onnx"
```

## Local setup

Run these commands from the installed skill directory, not the media project. Use a separate working directory for each film. If the skill folder is read-only, copy the complete skill to a writable working location first. Do not mix the three upstream projects' installation scripts.

The base path uses Python 3.11+, Node.js 22.12+ with npm, a local Chrome/Edge/Chromium, and FFmpeg 8+ with FFprobe, libx264, AAC, qtrle, silencedetect, loudnorm and sidechaincompress. Expose executables on PATH. Set PVE_CHROME to the absolute browser executable if discovery fails.

```sh
npm ci --ignore-scripts
python -B scripts/pve.py doctor
```

The included font is local. The renderer launches its own headless browser profile and works offline. Rendering without vision and planning from --words without face detection use Python's standard library. Output is 30 fps. Portrait widths are 360, 540, 720 and 1080. For landscape use 640, 960, 1280 or 1920. Legacy portrait sizes map to the equivalent short edge in landscape. The default long edge is 1920. Use a smaller preview first. See [split-screen settings](direction.md).

## Audio selection and migration

The clock begins at the container origin. Preserve leading silence and the first video frame when stream starts differ. Use this same time axis for external word or dialogue files. Do not shift them a second time.

```sh
python -B scripts/pve.py plan "recording.mp4" "lesson" --words "words.json" --audio-track 1
python -B scripts/pve.py render "lesson" --phone
```

Here, 1 means the second audio track (FFmpeg `0:a:1`). The zero-based choice is saved in `edit.json` with its stream index, timing, reason and levels. With no override, prefer one audible default, then the only audible track. Ambiguous choices stop planning. Check the actual language and speaker. Energy alone cannot distinguish narration from background noise. To switch tracks, replan and verify the word times.

A voice peak at or below -85 dBFS counts as silence. A silent track with external words can be planned with a warning. A silent retained voice stops render or edit before mixing, even if effects would make the file audible. Use `--allow-silent` only on a render or edit deliberately intended to lack narration. This produces a warning. The delivered stream is measured separately. See `checks.json` for track selection, retained peak, output peak and warnings.

Old projects retain their original file. Replan legacy model or aligned timings when the chosen stream or its starting offset invalidates the original timing basis. Restore a backup before using an older engine. Recheck unmarked number cards using [the numeric review rules](editing.md#cut-and-caption-decisions).

## Optional speech input

Use an isolated Python environment outside the skill, such as a Python 3.12 virtual environment. Activate it before running these commands. Model download requires network and local disk, but processing does not require a transcription API key. Honor offline and cost constraints. Reuse an existing CTranslate2 multilingual Whisper directory first. Never choose an English-only model for Persian.

```sh
python -m pip install -r requirements-asr.txt
python -c "from faster_whisper.utils import download_model; print(download_model('small', output_dir='../models/small'))"
python -B scripts/pve.py plan "../media/recording.mp4" "../media/project" --model "../models/small"
```

Use your own external model and project locations for these examples. Use the same model directory in both commands. Review names, digits, verbs and sentence endings. Smaller models can make serious errors in Persian. If recognition is unreliable, use a larger local multilingual model as appropriate or supply corrected word timestamps. No silent provider fallback. The host agent's own data handling and usage are separate.

## Optional local vision

For face-guided framing, subject effects or behind-subject titles, use an isolated Python 3.12 environment. Face detection and portrait matting use separate models. Base editing still works without these packages. Models and recordings stay outside the skill. No automatic download is performed.

```sh
python -m pip install -r requirements-vision.txt
```

Obtain only the components you need after checking [upstream terms](../THIRD_PARTY_NOTICES.md#optional-vision-components). Use these exact pinned ONNX weights. The program checks the SHA-256 digest before inference. No provider credentials are needed.

- [UltraFace RFB 320](https://raw.githubusercontent.com/Linzaer/Ultra-Light-Fast-Generic-Face-Detector-1MB/dffdddda9794a50607cba8f318507a28c1c27cab/models/onnx/version-RFB-320.onnx) as `face.onnx`, SHA-256 `34cd7e60aeff28744c657de7a3dc64e872d506741de66987f3426f2b79f88017`.
- [MODNet](https://huggingface.co/Xenova/modnet/resolve/fa2fa546052fba4c08921230a26cc69a333fca12/onnx/model.onnx) as `portrait.onnx`, SHA-256 `07c308cf0fc7e6e8b2065a12ed7fc07e1de8febb7dc7839d7b7f15dd66584df9`.

```sh
python -B scripts/pve.py plan "recording.mp4" "lesson" --words "words.json" --face-model "../models/face.onnx" --director suggest
python -B scripts/pve.py render "lesson" --portrait-model "../models/portrait.onnx" --preview 10 --width 540
```

Add the desired backdrop or subject treatment to the project before rendering. Omit the portrait model when no subject feature is used. See [events and alignment](editing.md) and [subject effects](subject.md). To validate one or both models, run the doctor with their paths. It verifies the file hashes and runs an in-memory test tensor. This checks execution without opening footage. It does not certify mask quality.

```sh
python -B scripts/pve.py doctor --face-model "../models/face.onnx" --portrait-model "../models/portrait.onnx"
```

## Diagnosis

- Missing browser/module: check PVE_CHROME and run npm ci with the shipped lockfile in this directory.
- Missing speech model: pass a model directory, not a model nickname. For a checked sentence transcript pass reviewed windows via --dialogue with --model.
- Wrong clip or sample: verify the source path, keep source unchanged and replan in a fresh directory.
- Invalid timing: check joins, adjacent spans, active event durations and manual corrections. Fix the root project file; rerender.
- Output too busy: restore breathing pauses, remove unhelpful cards, or use minimal. Check actual device cropping. Never present an incomplete render as a finished video.


## Local film regression

The repository includes an opt-in `tests/film.py` run from the repository root. Supply a short single-speaker portrait clip with the face high in frame and a reference clip. Use a JSON list of checked subtitle strings and a separate recipe. Each window is [start second, end second, first line index, exclusive last line index] using zero-based indices. Include a short backdrop at a valid word clear of other events. The fixture needs at least one unambiguous teaching cue elsewhere, and no cuts through a subtitle line. Use a new destination outside the repository. Example recipe for four lines with suitable speech at these times follows.

```json
{"windows":[[0,7.3,0,2],[7.3,14,2,4]],"motion":"lift",
 "events":[{"kind":"backdrop","anchor":"w1","title":"شروع","duration":1.5}]}
```

```sh
python -B tests/film.py --source "input.mp4" --reference "style.mp4" --dialogue "lines.json" --recipe "recipe.json" --model "../models/small" --models "../models" --dest "../tests-output/fresh-run"
```

This checks local alignment, framing, visual suggestions, masks, subtitle counts, full decoding, timing and source integrity. Inspect the exported imagery and listen to the voice separately. Keep media, private paths, test outputs and weights out of the repository.

## Motion and board regression

Run `python -B tests/motion.py --help` from the repository root. Supply a local portrait clip, a JSON array of checked words with text, start and end, a model path and a fresh destination. Pick a continuous single-speaker excerpt that lasts 6–18 seconds after the speed change. The optional group counts must cover all included words. This test creates a moving wide fixture with a vector board and accelerated speech. It requires the FFmpeg ASS filter. It checks pan range, movement between samples, visible skin-colored pixels on the chosen fixture and actual diagram pixels before and after the cue. Adapt the fixture-specific color checks to the source if needed. No user media or model files are part of the test suite.

```sh
python -B tests/motion.py --source "input.mp4" --words "words.json" --face-model "../models/face.onnx" --start 0 --end 10 --speed 1.25 --dest "../tests-output/motion"
```
