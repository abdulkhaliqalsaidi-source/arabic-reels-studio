# Skit JSON format

One JSON file describes the whole video. Here is the smallest working file:

```json
{
  "scene": "office",
  "cast": {
    "sam":  { "outfit": "casual" },
    "boss": { "outfit": "suit" }
  },
  "lines": [
    { "who": "sam",  "say": "Boss, I need a *raise.*" },
    { "who": "boss", "say": "Give me *three* reasons.", "face": "smug", "shot": "close" }
  ]
}
```

## Top level

| Field | Default | Meaning |
|---|---|---|
| `title` | file name | Shown in the log only |
| `scene` | `jail` | `jail` · `office` · `home` · `park` · `cafe` · `school` · `clinic` · `restaurant` · `plain` |
| `props` | `[]` | `"hole"` (a hole in the jail wall) |
| `sign` | - | Short text on a wall sign, e.g. `"NO WI-FI"` |
| `voice` | `free` | `free` · `elevenlabs` · `openrouter` · `files` · `none` (the `--voice` flag overrides it) |
| `handle` | - | `@name` watermark + end card ("Follow for part 2" / "تابع للجزء الثاني") |
| `endcard` | `true` | `false` = no end card even with a handle |
| `end_text` | auto | Custom end-card CTA text (defaults to `"تابع للجزء الثاني"` for Arabic skits, `"FOLLOW FOR PART 2"` otherwise) |
| `lang` | auto | Optional `"ar"` or `"en"` (auto-detected from lines for RTL captions & default Arabic voices) |
| `end_shot` | - | After the last line, cut to this shot (`wide` shows everyone's reaction) |
| `lead` | `0.25` | Seconds before the first line |
| `tail` | `1.1` | Seconds held after the last line |
| `caption_y` | `0.70` | Caption height (0 = top, 1 = bottom) |
| `caption_box` | `false` | `true` = sleek dark semi-transparent rounded pill behind captions |
| `karaoke` | `true` | Highlights the currently spoken word inside each caption chunk (`false` = static chunk) |
| `font` | auto | `"cairo"` (Arabic default) · `"tajawal"` · `"inter"` (Latin default) · or a custom `.ttf`/`.otf` path |
| `music` | - | `"comedy"` (built-in royalty-free bounce loop with auto-ducking) or path to a music file |

## Cast members

Each key in `cast` is a character name that you use in `lines[].who`. Characters are placed left to right in this order.

| Field | Default | Meaning |
|---|---|---|
| `outfit` | `casual` | `prisoner` · `police` · `suit` · `casual` · `doctor` · `chef` |
| `shirt`, `pants` | outfit colours | Any hex colour, e.g. `"#3fa34d"` |
| `head` | `#ffffff` | Head colour (e.g. `"#ffb547"` for an orange-head style) |
| `x` | auto | Position on stage, 0-1080 |
| `facing` | toward the centre | `1` looks right, `-1` looks left |
| `scale` | `1.3` | Character size |
| `face`, `pose` | `normal`, `idle` | Start face and pose |
| `prop` | - | Default handheld prop: `phone` · `coffee` · `paper` · `mic` |
| `voice` | defaults | Voice settings, see below |

### voice (inside a cast member)

```json
"voice": {
  "free": "en-US-GuyNeural", "rate": "+10%", "pitch": "+15Hz",
  "elevenlabs": "JBFqnCBsd6RMkjVDRZzb",
  "openrouter": "george",
  "cartoon": 1.1,
  "speed": 1.05
}
```

- **free:** an Edge voice name. English examples: `en-US-GuyNeural`, `en-US-ChristopherNeural`, `en-US-EricNeural`, `en-US-AnaNeural` (kid), `en-US-JennyNeural`, `en-GB-OliverNeural`. Arabic examples (used automatically when lines are in Arabic): `ar-SA-HamedNeural`, `ar-EG-ShakirNeural`, `ar-SA-ZariyahNeural`, `ar-EG-SalmaNeural`, `ar-AE-HamdanNeural`, `ar-JO-TaimNeural`. To list all of them, run `edge-tts --list-voices`. `rate` and `pitch` only apply to free voices.
- **elevenlabs:** a voice ID from the ElevenLabs Voice Library (copy the ID). The defaults are premade voices. If one is not in your account, pick any voice ID you have. You can set `"model"` (default `eleven_multilingual_v2`).
- **openrouter:** an ElevenLabs voice name on OpenRouter, e.g. `george`, `callum`, `charlie`. The model is `elevenlabs/eleven-v3`.
- **cartoon:** above 1 makes a squeakier cartoon voice (1.05-1.25 works well; 1 = off). It works with every provider.
- **speed:** above 1 is faster speech (keep it at 1.2 or below).

**`files` mode:** put your recordings next to the skit as `voices/line01.mp3`, `voices/line02.mp3` ... (one per line, in order; any format ffmpeg reads).

## Lines

| Field | Default | Meaning |
|---|---|---|
| `who` | required | The cast name who speaks |
| `say` | required | The spoken text shown in captions. Wrap ONE keyword in `*stars*` to colour it in the captions |
| `tts` | `say` | Optional alternate text sent to the voice engine only (great for Arabic diacritics/تشكيل so speech is pronounced accurately while captions stay clean) |
| `face` | the speaker's last face | `normal` · `happy` · `angry` · `shock` · `smug` · `sad` · `scared` · `think` |
| `pose` | `idle` | `idle` · `point` · `shrug` · `up` · `hips` · `facepalm` · `think` · `wave` (smoothly tweened) |
| `prop` | cast default | Handheld prop for this line (or `null` to clear): `phone` · `coffee` · `paper` · `mic` |
| `rate`, `pitch`, `speed` | cast default | Optional per-line voice emotion override (e.g. `"rate": "+14%"`, `"pitch": "+15Hz"`) |
| `shot` | `wide` | `wide` (everyone) · `medium` (waist up) · `close` (face) |
| `focus` | speaker | Point the camera at another cast member (e.g. a close-up on the listener) |
| `mark` | - | Above the speaker: `?` · `!` · `sweat` · `anger` · `sparkle` |
| `react` | - | Listeners while this line plays. Either one face for all: `"shock"`. Or per name: `{"max": "sad"}`, or `{"max": {"face": "shock", "pose": "up", "mark": "!"}}` |
| `sfx` | - | At the start of the line: `pop` · `whoosh` · `boom` · `vine_boom` · `boing` · `ding` · `drum` · `tick` · `scratch` · `cricket` · `laugh` (or a list) |
| `after_sfx` | - | Right after the line ends (string or list, e.g. `"laugh"` or `["drum", "laugh"]` on the punchline) |
| `shake` | `false` | Camera shake at the start of the line |
| `flash` | `false` | A quick white flash at the start of the line |
| `pause` | `0.2` | Seconds of silence after this line (raise it for comic timing) |

A soft whoosh is added automatically when the shot cuts into a medium or close shot. Faces and poses carry over: a listener keeps their last reaction until it changes.
