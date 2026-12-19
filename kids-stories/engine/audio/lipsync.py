"""Progressive Arabic Lip-Sync & Expressive Cue Extractor (v1 + v2 + v3).

v1: Frame-level RMS loudness -> mouth openness (0.0..1.0)
v2: Arabic phoneme/diacritic mapping -> mouth visemes (closed, mid, wide, round, smile, dental)
v3: Word-level timeline alignment + stress emphasis -> brow lift, head nod, gesture peaks
"""
import re
import numpy as np

RATE = 44100

VISEME_MAP = {
    # Bilabial closures
    'ب': 'closed', 'م': 'closed',
    # Labiodental / interdental
    'ف': 'dental', 'ث': 'dental', 'ذ': 'dental', 'ظ': 'dental',
    # Rounded / emphatic
    'و': 'round', 'ؤ': 'round', '\u064F': 'round', 'ص': 'round', 'ض': 'round', 'ط': 'round', 'ق': 'round',
    # Wide open / guttural
    'ا': 'wide', 'أ': 'wide', 'إ': 'wide', 'آ': 'wide', 'ى': 'wide', '\u064E': 'wide',
    'ع': 'wide', 'ح': 'wide', 'ه': 'wide', 'خ': 'wide', 'غ': 'wide', 'ة': 'wide',
    # Smile / palatal / dental-alveolar
    'ي': 'smile', 'ئ': 'smile', '\u0650': 'smile', 'س': 'smile', 'ز': 'smile', 'ش': 'smile',
    'ت': 'smile', 'د': 'smile', 'ن': 'smile', 'ل': 'smile',
}


def _word_dominant_viseme(word):
    counts = {'closed': 0, 'dental': 0, 'round': 0, 'wide': 0, 'smile': 0, 'mid': 1}
    for ch in word:
        v = VISEME_MAP.get(ch)
        if v:
            # Give extra weight to explicit vowels & bilabials
            counts[v] += 2 if ch in ('و', 'ا', 'ي', '\u064E', '\u064F', '\u0650', 'ب', 'م') else 1
    return max(counts.items(), key=lambda kv: kv[1])[0]


def analyze_lipsync(text, pcm=None, scene_frames=120, speech_start_frame=12, speech_frames=None, fps=30):
    """Build synchronized v1/v2/v3 lip-sync frames & word cues for one scene."""
    words = [w for w in (text or '').split() if w.strip()]
    spf = RATE // fps

    if pcm is not None and len(pcm) > spf:
        n_speech = max(1, int(np.ceil(len(pcm) / spf)))
        rms = []
        for f in range(n_speech):
            seg = pcm[f * spf:(f + 1) * spf]
            r = float(np.sqrt(np.mean(seg ** 2))) if len(seg) else 0.0
            rms.append(r)
        peak = max(rms) or 1e-4
        norm_rms = [min(1.0, r / (peak * 0.68)) for r in rms]
    else:
        n_speech = max(1, int(speech_frames or max(30, scene_frames - speech_start_frame - 15)))
        # Clean synthetic cadence for unvoiced/mock timing preview so v1-v3 contracts remain testable
        t_arr = np.linspace(0, 1, n_speech)
        norm_rms = [float(abs(np.sin(np.pi * (t * max(2, len(words))))) * 0.78) for t in t_arr]

    # Map words across speech interval proportionally to character length
    weights = [max(2, len(re.sub(r'[\u064B-\u0652]', '', w))) for w in words] or [1]
    total_w = float(sum(weights))
    word_cues = []
    cur_f = speech_start_frame
    for idx, (w, wt) in enumerate(zip(words or [''], weights)):
        span = max(3, int(round((wt / total_w) * n_speech)))
        end_f = min(speech_start_frame + n_speech, cur_f + span) if idx < len(words) - 1 else (speech_start_frame + n_speech)
        clean_w = re.sub(r'[\u064B-\u0652.,،؛؟!]', '', w)
        is_exclaim = ('!' in w or '؟' in w or idx == len(words) - 1)
        word_cues.append({
            'word': w,
            'startFrame': cur_f,
            'endFrame': max(cur_f + 1, end_f),
            'viseme': _word_dominant_viseme(w),
            'emphasis': 0.9 if (is_exclaim or len(clean_w) >= 5) else 0.45,
        })
        cur_f = end_f

    # Per-frame combined track (v1 openness, v2 viseme, v3 emphasis)
    frames = []
    for f in range(scene_frames):
        rel = f - speech_start_frame
        if 0 <= rel < len(norm_rms):
            openness = round(norm_rms[rel], 3)
            # Determine viseme from word cue + intra-word syllable alternation
            cue = next((c for c in word_cues if c['startFrame'] <= f < c['endFrame']), None)
            if openness < 0.10:
                viseme = 'closed'
                emph = 0.0
            elif cue:
                # Cycle softly between closed/mid/target inside multi-syllable words for lively animation
                pos_in_word = f - cue['startFrame']
                viseme = 'mid' if pos_in_word % 5 == 4 else cue['viseme']
                emph = cue['emphasis'] if openness > 0.45 else round(cue['emphasis'] * 0.4, 2)
            else:
                viseme = 'mid'
                emph = 0.2
        else:
            openness = 0.0
            viseme = 'closed'
            emph = 0.0
        frames.append({'o': openness, 'v': viseme, 'e': round(emph, 2)})

    return {'mouthFrames': frames, 'wordCues': word_cues}
