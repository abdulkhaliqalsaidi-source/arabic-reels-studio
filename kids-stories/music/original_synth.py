"""Original procedural children's background music synthesizer (numpy only).

Contains 4 original mathematical compositions tailored for children's storytelling:
  - lullaby: Soft music-box arpeggios & warm pad (3-6 bedtime / calm scenes)
  - playful: Bouncy xylophone & cheerful storybook rhythm (everyday fun & sharing)
  - adventure: Curious light plucked strings & warm woodwind pulse (exploration)
  - magic: Shimmering celesta Lydian harmony (wonder & learning moments)

Provenance: 100% original waveform & chord math; zero third-party audio samples.
"""
import numpy as np

RATE = 44100


def _t(sec):
    return np.arange(max(1, int(RATE * sec)), dtype=np.float32) / RATE


def _bell_note(freq, dur, amp=0.14):
    t = _t(dur)
    env = np.exp(-t * 4.8) * (1.0 - np.exp(-t * 160.0))
    sig = (0.72 * np.sin(2 * np.pi * freq * t)
           + 0.20 * np.sin(2 * np.pi * freq * 2.0 * t) * np.exp(-t * 3.0)
           + 0.08 * np.sin(2 * np.pi * freq * 3.0 * t) * np.exp(-t * 6.0))
    return (amp * sig * env).astype(np.float32)


def _marimba_note(freq, dur=0.28, amp=0.18):
    t = _t(dur)
    env = np.exp(-t * 13.5) * (1.0 - np.exp(-t * 240.0))
    sig = (0.80 * np.sin(2 * np.pi * freq * t)
           + 0.20 * np.sin(2 * np.pi * freq * 4.0 * t) * np.exp(-t * 28.0))
    return (amp * sig * env).astype(np.float32)


def _warm_pad(freqs, dur, amp=0.055):
    t = _t(dur + 0.35)
    sig = np.zeros_like(t)
    for idx, f in enumerate(freqs):
        w = 1.0 / (idx + 1.1)
        sig += w * np.sin(2 * np.pi * f * t)
    env = np.minimum(1.0, t / 0.35) * np.exp(-np.maximum(0.0, t - dur + 0.25) * 4.5)
    return (amp * sig * env).astype(np.float32)


TRACK_SPECS = {
    'playful': {
        'bpm': 112,
        'chords': [
            (261.63, 329.63, 392.00, 523.25),  # C major
            (196.00, 246.94, 293.66, 392.00),  # G major
            (220.00, 261.63, 329.63, 440.00),  # A minor
            (174.61, 220.00, 261.63, 349.23),  # F major
        ],
        'pattern': [0, 2, 1, 3, 2, 1, 3, 2],
        'timbre': 'marimba',
    },
    'lullaby': {
        'bpm': 72,
        'chords': [
            (174.61, 220.00, 261.63, 329.63),  # Fmaj7
            (146.83, 220.00, 261.63, 349.23),  # Dm7
            (233.08, 293.66, 349.23, 440.00),  # Bbmaj7
            (196.00, 261.63, 329.63, 392.00),  # C/G
        ],
        'pattern': [0, 1, 2, 3, 2, 1],
        'timbre': 'bell',
    },
    'adventure': {
        'bpm': 104,
        'chords': [
            (293.66, 369.99, 440.00, 587.33),  # D major
            (220.00, 277.18, 329.63, 440.00),  # A major
            (246.94, 293.66, 369.99, 493.88),  # B minor
            (196.00, 246.94, 293.66, 392.00),  # G major
        ],
        'pattern': [0, 1, 2, 1, 3, 2, 3, 1],
        'timbre': 'marimba',
    },
    'magic': {
        'bpm': 86,
        'chords': [
            (174.61, 220.00, 261.63, 493.88),  # F Lydian
            (196.00, 246.94, 293.66, 440.00),  # G6
            (164.81, 196.00, 246.94, 392.00),  # Em7
            (220.00, 261.63, 329.63, 523.25),  # Am
        ],
        'pattern': [0, 2, 3, 1, 2, 3],
        'timbre': 'bell',
    },
}


def synthesize_music(sec, mood='playful'):
    spec = TRACK_SPECS.get(mood, TRACK_SPECS['playful'])
    n = max(1, int(RATE * (sec + 1.5)))
    out = np.zeros(n, dtype=np.float32)
    beat = 60.0 / spec['bpm']
    pat = spec['pattern']
    steps_per_bar = len(pat)
    bar_sec = beat * (4.0 if steps_per_bar == 8 else 3.0)
    step_sec = bar_sec / steps_per_bar

    tpos = 0.0
    bi = 0
    while tpos < sec + 0.5:
        chord = spec['chords'][bi % len(spec['chords'])]
        pad = _warm_pad(chord[:3], bar_sec, amp=0.048)
        i0 = int(tpos * RATE)
        seg = pad[:max(0, n - i0)]
        out[i0:i0 + len(seg)] += seg

        for s_idx, deg in enumerate(pat):
            ts = tpos + s_idx * step_sec
            if ts >= sec + 0.5:
                break
            freq = chord[deg % len(chord)]
            if spec['timbre'] == 'bell':
                note = _bell_note(freq * 1.5, min(1.2, step_sec * 1.8), amp=0.11)
            else:
                octave = 2.0 if s_idx % 4 == 2 else 1.0
                note = _marimba_note(freq * octave, dur=min(0.42, step_sec * 1.15), amp=0.13)
            si = int(ts * RATE)
            nseg = note[:max(0, n - si)]
            out[si:si + len(nseg)] += nseg

        tpos += bar_sec
        bi += 1

    # Soft master fade-in (0.4s) & fade-out
    fi = min(n, int(0.4 * RATE))
    out[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)
    fo = min(n, int(0.6 * RATE))
    out[n - fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)
    target_samples = max(1, int(RATE * sec))
    return out[:target_samples]
