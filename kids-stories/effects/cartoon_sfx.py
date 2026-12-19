"""Procedural child-friendly cartoon SFX generator (numpy only, zero external samples)."""
import numpy as np

RATE = 44100


def _t(sec):
    return np.arange(max(1, int(RATE * sec)), dtype=np.float32) / RATE


def jump():
    t = _t(0.24)
    f = 240.0 + 460.0 * (t / 0.24) ** 0.7
    env = np.maximum(0.0, np.sin(np.pi * t / t[-1])) ** 0.7
    return (0.28 * np.sin(2 * np.pi * np.cumsum(f) / RATE) * env).astype(np.float32)


def bounce():
    t = _t(0.32)
    f = 180.0 + 210.0 * np.abs(np.sin(2 * np.pi * 4.5 * t)) * np.exp(-t * 4.5)
    env = np.exp(-t * 7.5) * (1.0 - np.exp(-t * 140.0))
    return (0.30 * np.sin(2 * np.pi * np.cumsum(f) / RATE) * env).astype(np.float32)


def magic():
    t = _t(0.95)
    freqs = (783.99, 1046.5, 1318.5, 1567.98, 2093.0)
    out = np.zeros_like(t)
    for k, freq in enumerate(freqs):
        shift = np.maximum(0.0, t - k * 0.065)
        gate = (t >= k * 0.065).astype(np.float32)
        out += 0.14 * gate * np.sin(2 * np.pi * freq * shift) * np.exp(-shift * 4.2)
    return (0.55 * out).astype(np.float32)


def laugh():
    out = np.zeros(int(RATE * 0.65), dtype=np.float32)
    pitches = (440.0, 523.25, 587.33, 659.25)
    for i, f in enumerate(pitches):
        st = int(i * 0.13 * RATE)
        t = _t(0.11)
        giggle = 0.22 * np.sin(2 * np.pi * (f + 45.0 * np.sin(2 * np.pi * 16.0 * t)) * t) * np.sin(np.pi * t / t[-1])
        out[st:st + len(giggle)] += giggle[:len(out) - st]
    return out


def clap():
    out = np.zeros(int(RATE * 0.72), dtype=np.float32)
    rng = np.random.default_rng(19)
    for i in range(4):
        st = int(i * 0.15 * RATE)
        t = _t(0.09)
        n = rng.standard_normal(len(t)).astype(np.float32)
        n = np.convolve(n, np.ones(14, dtype=np.float32) / 14.0, mode='same')
        burst = 0.24 * n * np.exp(-t * 36.0)
        out[st:st + len(burst)] += burst[:len(out) - st]
    return out


def footsteps():
    out = np.zeros(int(RATE * 0.78), dtype=np.float32)
    for i in range(4):
        st = int(i * 0.18 * RATE)
        t = _t(0.065)
        thud = 0.18 * np.sin(2 * np.pi * (145.0 - 45.0 * t / 0.065) * t) * np.exp(-t * 35.0)
        out[st:st + len(thud)] += thud[:len(out) - st]
    return out


def book_open():
    t = _t(0.48)
    rng = np.random.default_rng(11)
    n = rng.standard_normal(len(t)).astype(np.float32)
    n = np.convolve(n, np.ones(30, dtype=np.float32) / 30.0, mode='same')
    env = np.maximum(0.0, np.sin(np.pi * t / t[-1])) ** 1.4
    chime = 0.10 * np.sin(2 * np.pi * 659.25 * t) * np.exp(-t * 6.0)
    return (0.28 * n * env + chime).astype(np.float32)


def pop():
    t = _t(0.09)
    f = 780.0 * np.exp(-t * 28.0) + 250.0
    return (0.30 * np.sin(2 * np.pi * np.cumsum(f) / RATE) * np.exp(-t * 38.0)).astype(np.float32)


def sparkle():
    t = _t(0.75)
    s = sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * d)
            for f, a, d in ((1046.5, 0.7, 4.5), (1568.0, 0.5, 5.5), (2093.0, 0.35, 6.5)))
    return (0.14 * s).astype(np.float32)


def whoosh():
    t = _t(0.42)
    rng = np.random.default_rng(5)
    n = rng.standard_normal(len(t)).astype(np.float32)
    n = np.convolve(n, np.ones(42, dtype=np.float32) / 42.0, mode='same')
    env = np.sin(np.pi * t / t[-1]) ** 2
    return (0.32 * n * env).astype(np.float32)


SOUNDS = {
    'jump': jump,
    'bounce': bounce,
    'magic': magic,
    'laugh': laugh,
    'clap': clap,
    'footsteps': footsteps,
    'book_open': book_open,
    'pop': pop,
    'sparkle': sparkle,
    'whoosh': whoosh,
}


def get(name):
    fn = SOUNDS.get(name)
    return fn().astype(np.float32) if fn else None
