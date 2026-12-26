---
name: money-mindset-stickman-video
description: Makes short vertical "money mindset" stickman videos for TikTok, Reels and Shorts, made fully with code. Two white stickmen on a dark stage with spotlights live through the same money choice over time (YEAR 1, YEAR 5, YEAR 20): one spends, one saves or "plants" money, and the world changes on screen (a coin tree grows, a jar fills, debt bags and bills pile up, a rain storm, gold bars, a hammock). It writes the story, animates it with Python (Pillow + numpy), adds music and sound effects made from math, optional voice-over (free Edge voices, ElevenLabs, OpenRouter or your own recordings) and renders a 1080x1920 MP4. Use it for faceless finance channels, saving vs spending comparisons, "same pay, X vs Y" videos, money habits, compound growth metaphors and "make a stickman money video".
---

# Money Mindset Stickman Video

Made by Habibullah · warmupacc.com. One idea, told with pictures instead of numbers: **the same paycheck, two different choices, and what each one becomes over the years.** Everything is drawn and animated with code, so you own the result and never pay for stock footage or music.

What the engine does:
- **3 stages:** `street` (lamp post, party lights, moon), `houses` (two cut-away houses side by side, for "SAME PAY. X VS Y"), `plain` (one spotlight, one person).
- **Characters:** white stickmen with 13 poses (stand, give, toss, dance, walk, plant, tend, sad, cheer, think, phone, beg, carry…), gray party crowd, smooth pose blending.
- **Props that grow between beats:** coin tree (sprout → big tree with coins), coin pile, gold bars, jar, debt bag, bills, shopping bags, TV, car, hammock, phone.
- **Money moves on screen:** payday coins fall into hands, saved coins arc into the pot / jar / pile, spent coins fly up and vanish, a grown tree drops coins (passive income).
- **Text:** a tag chip, a big two-line title with coloured words (`*red*`, `^gold^`, `_green_`, `~blue~`), a YEAR label, a quote line, optional captions and your @handle — with full Arabic RTL support (`Cairo-Black` & `Tajawal-Black`, automatic Arabic shaping/RTL, and Arabic prop labels `ديون` / `فواتير`).
- **Sound:** a calm / hopeful / tense music bed, coin clinks, pops, whoosh, rain, thunder, sparkle, all generated from math (no copyright problems).

Files:
- `engine/render.py`: story JSON → MP4 or one PNG still. `engine/draw.py`: the stage, lights, people and props. `engine/sfx.py`: music and sound. `engine/voice.py`: voice-over providers.
- `reference/story-format.md`: every JSON field. **Read it before writing a story.**
- `reference/idea-bank.md`: the story formula, 30 comparison ideas, hooks, titles and the honesty rules.
- `examples/`: `plant-vs-spend.json` (street, 22 s), `plant-vs-spend-ar.json` (street, Arabic RTL), `upgrades-vs-savings.json` (houses, 18 s), `pay-yourself-first.json` (plain, one person, with voice lines).
- `fonts/`: Inter (SIL Open Font License, `OFL.txt`), DejaVu Sans Mono (`DejaVu-LICENSE.txt`), and Arabic RTL fonts `Cairo-Black.ttf` & `Tajawal-Black.ttf` (SIL Open Font License).

## Step 1: Ask first (one short message)
1. **Idea:** "What money habit or choice? Or should I give you 5 ideas?" (use `reference/idea-bank.md`).
2. **Template:** A) the growth story on the street (spend vs plant), B) "SAME PAY. X VS Y" in two houses, C) one person under a spotlight (a rule or a habit).
3. **Voice:** A) none (music + text, the classic silent style), B) free Edge voices (no key), C) ElevenLabs (key), D) OpenRouter (key), E) my own recordings.
4. **Handle** for the small watermark (optional).

Keys are read only from environment variables (`ELEVENLABS_API_KEY`, `OPENROUTER_API_KEY`). Never write a key into a file.

## Step 2: Set up (once)
```bash
pip install pillow numpy          # + edge-tts for the free voice; + arabic-reshaper python-bidi for Arabic
ffmpeg -version                   # or: pip install imageio-ffmpeg
```
Works in Claude Code, Cowork and any local terminal. Chat sandboxes without internet can render with voice "none".

## Step 3: Write the story (follow `reference/idea-bank.md`)
- 5-6 beats, 3-4.5 s each, 16-24 s in total.
- Beat 1 = the hook: the same starting point ("PAYDAY", "MONTH 1") + a short quote or a title.
- Middle beats = time jumps (YEAR 1 → 3 → 5 → 10 → 20). Change only 1-2 things per beat so viewers can follow.
- One low moment for the spender (storm, bills, debt bag, sad pose) and one quiet win for the saver.
- Last beat = the payoff + the moral in 2 short lines.
Show the plan as a table (beat | label | left | right | text) and wait for "OK".

## Step 4: Build the JSON and preview
Copy the closest example and edit it (`reference/story-format.md`). Check stills before the full render:
```bash
python3 engine/render.py my-story.json --still 2      # PNG of second 2
python3 engine/render.py my-story.json --still 18
```
Look for overlaps (text over the tree, props over walls) and fix positions with `"at"`.

## Step 5: Render
```bash
python3 engine/render.py my-story.json                 # 1080x1920 MP4 (auto multi-core workers + audio verify)
python3 engine/render.py my-story.json --pack          # outputs to out/<name>/video.mp4
python3 engine/render.py my-story.json --fast          # 540x960 quick preview
python3 engine/render.py my-story.json --voice free    # add the free voice to the "say"/"tts" lines
python3 engine/render.py my-story.json --workers 4     # override parallel worker count (1 = single process)
python3 engine/render.py my-story.json --shared-timeline # optional shared timeline finalization
```
A 20 s video takes about 1-2 minutes on a normal laptop.

## Step 6: Hand over
Give the MP4 path, a caption with 3-5 hashtags, and 3 hook ideas for the next video in the series.

## Rules
- **Not financial advice.** Show habits and choices (saving first, avoiding debt, waiting before buying). No promised returns, no "this stock / coin will make you rich", no exact interest numbers unless the user gives a real, checked source.
- Keep it fair: the spender is not a villain, just a person with a different choice. No mocking of poor people.
- Original only: don't copy another channel's characters, logo, watermark, exact scenes or titles. Use your own handle.
- Mark realistic AI voice as AI if the platform asks.
