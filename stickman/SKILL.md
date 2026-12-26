---
name: stickman-comedy-skit-video
description: Makes short (10-15 second) vertical stickman comedy skit videos for TikTok, Reels and Shorts, made fully with code. It writes an original joke script, draws animated stickman characters and scenes with Python, and adds bold word-by-word captions, camera cuts and sound effects. It also adds a voice-over (free Microsoft Edge voices, ElevenLabs, OpenRouter or your own recordings) and renders a 1080x1920 MP4. Use it when someone wants a stickman or cartoon comedy short, a funny skit for a faceless comedy channel, or a "make me a funny two-character video" request.
---

# Stickman Comedy Skit Video

This skill turns one funny idea into a finished vertical video (1080x1920, 30 fps, 10-15 s). Everything is made with code:
- **Characters and scenes:** stickmen with expressive faces, outfits, smooth arm poses, handheld props (`phone`, `coffee`, `paper`, `mic`), and 9 scenes (`jail`, `office`, `home`, `park`, `cafe`, `school`, `clinic`, `restaurant`, `plain`), all drawn with Pillow.
- **Captions:** bold word-by-word captions with karaoke active-word highlight, optional pill backdrop, and full Arabic RTL support (`Cairo-Black` & `Tajawal-Black`).
- **Camera:** wide, medium and close cuts with smooth tweening, slow push-in, shakes and flashes.
- **Sound effects & music:** SFX and an optional built-in comedy background loop (`--music comedy`) made from math with auto-ducking, so there is no copyright problem.
- **Voice:** the only part that can come from outside.

Files in this skill:
- `engine/render.py`: the renderer (skit JSON → MP4 or a PNG still).
- `engine/draw.py`, `engine/voice.py`, `engine/sfx.py`: drawing, voice and sound code.
- `reference/script-formula.md`: how to write a 10-15 s skit that lands. **Read it before writing a script.**
- `reference/skit-format.md`: every JSON field (faces, poses, shots, marks, sfx, voices).
- `examples/*.json`: reusable working skit examples. `skits/*.json` contains additional user-ready stories and cached voice previews.
- `fonts/Inter-Black.otf`: the caption font for Latin text (SIL Open Font License, see `fonts/OFL.txt`).
- `fonts/Cairo-Black.ttf` & `fonts/Tajawal-Black.ttf`: Arabic RTL caption fonts (SIL Open Font License).

## Step 1: Ask first (one short message)

Ask these together, with numbered options, and wait for the answers:

1. **Idea:** "What's the joke or topic? Or should I give you 3 ideas?" Also ask about the setting: jail, office, home, park or plain.
2. **Voice-over.** Explain it in one line each, so the user understands the trade-off:
   - **A) Free:** Microsoft Edge neural voices. No key, no cost, good quality. Needs internet.
   - **B) ElevenLabs:** the most natural, emotional voices. Needs an ElevenLabs API key. ElevenLabs has a free plan with a monthly character limit, and a 12 s skit uses about 120-150 characters.
   - **C) OpenRouter:** ElevenLabs voices billed through an OpenRouter key.
   - **D) My own recordings:** the user records each line on their phone.
   - **E) No voice:** captions and sound effects only.
3. **Handle:** "Your @handle for the watermark and end card? (optional)"

If they pick B or C, tell them to set the key as an environment variable (`ELEVENLABS_API_KEY` or `OPENROUTER_API_KEY`) in their terminal. Never write the key into a file. If they paste it in chat, use it only for that command and remind them to keep it private.

## Step 2: Set up (once)

```bash
python3 --version          # needs 3.9+
pip install pillow numpy edge-tts arabic-reshaper python-bidi
ffmpeg -version            # if missing: install ffmpeg, or: pip install imageio-ffmpeg
```

Where it runs:
- **Claude Code, Cowork or a local terminal:** everything works.
- **Chat sandboxes** (Claude.ai code execution, ChatGPT): these often have no internet. Use voice E (none) or D (files), and render there. Or render locally.

## Step 3: Write the script

Follow `reference/script-formula.md`:
- 2-3 characters and 4-6 lines;
- each line has 8 words or fewer;
- the first line is the hook (conflict in the first 2 seconds);
- the last line is the twist punchline.

Show the script as a small table (who | line | face | shot) and ask "OK, or change something?". Make edits until they approve.

## Step 4: Build the skit JSON

Save it as `skits/<short-name>.json` in the user's folder. Start from the closest file in `examples/`. Use `reference/skit-format.md` for the fields. Rules that make it look professional:
- Mark one keyword per line with `*stars*` (it turns pink, teal or yellow in the captions).
- Alternate shots: start `wide`, then `close` on the reply, use `medium` for gestures, and end the punchline on `close` with `"shake": true`. Set `"end_shot": "wide"` so everyone's reaction shows.
- Give listeners a reaction with `react` (shock, sad, think) and a `mark` (`?`, `!`, `sweat`, `anger`, `sparkle`).
- Set `"after_sfx": "drum"` on the last line for a ba-dum-tss.

## Step 5: Check two stills, then render

`SKILL_DIR` is this skill's folder.

```bash
python3 SKILL_DIR/engine/render.py skits/NAME.json --voice VOICE --still 1.0 --out out/check-1.png
python3 SKILL_DIR/engine/render.py skits/NAME.json --voice VOICE --still 8.0 --out out/check-2.png
python3 SKILL_DIR/engine/render.py skits/NAME.json --voice VOICE --out out/NAME.mp4
```

Notes:
- `VOICE` is one of `free | elevenlabs | openrouter | files | none`.
- Look at the stills (faces, captions inside the frame) before the full render.
- `--fast` makes a 15 fps draft.
- `--music comedy` adds the built-in royalty-free comedy music loop with automatic speech ducking (or `--music song.mp3` for your own royalty-free track).
- `--workers N` controls parallel frame rendering (default auto multi-core).
- `--shared-timeline` optionally passes the rendered MP4 and its mixed audio through the shared allskill_core exporter for final output.
- Voices are cached in `skits/.voice-cache/`, so re-renders cost nothing.

## Step 6: Verify before you say "done"

```bash
ffprobe -v error -show_entries format=duration -of csv=p=0 out/NAME.mp4     # 10-15 s
ffmpeg -i out/NAME.mp4 -af volumedetect -f null - 2>&1 | grep max_volume       # about -1 dB, not -91 dB (silent)
```

Open one frame from the middle and check that the captions are readable and nothing is cut off. Then give the user:
- the file path;
- a TikTok caption with 3-5 hashtags;
- the tip: "Post it, then turn the punchline into Part 2".

## Common errors

| Error | Fix |
|---|---|
| `ffmpeg not found` | Install ffmpeg, or `pip install imageio-ffmpeg` |
| `Free voice needs: pip install edge-tts` | `pip install edge-tts` |
| `CERTIFICATE_VERIFY_FAILED` | Behind a proxy: `export SSL_CERT_FILE=/path/to/ca.pem` |
| `Voice API error 401` | Wrong or expired key: create a new key and set the env variable again |
| `Line speaker 'x' is not in cast` | The `who` name must match a key in `cast` |
| Captions too long | Keep each line at 8 words or fewer; split long lines in two |
| Video longer than 15 s | Fewer lines, shorter words, or `"speed": 1.1` in a cast member's `voice` |

## Rules

- Only original jokes and characters. No real people, brands, logos or other creators' characters.
- No copyrighted music. Add only music the user owns or that is royalty-free.
- When a real-sounding AI voice is used, suggest turning on the platform's "AI-generated content" label.
- Keys stay in environment variables. Never put them in skit files.
