# Lesson JSON format

Here is the smallest working lesson:

```json
{ "method": "reverse_bay", "slot": 3 }
```

## All fields

| Field | Default | Meaning |
|---|---|---|
| `title` | file name | Shown in the log only |
| `method` | `reverse_bay` | `reverse_bay` (back in, nose-out) · `forward_bay` (drive in) · `parallel` (3-move parallel park) |
| `slot` | `3` | Bay lessons only: which empty bay in the top row, `0`-`6` from left to right |
| `target_x` | `600` | Parallel only: centre of the parking gap (400-600 keeps both parked cars on screen) |
| `car` | `#f4c430` | Your car colour (any hex) |
| `parked` | white/grey/black mix | List of colours for the parked cars |
| `seed` | `4` | Changes the order of the parked car colours |
| `speed` | `240` | Driving speed in px per second. Reversing uses 72% of this |
| `wrong` | - | The mistake demo. `{"mistake": "early"}` or `{"mistake": "late"}`. Optional: `"error"` (px off, bigger = clearer crash) and `"say"` (your own caption) |
| `tips` | built in | Your own wording per step. Keys: `intro`, `approach`, `turn`, `counter` (parallel only), `straighten` (bays only), `done`, `early`, `late`. Use `{dir}` for left/right and `{angle}` for the parallel angle |
| `voice` | `free` | `free` · `elevenlabs` · `openrouter` · `files` · `none` (the `--voice` flag overrides it) |
| `narrator` | defaults | Voice settings: `{"free": "en-US-GuyNeural", "rate": "+6%", "elevenlabs": "<voice id>", "openrouter": "george", "speed": 1.0}` |
| `handle` | - | `@name` watermark + end card ("Follow for more parking tips") |
| `endcard` | `true` | `false` hides the end card |

## What the engine does on its own

- **Path:** it plans the path from car physics (wheelbase 150 px, full lock 35°). The correct path is checked to touch no car or curb in every bay 0-6.
- **Mistake:** it drives the same lesson with the turn point shifted, and stops at the first real collision. Then it shows a red X, a buzzer and a rewind.
- **Red guide line:** it draws the line at the exact point where the car stops, at the mirror for bays and at the front car's rear bumper for parallel parking. So "stop when your mirror reaches the red line" is always true.
- **HUD:** the steering wheel turns with the real steering angle (full lock = 1.25 turns). The gear pill shows D, R or P, and a label shows "FULL LOCK LEFT / RIGHT".
- **Sounds:** reverse beeps while reversing, a tick when the wheel turns, a ding at the end.

## Voices

- **free voices that work well:** `en-US-GuyNeural`, `en-US-ChristopherNeural`, `en-US-EricNeural`, `en-US-JennyNeural`, `en-GB-OliverNeural`, `en-GB-HollieNeural`, `en-AU-NatashaNeural`. To list all of them, run `edge-tts --list-voices`.
- **elevenlabs:** copy a voice ID from your ElevenLabs Voice Library.
- **openrouter:** ElevenLabs v3 voice names such as `george`, `callum`, `charlie`.
- **files:** your recordings go in `voices/line01.mp3`, `line02.mp3` ... next to the lesson file, in the order the lines are spoken: intro, mistake (if on), each step, done.
