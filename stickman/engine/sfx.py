"""Comedy sound effects made from math (numpy) + bundled CC0/generated WAV SFX. No copyright issues."""
import os
import wave
import numpy as np

RATE = 44100
SFX_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets', 'sfx')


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
    n = np.convolve(rng.standard_normal(len(t)), np.hanning(19) / np.hanning(19).sum(), mode='same')
    env = np.sin(np.pi * t / t[-1]) ** 2
    sub = 0.22 * np.sin(2 * np.pi * np.cumsum(110 + 210 * env) / RATE)
    return np.tanh((0.9 * n + sub) * env).astype(np.float32)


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


def vine_boom():
    """Iconic deep viral comedy bass thud."""
    t = _t(1.1)
    f = 95 * np.exp(-t * 4.5) + 34
    sub = np.sin(2 * np.pi * np.cumsum(f) / RATE) * np.exp(-t * 3.2)
    punch = np.sin(2 * np.pi * 160 * t) * np.exp(-t * 28) * 0.55
    rng = np.random.default_rng(13)
    hit = np.zeros_like(t)
    hit[:900] = rng.standard_normal(900) * np.linspace(0.45, 0, 900)
    sig = np.tanh((sub + punch + hit) * 1.45)
    return 0.95 * sig * _env(len(t), attack=0.002, release=0.25)


def scratch():
    """Record scratch for sudden comic stop/twist."""
    t = _t(0.32)
    f = 420 + 950 * np.sin(2 * np.pi * 9.5 * t) * np.exp(-t * 3.0)
    tone = np.sin(2 * np.pi * np.cumsum(np.maximum(80, f)) / RATE)
    rng = np.random.default_rng(29)
    grit = rng.standard_normal(len(t)) * 0.25
    return 0.55 * (tone * 0.75 + grit) * _env(len(t), attack=0.005, release=0.06)


def cricket():
    """Awkward silence cricket chirps."""
    out = np.zeros(int(RATE * 1.15), dtype=np.float32)
    for start in (0.05, 0.42, 0.78):
        t = _t(0.24)
        mod = 0.5 + 0.5 * np.sin(2 * np.pi * 38 * t)
        chirp = np.sin(2 * np.pi * 4350 * t) * mod * _env(len(t), attack=0.02, release=0.04)
        i = int(start * RATE)
        out[i:i + len(chirp)] += (0.28 * chirp).astype(np.float32)
    return out


def _load_wav(name):
    path = os.path.join(SFX_DIR, name)
    if not os.path.exists(path):
        return None
    with wave.open(path, 'rb') as wf:
        frames = wf.readframes(wf.getnframes())
        arr = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
        if wf.getnchannels() > 1:
            arr = arr.reshape(-1, wf.getnchannels()).mean(axis=1)
        return arr


def laugh():
    """Natural comedy laugh track from assets/sfx/laugh.wav."""
    wav = _load_wav('laugh.wav')
    return wav if wav is not None else drum()


def comedy_bed(duration):
    """Light, bouncy royalty-free comedy pizzicato + bass loop generated with math."""
    n = int(RATE * max(1.0, duration))
    beat = 0.46  # ~130 BPM upbeat comedy bounce
    loop_beats = 8
    loop_n = int(RATE * beat * loop_beats)
    loop = np.zeros(loop_n, dtype=np.float32)

    def pluck(buf, start_sec, freq, dur=0.22, amp=0.35, bright=0.35):
        t = _t(dur)
        sig = (np.sin(2 * np.pi * freq * t)
               + bright * np.sin(2 * np.pi * freq * 2 * t)
               + bright * 0.4 * np.sin(2 * np.pi * freq * 3 * t))
        sig *= np.exp(-t * 14) * _env(len(t), attack=0.004, release=0.03)
        i = int(start_sec * RATE)
        j = min(len(buf), i + len(sig))
        if j > i:
            buf[i:j] += (amp * sig[:j - i]).astype(np.float32)

    # Bouncy upright-style bass (C3, G2, A2, G2, F2, G2, C3, G2)
    bass = [130.81, 98.00, 110.00, 98.00, 87.31, 98.00, 130.81, 98.00]
    for b, f in enumerate(bass):
        pluck(loop, b * beat, f, dur=0.30, amp=0.45, bright=0.18)

    # Playful pizzicato melody on off-beats and beats
    mel = [
        (0.0, 523.25), (0.5, 659.25), (1.0, 783.99), (1.5, 659.25),
        (2.0, 440.00), (2.5, 523.25), (3.0, 587.33), (3.5, 493.88),
        (4.0, 349.23), (4.5, 440.00), (5.0, 523.25), (5.5, 587.33),
        (6.0, 659.25), (6.5, 523.25), (7.0, 587.33), (7.5, 392.00),
    ]
    for b, f in mel:
        pluck(loop, b * beat, f, dur=0.18, amp=0.26, bright=0.30)

    # Subtle soft brush click on off-beats
    rng = np.random.default_rng(19)
    for b in range(loop_beats):
        t = _t(0.035)
        hat = rng.standard_normal(len(t)) * np.exp(-t * 95) * 0.06
        i = int((b + 0.5) * beat * RATE)
        j = min(loop_n, i + len(hat))
        if j > i:
            loop[i:j] += hat[:j - i].astype(np.float32)

    reps = int(np.ceil(n / loop_n))
    out = np.tile(loop, reps)[:n]
    # Warm low-pass smoothing + gentle soft limiter so the bed stays crisp and playful
    k = np.hanning(11).astype(np.float32)
    k /= k.sum()
    out = np.convolve(out, k, mode='same')
    out = np.tanh(out * 1.10)
    peak = float(np.max(np.abs(out))) or 1.0
    return (out / peak * 0.75).astype(np.float32)


SOUNDS = {
    'pop': pop,
    'whoosh': whoosh,
    'boom': boom,
    'vine_boom': vine_boom,
    'boing': boing,
    'ding': ding,
    'drum': drum,
    'tick': tick,
    'scratch': scratch,
    'cricket': cricket,
    'laugh': laugh,
}


def get(name):
    fn = SOUNDS.get(name)
    return fn().astype(np.float32) if fn else None
