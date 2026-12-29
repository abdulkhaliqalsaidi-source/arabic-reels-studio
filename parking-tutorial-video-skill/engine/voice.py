"""Voice-over for Parking Tutorial Studio (delegates shared transport to allskill_core.voice_compat).

Providers:
  free        Microsoft Edge neural voices via `edge-tts`. No key, no cost.
  elevenlabs  ElevenLabs API (`eleven_multilingual_v2`). Needs ELEVENLABS_API_KEY.
  openrouter  ElevenLabs voices through OpenRouter. Needs OPENROUTER_API_KEY.
  files       Your own recordings: voices/line01.mp3, line02.mp3 ... next to the lesson JSON.
  none        No voice: captions + sound effects only.
"""
import os
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from allskill_core import voice_compat as _vc  # noqa: E402
from allskill_core.audio_engine import clean_arabic_tts as _shared_clean_arabic_tts  # noqa: E402

RATE = _vc.RATE

DEFAULTS = {
    'free': ['en-US-GuyNeural', 'en-US-ChristopherNeural', 'en-US-AnaNeural', 'en-US-JennyNeural'],
    'elevenlabs': ['JBFqnCBsd6RMkjVDRZzb', 'IKne3meq5aSn9XLyUdCD', 'pNInz6obpgDQGcFmaJgB', 'EXAVITQu4vr4xnSDxMaL'],
    'openrouter': ['george', 'callum', 'charlie', 'george'],
}

DEFAULTS_AR = {
    'free': ['ar-SA-HamedNeural', 'ar-YE-SalehNeural', 'ar-AE-HamdanNeural',
             'ar-JO-TaimNeural', 'ar-EG-ShakirNeural', 'ar-SA-ZariyahNeural', 'ar-AE-FatimaNeural'],
    'elevenlabs': ['JBFqnCBsd6RMkjVDRZzb', 'IKne3meq5aSn9XLyUdCD', 'pNInz6obpgDQGcFmaJgB', 'EXAVITQu4vr4xnSDxMaL'],
    'openrouter': ['george', 'callum', 'charlie', 'george'],
}

VOICE_PRESETS = {
    k: v for k, v in _vc.SHARED_VOICE_PRESETS.items()
    if k not in ('laith', 'brian', 'daniel', 'bill')
}

_PARKING_PRON_MAP = {
    'باركنج': 'موقف',
    'دركسون': 'مقود',
}


def clean_arabic_tts(text):
    """Normalize Arabic loanwords and parking terms via shared core cleaner."""
    return _shared_clean_arabic_tts(text, custom_map=_PARKING_PRON_MAP)


def resolve_voice_id(vid, pool, slot):
    return _vc.resolve_voice_id(vid, pool, slot, presets=VOICE_PRESETS)


def ffmpeg_bin():
    return _vc.ffmpeg_bin()


def _post(url, headers, body):
    return _vc.post_json_with_retry(url, headers, body)


def _prepare_ar_if_needed(text):
    return _vc.prepare_ar_text(text, custom_map=_PARKING_PRON_MAP, fallback_cleaner=clean_arabic_tts)


def _free(text, v, out):
    return _vc.synthesize_free_edge(text, v, out, custom_map=_PARKING_PRON_MAP, fallback_cleaner=clean_arabic_tts)


def _elevenlabs(text, v, out):
    return _vc.synthesize_elevenlabs_file(text, v, out, custom_map=_PARKING_PRON_MAP, fallback_cleaner=clean_arabic_tts)


def _openrouter(text, v, out):
    return _vc.synthesize_openrouter_file(text, v, out, custom_map=_PARKING_PRON_MAP, fallback_cleaner=clean_arabic_tts)


PROVIDERS = {'free': _free, 'elevenlabs': _elevenlabs, 'openrouter': _openrouter}


def voice_for(provider, member, slot=0, lang='ar'):
    """Resolve narrator voice id and options with Arabic-first defaults."""
    cfg = dict((member or {}).get('voice', {}))
    pool = (DEFAULTS_AR.get(provider) if lang == 'ar' else None) or DEFAULTS.get(provider, [''])
    vid = resolve_voice_id(cfg.get(provider), pool, slot)
    return {
        'id': vid,
        'rate': cfg.get('rate'),
        'pitch': cfg.get('pitch') if provider == 'free' else None,
        'model': cfg.get('model'),
        'cartoon': float(cfg.get('cartoon', 1.0)),
        'speed': float(cfg.get('speed', 1.0)),
    }


def make_line(provider, text, v, cache_dir, src_file=None):
    """Returns path to a clean mono 44.1 kHz WAV (silence trimmed, pitch + speed applied)."""
    return _vc.make_wav_line(
        provider, text, v, cache_dir, PROVIDERS, src_file=src_file, sample_rate=RATE, ensure_ascii=False
    )
