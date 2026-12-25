# Scene prompts

## Beat timings by length

| Length | Hook | Problem / tension | Product + mechanism | Proof / transformation | CTA |
|---|---|---|---|---|---|
| 15 s | 0-2 | 2-6 | 6-11 | (merged) | 11-15 |
| 30 s | 0-3 | 3-10 | 10-20 | 20-26 | 26-30 |
| 45 s | 0-3 | 3-14 | 14-28 | 28-40 | 40-45 |
| 60 s | 0-3 | 3-18 | 18-36 | 36-53 | 53-60 |

These are starting points. Adjust them to the chosen framework, keep the total exact, and never overlap timestamps.

## Image prompt (the key frame of a scene)
```
[STYLE LINE]
Scene [n] – [scene name], 9:16 vertical.
Characters: [NAME] – [identity sentence]. (+ other characters)
Action & expression: [exactly what they do, the emotion on the face, the gesture].
Setting: [location, 3-4 props, time of day].
Composition: [shot size: wide/medium/close-up], [camera angle], [where the character sits in frame], space at the top for on-screen text.
Lighting & mood: [light direction, mood colour].
Product: [only if in scene + product lock line].
No text, no logos, no watermark.
```

## Video prompt (image-to-video, or text-to-video)
```
[STYLE LINE] Keep the exact character design, line style, colours and product from the reference image; do not redraw faces.
Duration: [x] s. Camera: [move from camera-moves.md].
0-[a]s: [action 1, expression].
[a]-[b]s: [action 2].
[b]-[x]s: [action 3 / end pose for the cut].
Motion: smooth, readable, [snappy / gentle] timing; secondary motion on hair and clothes.
Sound (if the tool makes sound): [SFX only / no music / dialogue line in quotes].
```

**Tips:**
- One main action per 3-5 seconds. AI video breaks when you cram it.
- End each clip on a clear pose, so cuts and match-cuts are easy.
- Dialogue: keep lines under 8 words per shot and give the mouth a clear window.

## Negative prompt (when the tool supports one)
`photorealistic, 3D render, CGI, realistic skin texture, extra fingers, deformed hands, distorted face, inconsistent outfit, changing hair colour, text, watermark, logo, blurry, low quality, glitch`

## Multi-shot generation block (for tools that take one long prompt)
```
[STYLE LINE]
Characters in this generation: [NAME – identity], [NAME – identity].
SHOT 1 (0-4s): [camera] – [action] – [expression]. TRANSITION: [cut / match cut / whip pan].
SHOT 2 (4-8s): …
SHOT 3 (8-12s): …
SOUND: [SFX list], [music: none / soft], [dialogue lines with speaker names].
```
