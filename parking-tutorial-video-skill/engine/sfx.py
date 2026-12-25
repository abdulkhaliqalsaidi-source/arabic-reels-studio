"""Comedy sound effects made from math (numpy). No samples, no copyright issues."""
import numpy as np

RATE = 44100


def _t(sec):
    return np.arange(int(RATE * sec)) / RATE


def _env(n, attack=0.005, release=None):
    e = np.ones(n)
    a = max(1, int(RATE * attack))
    e[:a] = np.linspace(0, 1, a)
    if release:
        r = min(n, int(RATE * release))
        e[-r:] *= np.linspace(1, 0, r)
    return e


def pop():
    t = _t(0.09)
    f = 900 * np.exp(-t * 30) + 250
    return 0.6 * np.sin(2 * np.pi * np.cumsum(f) / RATE) * np.exp(-t * 40)


def whoosh():
    t = _t(0.38)
    rng = np.random.default_rng(7)
    n = rng.standard_normal(len(t))
    k = np.ones(18) / 18
    n = np.convolve(n, k, mode='same')
    return 0.9 * n * np.sin(np.pi * t / t[-1]) ** 2


def boom():
    t = _t(0.7)
    f = 120 * np.exp(-t * 6) + 42
    s = np.sin(2 * np.pi * np.cumsum(f) / RATE) * np.exp(-t * 5)
    rng = np.random.default_rng(3)
    s[:600] += rng.standard_normal(600) * np.linspace(0.6, 0, 600)
    return 0.9 * s


def boing():
    t = _t(0.55)
    f = 180 + 140 * t / t[-1] + 35 * np.sin(2 * np.pi * 14 * t)
    return 0.5 * np.sin(2 * np.pi * np.cumsum(f) / RATE) * np.exp(-t * 3.5) * _env(len(t))


def ding():
    t = _t(0.9)
    s = sum(a * np.sin(2 * np.pi * f * t) for f, a in ((1320, 1), (2640, 0.4), (3960, 0.2)))
    return 0.35 * s * np.exp(-t * 5) * _env(len(t))


def drum():
    """Ba-dum-tss: two low hits and a noisy cymbal."""
    out = np.zeros(int(RATE * 1.1))
    rng = np.random.default_rng(5)
    for start, f0 in ((0.0, 170), (0.18, 120)):
        t = _t(0.18)
        hit = np.sin(2 * np.pi * np.cumsum(f0 * np.exp(-t * 9) + 60) / RATE) * np.exp(-t * 18)
        i = int(start * RATE)
        out[i:i + len(hit)] += 0.8 * hit
    t = _t(0.7)
    cym = rng.standard_normal(len(t))
    cym = cym - np.convolve(cym, np.ones(4) / 4, mode='same')
    i = int(0.38 * RATE)
    out[i:i + len(t)] += 0.5 * cym * np.exp(-t * 5)
    return out


def tick():
    t = _t(0.03)
    return 0.4 * np.sin(2 * np.pi * 2200 * t) * np.exp(-t * 120)


SOUNDS = {'pop': pop, 'whoosh': whoosh, 'boom': boom, 'boing': boing, 'ding': ding, 'drum': drum, 'tick': tick}


def get(name):
    fn = SOUNDS.get(name)
    return fn().astype(np.float32) if fn else None


def buzz():
    """Wrong-answer buzzer."""
    t = _t(0.42)
    s = np.sign(np.sin(2 * np.pi * 110 * t)) * 0.35 + np.sign(np.sin(2 * np.pi * 116 * t)) * 0.35
    return 0.55 * s * _env(len(t), 0.005, 0.08)


def beep():
    """One reverse-sensor beep."""
    t = _t(0.11)
    return 0.3 * np.sin(2 * np.pi * 1180 * t) * _env(len(t), 0.004, 0.03)


def rewind():
    t = _t(0.7)
    f = 1400 - 1000 * t / t[-1]
    return 0.22 * np.sign(np.sin(2 * np.pi * np.cumsum(f) / RATE)) * _env(len(t), 0.01, 0.1)


SOUNDS.update({'buzz': buzz, 'beep': beep, 'rewind': rewind})
