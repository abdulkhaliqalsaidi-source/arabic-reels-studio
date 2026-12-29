"""Sound effects and a calm music bed, all made from math (numpy).
No samples are used, so there are no copyright problems."""
import numpy as np

RATE = 44100


def _t(sec):
    return np.arange(int(RATE * sec)) / RATE


def coin():
    """A soft, realistic metallic coin clink (gentle harmonic shimmer, fast decay)."""
    t = _t(0.24)
    rng = np.random.default_rng(13)
    hit = rng.standard_normal(len(t)) * np.exp(-t * 140) * 0.12
    # Warm metallic overtones (not piercing high-pitched sine beeps)
    s = (0.75 * np.sin(2 * np.pi * 1568 * t)
         + 0.45 * np.sin(2 * np.pi * 2349 * t)
         + 0.22 * np.sin(2 * np.pi * 3520 * t)) * np.exp(-t * 22)
    t2 = np.maximum(0.0, t - 0.032)
    m2 = (t >= 0.032).astype(np.float32)
    s2 = m2 * (0.5 * np.sin(2 * np.pi * 2093 * t2) + 0.25 * np.sin(2 * np.pi * 3136 * t2)) * np.exp(-t2 * 26)
    return 0.13 * (s + s2) + hit


def cash():
    """A short cascade of coins."""
    out = np.zeros(int(RATE * 0.9))
    rng = np.random.default_rng(11)
    c = coin()
    for i in range(7):
        st = int(RATE * (i * 0.07 + rng.uniform(0, 0.03)))
        seg = c * rng.uniform(0.5, 1.0)
        out[st:st + len(seg)] += seg[:len(out) - st]
    return out


def whoosh():
    t = _t(0.42)
    rng = np.random.default_rng(7)
    n = np.convolve(rng.standard_normal(len(t)), np.hanning(25) / np.hanning(25).sum(), mode='same')
    env = np.sin(np.pi * t / t[-1]) ** 2
    sub = 0.20 * np.sin(2 * np.pi * np.cumsum(90 + 180 * env) / RATE)
    return np.tanh((1.15 * n + sub) * env).astype(np.float32)


def pop():
    t = _t(0.09)
    f = 900 * np.exp(-t * 30) + 250
    return 0.5 * np.sin(2 * np.pi * np.cumsum(f) / RATE) * np.exp(-t * 40)


def sparkle():
    t = _t(1.0)
    s = sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * d) for f, a, d in ((1568, 1, 5), (2093, .7, 6), (3136, .4, 7)))
    return 0.16 * s


def thunder():
    t = _t(2.2)
    rng = np.random.default_rng(3)
    n = rng.standard_normal(len(t))
    for k in (60, 120, 240):
        n = np.convolve(n, np.ones(k) / k, mode='same')
    env = np.exp(-t * 1.6) * (1 - np.exp(-t * 30))
    return 3.5 * n * env


def sad():
    """Two falling tones: the 'oh no' moment."""
    t = _t(0.9)
    f = 392 - 120 * t / t[-1]
    return 0.18 * np.sin(2 * np.pi * np.cumsum(f) / RATE) * np.exp(-t * 2.2)


def rise():
    t = _t(1.2)
    f = 220 + 500 * (t / t[-1]) ** 2
    return 0.10 * np.sin(2 * np.pi * np.cumsum(f) / RATE) * np.sin(np.pi * t / t[-1])


def tick():
    t = _t(0.03)
    return 0.3 * np.sin(2 * np.pi * 2200 * t) * np.exp(-t * 120)


def notify():
    """Modern two-tone bank / phone notification chime."""
    t = _t(0.55)
    s1 = np.sin(2 * np.pi * 880 * t) * np.exp(-t * 14)
    t2 = np.maximum(0.0, t - 0.11)
    m2 = (t >= 0.11).astype(np.float32)
    s2 = m2 * (np.sin(2 * np.pi * 1318.5 * t2) + 0.35 * np.sin(2 * np.pi * 2637 * t2)) * np.exp(-t2 * 9)
    return 0.22 * (s1 + s2)


def cashier():
    """Bright register ka-ching: short click + dual bell ring."""
    t = _t(0.85)
    rng = np.random.default_rng(19)
    click = rng.standard_normal(len(t)) * np.exp(-t * 95) * 0.18
    t2 = np.maximum(0.0, t - 0.08)
    m2 = (t >= 0.08).astype(np.float32)
    bell = m2 * (np.sin(2 * np.pi * 2093 * t2) + 0.6 * np.sin(2 * np.pi * 3136 * t2) + 0.35 * np.sin(2 * np.pi * 4186 * t2)) * np.exp(-t2 * 6.5)
    return 0.24 * bell + click


def clock():
    """Two-beat tension clock tick-tock."""
    out = np.zeros(int(RATE * 0.75))
    t1 = _t(0.04)
    out[:len(t1)] += 0.28 * np.sin(2 * np.pi * 2600 * t1) * np.exp(-t1 * 110)
    i2 = int(RATE * 0.36)
    out[i2:i2 + len(t1)] += 0.24 * np.sin(2 * np.pi * 1950 * t1) * np.exp(-t1 * 110)
    return out


SOUNDS = {'coin': coin, 'cash': cash, 'whoosh': whoosh, 'pop': pop, 'sparkle': sparkle,
          'thunder': thunder, 'sad': sad, 'rise': rise, 'tick': tick,
          'notify': notify, 'cashier': cashier, 'clock': clock}


def get(name):
    fn = SOUNDS.get(name)
    return fn().astype(np.float32) if fn else None


def rain(sec):
    rng = np.random.default_rng(21)
    n = rng.standard_normal(int(RATE * sec))
    n = n - np.convolve(n, np.ones(6) / 6, mode='same')  # hiss
    return (0.05 * n).astype(np.float32)


# ---------------------------------------------------------------- music bed
MOODS = {
    # chord roots (Hz) and the chord shape (semitones); slow, thoughtful
    'calm': {'bpm': 72, 'prog': [(220.0, (0, 3, 7, 10)), (174.6, (0, 4, 7, 11)), (130.8, (0, 4, 7, 11)), (196.0, (0, 4, 7, 10))]},
    'hopeful': {'bpm': 80, 'prog': [(130.8, (0, 4, 7, 11)), (196.0, (0, 4, 7, 9)), (220.0, (0, 3, 7, 10)), (174.6, (0, 4, 7, 11))]},
    'tense': {'bpm': 66, 'prog': [(146.8, (0, 3, 7)), (138.6, (0, 3, 7)), (130.8, (0, 3, 6)), (146.8, (0, 3, 7))]},
}


def _note(freq, sec, vol):
    t = _t(sec)
    s = np.sin(2 * np.pi * freq * t) + 0.35 * np.sin(2 * np.pi * 2 * freq * t) + 0.12 * np.sin(2 * np.pi * 3 * freq * t)
    return vol * s * np.exp(-t * 2.4) * (1 - np.exp(-t * 400))


def music(sec, mood='calm'):
    """A soft piano-like arpeggio over a warm pad, looping chords."""
    m = MOODS.get(mood, MOODS['calm'])
    out = np.zeros(int(RATE * (sec + 2)))
    beat = 60.0 / m['bpm']
    bar = beat * 4
    order = (0, 2, 1, 3, 2, 1, 3, 2)
    i = 0
    tpos = 0.0
    while tpos < sec:
        root, shape = m['prog'][i % len(m['prog'])]
        notes = [root * 2 ** (s / 12) for s in shape]
        # pad
        t = _t(bar + 0.6)
        pad = sum(np.sin(2 * np.pi * f / 2 * t) for f in notes[:3]) / 3
        pad *= 0.05 * np.minimum(1, t / 0.6) * np.minimum(1, (t[-1] - t) / 0.6)
        st = int(tpos * RATE)
        out[st:st + len(pad)] += pad[:len(out) - st]
        # arpeggio (eighth notes)
        for k, idx in enumerate(order):
            f = notes[idx % len(notes)] * (2 if k % 4 == 3 else 1)
            n = _note(f, 1.4, 0.06)
            s0 = int((tpos + k * beat / 2) * RATE)
            out[s0:s0 + len(n)] += n[:max(0, len(out) - s0)]
        tpos += bar
        i += 1
    out = out[:int(RATE * sec)]
    # Warm low-pass smoothing + gentle soft saturation so bed sits smoothly beneath Arabic narration
    wk = np.hanning(9).astype(np.float32)
    wk /= wk.sum()
    out = np.convolve(out, wk, mode='same')
    out = np.tanh(out * 1.12) * 0.90
    fade = min(len(out), int(RATE * 1.5))
    out[-fade:] *= np.linspace(1, 0, fade)
    return out.astype(np.float32)
