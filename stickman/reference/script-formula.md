# Script formula: a 10-15 second stickman skit

Short comedy skits that hold viewers all follow one shape. Write every script to it.

## The 4 beats

| Beat | Time | Job | Example |
|---|---|---|---|
| 1. Hook | 0-2 s | Conflict or a strange situation in the very first line. Never start with "Hi" or with set-up. | "You dug a *tunnel?* Why?!" |
| 2. Twist | 2-5 s | The answer is NOT what a normal person would say. | "The Wi-Fi is *better* outside." |
| 3. Push | 5-9 s | The other character pushes back, and the first one doubles down with something more absurd. | "That is not a *reason!*" / "Five bars, sir. *Five.*" |
| 4. Flip | 9-12 s | Punchline: the "sensible" character flips and joins the absurd logic. Or a reveal changes everything. | "What's the *password?*" |

The **flip** is the secret: the character who was "right" ends up agreeing with the silly one. Viewers replay it to catch it, and the replays push the video.

## Line rules

- 4-6 lines in total, and **8 words or fewer per line** (captions show 2-3 words at a time).
- One `*keyword*` per line: the word that carries the joke.
- Use plain, everyday words. Viewers from every country must get it in one listen.
- No set-up narration. The situation must be clear from the first line and the scene.
- End on the punchline. Do not add a line that explains the joke.

## 12 premise patterns (fill in your own setting)

1. **Wrong reason:** someone does a big thing for a tiny reason (escape for Wi-Fi, quits a job for a free sandwich).
2. **Too honest:** a job interview, a first date or a police question answered far too honestly.
3. **Literal mind:** an instruction taken literally ("Take a seat" → takes the chair home).
4. **Role swap:** the boss asks the employee for a raise; the guard asks the prisoner for advice.
5. **Bad math:** "The diet started at breakfast. It's 9 AM. Best two hours of my life."
6. **Same problem:** both sides find out they have the same silly problem ("So we're both broke?").
7. **Overreaction:** a huge reaction to something tiny (a phone at 1% battery = an emergency).
8. **Excuse tower:** each excuse is worse than the last.
9. **Expert fail:** a doctor, chef or teacher gives "expert" advice that is obviously wrong.
10. **Rule loophole:** following a rule in the most useless way possible.
11. **Time skip:** "Five minutes later..." shows the plan already failed (use `pause` before the line).
12. **Kid logic:** a kid's simple answer beats the adult's long argument.

## Settings that work

| Scene | Characters (outfit) | Easy premises |
|---|---|---|
| `jail` | police + prisoner | escape reasons, prison "reviews", release-day twists |
| `office` | suit + casual | raises, interviews, Monday excuses, meetings |
| `home` | casual + casual (parent/kid) | homework, chores, phone screen time |
| `park` | casual + casual (friends) | diets, gym, dating advice, money |
| `cafe` | casual + casual (friends/barista) | expensive coffee, Wi-Fi passwords, laptop freelancing |
| `school` | suit + casual (teacher/student) | homework excuses, exam logic, math fails |
| `clinic` | doctor + casual (doctor/patient) | screen time, bad sleep, diet excuses |
| `restaurant` | chef/suit + casual | bill splitting, fancy tiny portions, spicy food |
| `plain` | anything | quick reaction memes |

Extra outfits: `doctor`, `chef`. You can recolour any outfit with `shirt` / `pants`.

## Face and shot cheat-sheet

- **Hook line:** `wide`, the speaker is `angry` or `shock`, and the listener gets `react` with `sweat`.
- **Twist line:** `close`, the speaker is `smug` or `happy`.
- **Push lines:** `close` or `medium`, with `angry` / `think`, plus a `mark` (`anger`, `?`).
- **Flip line:** `close` + `shake` + `flash` + `sfx: boing`, then `end_shot: wide` and `after_sfx: drum`.

## Arabic script & pronunciation rules

When writing a skit in Arabic:
- **Keep one cohesive register:** use smooth White/Modern Standard Arabic (فصحى بيضاء سلسة) so every Arabic viewer understands it immediately, OR keep a single consistent dialect for all characters. Never mix two dialects in one line.
- **Always separate `"say"` and `"tts"`:** keep `"say"` clean without heavy harakat for crisp captions, and put fully diacritized Arabic (التشكيل الصحيح) in `"tts"` so the voice engine pronounces every word accurately (especially homographs like `ضِعْفُ` vs `ضَعْفُ`).
- **Avoid tricky TTS endings:** prefer clear phonetic endings over rare clusters before `ة` (e.g. `بِكُلِّ بُرود؟!` instead of `بِكُلِّ جُرْأَة؟!`). For pausal `ة` at the end of a question, you can also test `ه` in `"tts"` if a voice misreads `ة`.
- **Use per-line emotion:** bump `"rate": "+12%"` and `"pitch": "+12Hz"` on angry/excited lines, or slow down `"rate": "-6%"` on deadpan/shocked punchlines.
- **Pair cohesive Arabic voices:** e.g. `ar-SA-HamedNeural` + `ar-JO-TaimNeural` (or `ar-AE-HamdanNeural`, `ar-SA-ZariyahNeural`, `ar-AE-FatimaNeural`).

## Before you render, check

- [ ] The first line has conflict.
- [ ] The last line is the funniest, and nothing comes after it.
- [ ] Every line has 8 words or fewer, with one `*keyword*`.
- [ ] Total spoken words are about 25-35 (≈ 10-14 s).
- [ ] No real names, brands or copyrighted characters.
