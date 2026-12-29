"""Voice-over for each line (delegates shared transport to allskill_core.voice_compat).

Providers:
  free        Microsoft Edge neural voices via the `edge-tts` package. No key, no cost.
  elevenlabs  ElevenLabs API, best quality. Needs ELEVENLABS_API_KEY.
  openrouter  ElevenLabs voices through OpenRouter. Needs OPENROUTER_API_KEY.
  files       Your own recordings: voices/line01.mp3, line02.mp3 ... next to the skit file.
  none        No voice: captions + sound effects only (talk animation is faked).
"""
import os
import re
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from allskill_core import voice_compat as _vc  # noqa: E402

RATE = _vc.RATE

DEFAULTS = {
    'free': ['en-US-GuyNeural', 'en-US-ChristopherNeural', 'en-US-AnaNeural', 'en-US-JennyNeural'],
    'elevenlabs': ['pNInz6obpgDQGcFmaJgB', 'JBFqnCBsd6RMkjVDRZzb', 'IKne3meq5aSn9XLyUdCD', 'EXAVITQu4vr4xnSDxMaL'],
    'openrouter': ['george', 'callum', 'charlie', 'george'],
}

DEFAULTS_AR = {
    'free': ['ar-SA-HamedNeural', 'ar-JO-TaimNeural', 'ar-YE-SalehNeural',
             'ar-EG-ShakirNeural', 'ar-AE-HamdanNeural', 'ar-SA-ZariyahNeural', 'ar-AE-FatimaNeural'],
    'elevenlabs': ['JBFqnCBsd6RMkjVDRZzb', 'IKne3meq5aSn9XLyUdCD', 'pNInz6obpgDQGcFmaJgB', 'EXAVITQu4vr4xnSDxMaL'],
}

VOICE_PRESETS = {
    k: v for k, v in _vc.SHARED_VOICE_PRESETS.items()
    if k not in ('laith', 'brian', 'daniel', 'bill')
}

_AR_PRON_MAP = (
    (r'\bكاش\b|\bكَاشْ?\b', 'نقداً'),
    (r'\bأونلاين\b|\bاونلاين\b', 'عبر الإنترنت'),
    (r'\bفريلانس\b', 'العمل الحر'),
    (r'\bبزنس\b', 'مشروع تجاري'),
    (r'%', ' بالمئة'),
    (r'\.\.+', '،'),
)
_AR_PAUSE_DIAC_RE = re.compile(r'[\u064B-\u0650\u0652]+(?=\s*[\.،؛؟!:,]|$)')


def clean_arabic_tts(text):
    """Normalize loanwords and strip awkward tanween/case endings right before sentence pauses."""
    if not text:
        return text
    out = text
    for pat, rep in _AR_PRON_MAP:
        out = re.sub(pat, rep, out)
    out = _AR_PAUSE_DIAC_RE.sub('', out)
    return re.sub(r'\s+', ' ', out).strip()


def resolve_voice_id(vid, pool, slot):
    return _vc.resolve_voice_id(vid, pool, slot, presets=VOICE_PRESETS)


def ffmpeg_bin():
    return _vc.ffmpeg_bin()


def _post(url, headers, body):
    return _vc.post_json_with_retry(url, headers, body)


def _prepare_ar_if_needed(text):
    return _vc.prepare_ar_text(text, fallback_cleaner=clean_arabic_tts)


def _free(text, v, out):
    return _vc.synthesize_free_edge(text, v, out, fallback_cleaner=clean_arabic_tts)


def _elevenlabs(text, v, out):
    return _vc.synthesize_elevenlabs_file(text, v, out, fallback_cleaner=clean_arabic_tts)


def _openrouter(text, v, out):
    return _vc.synthesize_openrouter_file(text, v, out, fallback_cleaner=clean_arabic_tts)


PROVIDERS = {'free': _free, 'elevenlabs': _elevenlabs, 'openrouter': _openrouter}


def voice_for(provider, member, slot, lang='en', line=None):
    """member = cast entry. Its "voice" may hold one setting per provider; line may override rate/pitch/speed/cartoon."""
    cfg = dict(member.get('voice', {}))
    if line:
        lv = line.get('voice') if isinstance(line.get('voice'), dict) else {}
        for k in ('rate', 'pitch', 'speed', 'cartoon', 'model', provider):
            if k in lv and lv[k] is not None:
                cfg[k] = lv[k]
            elif k in line and line[k] is not None and k in ('rate', 'pitch', 'speed', 'cartoon'):
                cfg[k] = line[k]
    pool = (DEFAULTS_AR.get(provider) if lang == 'ar' else None) or DEFAULTS.get(provider, [''])
    vid = resolve_voice_id(cfg.get(provider), pool, slot)
    return {'id': vid, 'rate': cfg.get('rate'), 'pitch': cfg.get('pitch') if provider == 'free' else None,
            'model': cfg.get('model'), 'cartoon': float(cfg.get('cartoon', 1.0)), 'speed': float(cfg.get('speed', 1.0))}


def make_line(provider, text, v, cache_dir, src_file=None):
    """Returns path to a clean mono 44.1 kHz WAV (silence trimmed, cartoon pitch + speed applied)."""
    return _vc.make_wav_line(provider, text, v, cache_dir, PROVIDERS, src_file=src_file, sample_rate=RATE)
