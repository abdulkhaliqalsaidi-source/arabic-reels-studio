---
name: interactive-map-documentary-video
description: Makes short vertical (1080x1920 MP4) interactive map documentary videos in Vox / Johnny Harris / AJ+ style fully with code. Flies a smooth Mercator camera over real Natural Earth world borders, highlights countries with glow, draws animated maritime/trade routes, pulses radar city pins, counts up animated stat cards, adds Arabic RTL karaoke captions, documentary soundtracks with smooth auto-ducking, and voice-over (ElevenLabs, Edge Arabic, OpenRouter, or custom files). Use for geopolitics, trade chokepoints, history, geography, economy, and "make a map documentary reel".
---

# Interactive Map Documentary Video (`mapdocs`)

Creates vertical `1080x1920` map documentary Reels & Shorts 100% with code — zero copyright issues, offline Natural Earth 50m world borders, and full Arabic RTL + English support.

## Capabilities
- **Real World Map (`data/world.geojson`):** Natural Earth 50m country polygons with Web Mercator camera fly-to (`lon`, `lat`, `zoom`, continuous `drift`).
- **4 Documentary Themes (`theme`):** `dark_geo` (geopolitical dark navy with glowing highlights), `vox` (editorial light cream & blue), `vintage` (historical parchment), and `satellite` (offline Public-Domain NASA Blue Marble Next Generation Earth imagery warped to Web Mercator with translucent borders & glowing country tints).
- **Interactive Map Overlays:** Country highlights with glow, animated trade/shipping routes with moving beacon arrowheads, pulsing radar pins with Arabic/English labels, distance measurement brackets, and animated count-up stat cards.
- **Audio & Voice:** Procedural documentary soundtracks (`documentary`, `tension`, `epic`) with smooth auto-ducking, documentary SFX (`whoosh`, `radar`, `boom`, `typewriter`, `tick`, `sparkle`), Arabic TTS cleaner (`clean_arabic_tts`), ElevenLabs `george`/`charlie` presets, and fast `--audio-only` preview.
- **Brand & Delivery:** `brand.json` defaults, pro documentary End Card, multi-core `--workers`, `--pack`, and post-render `verify_video`.
- **Shared Timeline:** optional `--shared-timeline` finalization imports the map documentary's rendered frames and original mixed audio into allskill_core for standardized MP4 export and QC.

## Workflow
1. Pick a documentary topic + visual theme (`dark_geo`, `vox`, `vintage`, or `satellite`) and confirm beat plan (5–6 beats, 25–45 s).
2. Write JSON following `reference/doc-format.md`. Keep `say` and all screen text clean and readable; put the fully diacritized spoken narration in `tts`.
3. Verify layout stills & fast audio preview:
   ```bash
   python engine/render.py examples/my-doc.json --still 2.0 --out check1.png
   python engine/render.py examples/my-doc.json --voice elevenlabs --audio-only
   ```
4. Render full video:
   ```bash
   python engine/render.py examples/my-doc.json --pack --voice elevenlabs
   # Optional shared-timeline finalization (keeps the MapDocs renderer and its mixed audio):
   python engine/render.py examples/my-doc.json --pack --voice none --shared-timeline
   ```
