"""Procedural documentary soundtrack and map SFX (numpy only, 100% royalty-free)."""
import numpy as np

RATE = 44100


def _t(sec):
    return np.arange(int(RATE * sec), dtype=np.float32) / RATE


def whoosh():
    """Smooth cinematic camera fly-to whoosh."""
    t = _t(0.55)
    rng = np.random.default_rng(7)
    n = rng.standard_normal(len(t)).astype(np.float32)
    n = np.convolve(n, np.ones(36, dtype=np.float32) / 36, mode='same')
    env = np.sin(np.pi * t / t[-1]) ** 2
    sub = 0.25 * np.sin(2 * np.pi * (85 + 75 * np.sin(np.pi * t / t[-1])) * t) * env
    return (0.85 * n * env + sub).astype(np.float32)


def radar():
    """Subtle two-ping maritime / geopolitical sonar echo."""
    t = _t(0.95)
    s1 = (np.sin(2 * np.pi * 1180 * t) + 0.32 * np.sin(2 * np.pi * 2360 * t)) * np.exp(-t * 6.8)
    t2 = np.maximum(0.0, t - 0.27)
    m2 = (t >= 0.27).astype(np.float32)
    s2 = m2 * 0.42 * np.sin(2 * np.pi * 1180 * t2) * np.exp(-t2 * 5.8)
    env = (1.0 - np.exp(-t * 240))
    return (0.20 * (s1 + s2) * env).astype(np.float32)


def boom():
    """Deep cinematic sub-bass impact for key geopolitical facts."""
    t = _t(1.3)
    f = 95 * np.exp(-t * 3.8) + 34
    ph = 2 * np.pi * np.cumsum(f) / RATE
    env = np.exp(-t * 2.6) * (1.0 - np.exp(-t * 140))
    rng = np.random.default_rng(31)
    hit = rng.standard_normal(len(t)).astype(np.float32)
    hit = np.convolve(hit, np.ones(45, dtype=np.float32) / 45, mode='same') * np.exp(-t * 12) * 0.45
    return (0.52 * np.sin(ph) * env + hit).astype(np.float32)


def tick():
    """Crisp documentary clock / stat counter tick."""
    t = _t(0.035)
    return (0.22 * np.sin(2 * np.pi * 2100 * t) * np.exp(-t * 120)).astype(np.float32)


def typewriter():
    """Short 5-key mechanical typewriter burst for dates and locations."""
    out = np.zeros(int(RATE * 0.55), dtype=np.float32)
    rng = np.random.default_rng(17)
    for i in range(5):
        st = int(RATE * (i * 0.085 + rng.uniform(0, 0.015)))
        t = _t(0.028)
        k = (rng.standard_normal(len(t)).astype(np.float32) * 0.3 + np.sin(2 * np.pi * (1600 + i * 90) * t) * 0.2) * np.exp(-t * 140)
        out[st:st + len(k)] += k[:len(out) - st]
    return out * 0.35


def pop():
    t = _t(0.09)
    f = 820 * np.exp(-t * 28) + 240
    return (0.36 * np.sin(2 * np.pi * np.cumsum(f) / RATE) * np.exp(-t * 38)).astype(np.float32)


def sparkle():
    t = _t(0.95)
    s = sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * d)
            for f, a, d in ((1046.5, 0.8, 4.5), (1568, 0.6, 5.5), (2093, 0.35, 6.5)))
    return (0.14 * s).astype(np.float32)


SOUNDS = {
    'whoosh': whoosh, 'radar': radar, 'boom': boom, 'tick': tick,
    'typewriter': typewriter, 'pop': pop, 'sparkle': sparkle,
}


def get(name):
    fn = SOUNDS.get(name)
    return fn().astype(np.float32) if fn else None


MOODS = {
    # Deep modern investigative documentary pulse (Vox / Johnny Harris style)
    'documentary': {'bpm': 92, 'roots': (110.0, 87.31, 98.0, 82.41), 'pulse': True},
    'tension': {'bpm': 84, 'roots': (98.0, 92.50, 87.31, 82.41), 'pulse': True},
    'epic': {'bpm': 78, 'roots': (130.81, 98.0, 110.0, 87.31), 'pulse': False},
}


def music(sec, mood='documentary'):
    m = MOODS.get(mood, MOODS['documentary'])
    n = int(RATE * (sec + 2.0))
    out = np.zeros(n, dtype=np.float32)
    beat = 60.0 / m['bpm']
    bar = beat * 4
    tpos = 0.0
    bi = 0
    while tpos < sec + 1.0:
        root = m['roots'][bi % len(m['roots'])]
        t = _t(bar + 0.5)
        # Warm low cinematic pad (root + fifth + octave)
        pad = (0.45 * np.sin(2 * np.pi * root * t)
               + 0.25 * np.sin(2 * np.pi * root * 1.5 * t)
               + 0.14 * np.sin(2 * np.pi * root * 2.0 * t))
        env = np.minimum(1.0, t / 0.45) * np.exp(-np.maximum(0.0, t - bar + 0.4) * 3.0)
        seg = 0.095 * pad * env
        i0 = int(tpos * RATE)
        seg_fit = seg[:max(0, n - i0)]
        out[i0:i0 + len(seg_fit)] += seg_fit

        # Subtle investigative eighth-note muted bass/marimba pulse
        if m['pulse']:
            for step in range(8):
                ts = tpos + step * (beat / 2)
                if ts >= sec + 1.0:
                    break
                tp = _t(0.28)
                freq = root * (2.0 if step in (0, 3, 6) else 3.0 if step == 4 else 1.5)
                vol = 0.055 if step % 2 == 0 else 0.032
                pl = vol * (np.sin(2 * np.pi * freq * tp) + 0.25 * np.sin(2 * np.pi * freq * 2 * tp)) * np.exp(-tp * 14)
                j0 = int(ts * RATE)
                pl_fit = pl[:max(0, n - j0)]
                out[j0:j0 + len(pl_fit)] += pl_fit
        tpos += bar
        bi += 1
    out = out[:int(RATE * (sec + 0.6))]
    # Warm documentary low-pass + subtle analog limiting keeps voiceover crisp
    wk = np.hanning(11).astype(np.float32)
    wk /= wk.sum()
    out = np.convolve(out, wk, mode='same')
    return np.tanh(out * 1.15).astype(np.float32) * 0.92
