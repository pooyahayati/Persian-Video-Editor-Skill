# Local setup

Run these commands from the installed skill directory, not the media project. Use a separate working directory for each film. If the skill folder is read-only, copy the complete skill to a writable working location first. Do not mix the three upstream projects' installation scripts.

The base path uses Python 3.11+, Node.js 22.12+ with npm, a local Chrome/Edge/Chromium, and FFmpeg 8+ with FFprobe, libx264, AAC, qtrle, silencedetect, loudnorm and sidechaincompress. Expose executables on PATH. Set PVE_CHROME to the absolute browser executable if discovery fails.

```sh
npm ci --ignore-scripts
python -B scripts/pve.py doctor
```

The included font is local. The renderer launches its own headless browser profile and works offline. Render-only usage and input via --words use Python's standard library. The output is 30 fps portrait. The width flag accepts 360, 540, 720 or 1080 pixels. Small frames speed preview work.

## Optional speech input

Use an isolated Python environment outside the skill, such as a Python 3.12 virtual environment. Activate it before running these commands. Model download requires network and local disk, but processing does not require a transcription API key. Honor offline and cost constraints. Reuse an existing CTranslate2 multilingual Whisper directory first. Never choose an English-only model for Persian.

```sh
python -m pip install -r requirements-asr.txt
python -c "from faster_whisper.utils import download_model; print(download_model('small', output_dir='D:/models/small'))"
python -B scripts/pve.py plan "D:/media/recording.mp4" "D:/media/project" --model "D:/models/small"
```

Substitute absolute paths outside the skill for these examples. Use the same model directory in both commands. Review names, digits, verbs and sentence endings. Smaller models can make serious errors in Persian. If recognition is unreliable, use a larger local multilingual model as appropriate or supply corrected word timestamps. No silent provider fallback. The host agent's own data handling and usage are separate.

## Diagnosis

- Missing browser/module: check PVE_CHROME and run npm ci with the shipped lockfile in this directory.
- Missing speech model: pass a model directory, not a model nickname. A transcript with only sentence timings is insufficient for real word highlighting.
- Wrong clip or sample: verify the source path, keep source unchanged and replan in a fresh directory.
- Invalid timing: check joins, adjacent spans, active event durations and manual corrections. Fix the root project file; rerender.
- Output too busy: restore breathing pauses, remove unhelpful cards, or use minimal. Check actual device cropping. Never present an incomplete render as a finished video.
