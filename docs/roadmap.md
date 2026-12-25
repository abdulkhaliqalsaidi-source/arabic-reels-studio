# Roadmap — allSkill Video Studio

> **Note:** The previous `docs/roadmap.md` was not present in the extracted workspace
> `c:\Users\abdo\Desktop\skill\arabic-reels-studio-main` (no `.git/` directory). This roadmap
> reflects the verified codebase state as of **2026-12-25**.

## Completed Locally (Verified with Local Tests & FFmpeg 9.0.2)

- **Scene-level skill adapters** (`allskill_core/scene_adapters.py`):
  - `stickman --scene-timeline` (per-line visuals, editable Arabic captions, separate voice WAVs, optional music/SFX, endcard).
  - `mony --scene-timeline` and `mapdocs --scene-timeline` (per-beat visuals, separate editable titles/captions, separate voice WAVs, endcard).
  - Legacy default renders and `--shared-timeline` preserved.
- **Multi-track timeline & export profiles** (`allskill_core/rendering.py`, `allskill_core/export_profiles.py`):
  - All 13 `CameraMove` values (`static`, `slow_push_in`, `pull_out`, `pan_left`, `pan_right`, `tilt_up`, `tilt_down`, `orbit`, `parallax`, `whip_pan`, `rack_focus`, `tracking_shot`, `dolly_zoom`).
  - All 11 `TransitionKind` values (`none`, `fade`, `cross_dissolve`, `match_cut`, `whip_transition`, `light_sweep`, `mask_reveal`, `parallax_transition`, `motion_blur`, `focus_transition`, `seamless_zoom`).
  - Logo layer anchoring (`TrackKind.LOGO` + `anchor` + `margin`), `fit_mode` (`contain`/`cover`), `rotation` & normalized `crop_*` keyframes, strict rejection of unknown effects/keyframes.
  - Layout-aware export profiles (`9:16`, `16:9`, `1:1`, `4:5`) that reposition backgrounds, logos, captions, headlines, CTAs, and side-by-side characters inside safe zones.
- **Shared Audio Engine** (`allskill_core/audio_engine.py`):
  - `VoiceProfile`, provider capability matrix, `LocalFileTTSProvider`, `EdgeTTSProvider` (real `WordBoundary` timestamps), `ElevenLabsTTSProvider` (`/with-timestamps` adapter), `OpenRouterTTSProvider` adapter.
  - Original procedural SFX/music + `MusicSfxRegistry` with explicit `source`/`license`/`commercial_allowed`.
  - Priority-aware `AudioMixer` with smooth attack/release ducking, voice overlap checking, onset sync measurement (`measure_sync_offset_ms`), EBU R128 loudness (`ebur128=peak=true`) & `loudnorm`.
- **Subtitle Engine** (`allskill_core/subtitles.py`):
  - SRT/WebVTT export and round-trip parse, optional VTT word-timestamp tags, balanced Arabic/Latin wrapping, safe-zone/CPS/overlap/heavy-diacritics checks, timeline track export.
- **Expanded QC, Contact Sheet & Targeted Repair** (`allskill_core/quality.py`, `allskill_core/repair.py`):
  - Dimensions, aspect ratio, FPS, duration, audio/video sync drift, loudness/true peak, noise floor/SNR.
  - Black/freeze screening explicitly marked `classification="heuristic_review"` with `expected_static_ranges` suppression for deliberate static shots.
  - Honest OCR backend detection (`tesseract` / `rapidocr_onnxruntime` / `easyocr`); skips with explicit `WARN` when unavailable.
  - Layout QC for text clipping, canvas bounds, text/logo overlaps, logo aspect ratio/resolution, missing scenes, and expected numbers in native text layers.
  - Labeled scene contact sheet PNG generator.
  - Structured repair suggestions & selective element re-render (`apply_targeted_repair`) logging re-rendered vs unchanged element IDs and re-running QC.
- **Visual Bible & Multi-Scene Ad Studio** (`allskill_core/visual_bible.py`, `ad-studio/engine/render.py`):
  - `VisualBible` continuity prompts (keeping Arabic text/prices/logos out of generated footage), validation, project consistency check, and `from_kids_stories_bible`.
  - `ad-studio --commercial` generating a 7-scene commercial (`hook`, `product`, `details`, `benefits`, `offer`, `cta`, `brand_end`) with native Arabic text and logo layers.
- **Providers, Reliability, Cache & Cost Reconciliation**:
  - Reference conditioning on Runway (`referenceImages`), Veo 3.1 (`image`, `lastFrame`, up to 3 `referenceImages` with 8s enforcement), and documented Kling Open Platform REST adapter (`kling.py`).
  - `RetryPolicy` / `RetryTransport`, `HealthTracker` circuit breaker, SHA-256 request fingerprinting/cache, opt-in controlled fallback list, SQLite schema migration, `reconcile_cost` / `cost_summary`, and Gemini director budget gate (`GenerationService.submit_storyboard`).
- **Preflight, Resumable Pipeline & Delivery Bundle**:
  - `preflight.py` (cross-field checks, asset decode checks, Visual Bible locks, unused files scan).
  - `pipeline.py` (resumable 9-stage `brief -> script -> visual_bible -> assets -> provider_jobs -> timeline -> qc -> export`).
  - `delivery.py` (video, optional multi-profile MP4s, thumbnail, contact sheet, SRT/VTT, editable `project.json`, `assets-manifest.json`, `qc-report.json`, `cost-report.json`, `delivery-manifest.json`).

## Remaining / Requires External Dependencies or Live Authorization

1. **Live paid API verification (not executed):**
   - Runway (`RUNWAYML_API_SECRET`), Vertex AI Veo & Gemini (`GOOGLE_CLOUD_PROJECT` + ADC), Kling (`KLING_API_KEY`), ElevenLabs (`ELEVENLABS_API_KEY`), and OpenRouter (`OPENROUTER_API_KEY`) require real credentials and explicit spend authorization.
2. **Real OCR verification on rendered frames:**
   - No OCR binary/package (`tesseract`, `rapidocr_onnxruntime`, or `easyocr`) is installed on this host. Installing Tesseract with Arabic (`ara`) traineddata or `rapidocr_onnxruntime` enables pixel-level Arabic text verification.
3. **True 3D / Depth-Aware Camera Moves:**
   - `dolly_zoom` and `parallax` operate on 2D layers (per-layer `depth` multiplier / FOV-like scale ramp). True 3D vertigo/parallax requires depth maps or separated foreground/midground/background plate layers.
4. **Full Frame-by-Frame Scene Animation Export:**
   - `--scene-timeline` currently captures one representative clean frame per line/beat for `stickman`/`mony`/`mapdocs` and applies shared timeline camera/transition motion so outputs are lightweight and editable. If full character lip-sync/coin-animation inside the editable timeline is required, render silent per-scene video segments (without captions/audio) into the scene-assets directory.
5. **Commercial Voice Licensing:**
   - `edge-tts` voices remain flagged `commercial_allowed=False` (`edge-tts-unverified`). Commercial publishing requires a verified paid license (e.g., paid ElevenLabs subscription or user-supplied recordings).
6. **Live Kids Stories Remotion Acceptance Suite:**
   - `kids-stories/tests/run_all_stages.py` requires Node/Remotion dependencies (`node_modules`) and was not re-run in this session.
7. **Git Repository Hygiene:**
   - This workspace copy has no `.git/` folder, so `git status` and `git diff --check` could not be executed here. Apply the changes carefully onto the tracked repository when ready to commit, staging only intended skill/core/schema/doc/test files (never generated media).
