# Testing Guide — allSkill

> **Note:** The previous `docs/testing.md` was not present in the extracted workspace
> `c:\Users\abdo\Desktop\skill\arabic-reels-studio-main`. Use the virtual environment at `.venv/`
> (created from `requirements-dev.txt`) so all dependencies including `imageio-ffmpeg` are available.

## Environment Setup

```powershell
& "C:\Program Files\python311\python.exe" -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

## Test Commands

```powershell
# Core + Studio extension tests
.\.venv\Scripts\python.exe -m unittest discover -s tests -v

# Individual skill engine suites
.\.venv\Scripts\python.exe -m unittest discover -s stickman/tests -v
.\.venv\Scripts\python.exe -m unittest discover -s mony/tests -v
.\.venv\Scripts\python.exe -m unittest discover -s mapdocs/tests -v
.\.venv\Scripts\python.exe -m unittest discover -s ad-studio/tests -v
```

## CLI Verification (Output Outside Repository)

Use a temporary directory under `$env:TEMP` and delete it afterward so no rendered MP4/PNG/WAV files pollute the repo:

```powershell
$tmp = Join-Path $env:TEMP "allskill-check"
.\.venv\Scripts\python.exe ad-studio/engine/render.py ad-studio/examples/dev-services-ad-ar.json --commercial --size square --scene-duration 0.6 --out "$tmp\ad-comm.mp4" --export-project "$tmp\ad-comm.json"
.\.venv\Scripts\python.exe stickman/engine/render.py stickman/examples/cafe-wifi-ar.json --voice none --fast --scene-timeline --out "$tmp\stickman.mp4" --export-project "$tmp\stickman.json"
.\.venv\Scripts\python.exe mony/engine/render.py mony/examples/emergency-fund-ar.json --voice none --fast --fps 10 --scene-timeline --out "$tmp\mony.mp4" --export-project "$tmp\mony.json"
.\.venv\Scripts\python.exe mapdocs/engine/render.py mapdocs/examples/bab-el-mandeb-ar.json --voice none --fast --fps 10 --scene-timeline --out "$tmp\mapdocs.mp4" --export-project "$tmp\mapdocs.json"
.\.venv\Scripts\python.exe allskill.py qc "$tmp\ad-comm.mp4" --expected-width 1080 --expected-height 1080 --run-ocr
```

## Important Distinctions

- **Offline / Local Integration Tests:** FFmpeg rendering, camera moves, transitions, export profile relayout, AudioMixer ducking/loudness/normalization/sync, SRT/VTT subtitles, QC layout/contact sheet, targeted repair, preflight, resumable pipeline, delivery bundles, and skill CLI smoke tests all run locally on real files.
- **FakeTransport Contract Tests:** Tests for Runway, Vertex AI Veo, Vertex AI Gemini, Kling, ElevenLabs, and OpenRouter verify HTTP payloads, headers, auth formatting, parsing, retries, cache deduplication, and budget gates without sending live network requests. They **do not** prove live or paid remote generation.
- **OCR:** No local OCR backend is installed on this host (`tesseract`, `rapidocr_onnxruntime`, `easyocr` absent), so OCR checks report `WARN` honestly instead of simulating OCR results.
