"""Voice-over for Map Documentary Studio (delegates shared transport to allskill_core.voice_compat).

Providers:
  free        Microsoft Edge neural voices via `edge-tts`. No key, no cost.
  elevenlabs  ElevenLabs API (`eleven_multilingual_v2`). Needs ELEVENLABS_API_KEY.
  openrouter  ElevenLabs voices through OpenRouter. Needs OPENROUTER_API_KEY.
  files       Your own recordings: voices/line01.mp3, line02.mp3 ...
  none        No voice: captions + documentary soundtrack & SFX only.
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
    'free': ['en-US-GuyNeural', 'en-US-ChristopherNeural', 'en-GB-RyanNeural'],
    'elevenlabs': ['JBFqnCBsd6RMkjVDRZzb', 'IKne3meq5aSn9XLyUdCD', 'pNInz6obpgDQGcFmaJgB'],
    'openrouter': ['george', 'charlie', 'callum'],
}

DEFAULTS_AR = {
    'free': ['ar-SA-HamedNeural', 'ar-AE-HamdanNeural', 'ar-YE-SalehNeural',
             'ar-JO-TaimNeural', 'ar-EG-ShakirNeural', 'ar-SA-ZariyahNeural'],
    'elevenlabs': ['JBFqnCBsd6RMkjVDRZzb', 'IKne3meq5aSn9XLyUdCD', 'nPczCjzI2devNBz1zQrb', 'onwK4e9ZLuTAKqWW03F9', 'pqHfZKP75CvOlQylNhV4'],
}

VOICE_PRESETS = {
    k: v for k, v in _vc.SHARED_VOICE_PRESETS.items()
    if k not in ('laith', 'moaz', 'fahed', 'salma', 'sana')
}

_MAPDOCS_CUSTOM_MAP = {
    'أدرنة': 'أَدِرنَة',
    'العاصمة': 'العاصِمَة',
    'عاصمة': 'عاصِمَة',
    'القسطنطينية': 'القُسطَنطينِيَّة',
    'غاليبولي': 'غالِيبولِي',
    'تراقيا': 'تِراقْيا',
    'ماريتسا': 'مَارِيتْسَا',
    'نيش': 'نِيش',
    'بايزيد': 'بَايَزِيد',
    'وبايزيد': 'وَبَايَزِيد',
    'مراد': 'مُرَاد',
    'ومراد': 'وَمُرَاد',
    'أنقرة': 'أَنْقَرَة',
    'وأنقرة': 'وَأَنْقَرَة',
    'تيمور': 'تِيمُور',
    'وتيمور': 'وَتِيمُور',
    'نيقوبوليس': 'نِيقُوبُولِيس',
    'تشوبوك': 'تْشُوبُوك',
    'الأناضول': 'الأَنَاضُول',
    'والأناضول': 'وَالأَنَاضُول',
    'محمد': 'مُحَمَّد',
    'جلبي': 'جَلَبِي',
    'أورخان': 'أُورخان',
    'أرطغرل': 'أَرطُغرُل',
    'سليمان': 'سُلَيمان',
    'بيزنطة': 'بِيزَنطَة',
    'البيزنطيون': 'البِيزَنطِيّون',
    'البيزنطيين': 'البِيزَنطِيّين',
    'العثمانيون': 'العُثمانِيّون',
    'العثمانية': 'العُثمانِيَّة',
    'الدردنيل': 'الدَّردَنيل',
    'البلقان': 'البَلقان',
}

_AR_PRON_MAP = (
    (r'\bكاش\b|\bكَاشْ?\b', 'نقداً'),
    (r'%', ' بالمئة'),
    (r'\.\.+', '،'),
) + tuple((rf'\b{re.escape(k)}\b', val) for k, val in _MAPDOCS_CUSTOM_MAP.items())
_AR_PAUSE_DIAC_RE = re.compile(r'[\u064B-\u0650\u0652]+(?=\s*[\.،؛؟!:,]|$)')


def clean_arabic_tts(text):
    if not text:
        return text
    out = text
    for pat, rep in _AR_PRON_MAP:
        out = re.sub(pat, rep, out)
    out = _AR_PAUSE_DIAC_RE.sub('', out)
    return re.sub(r'\s+', ' ', out).strip()


def ffmpeg_bin():
    return _vc.ffmpeg_bin()


def _post(url, headers, body):
    return _vc.post_json_with_retry(url, headers, body, retries=3)


def _prepare_ar_if_needed(text):
    return _vc.prepare_ar_text(text, custom_map=_MAPDOCS_CUSTOM_MAP, fallback_cleaner=clean_arabic_tts)


def _free(text, v, out):
    return _vc.synthesize_free_edge(text, v, out, custom_map=_MAPDOCS_CUSTOM_MAP, fallback_cleaner=clean_arabic_tts)


def _elevenlabs(text, v, out):
    return _vc.synthesize_elevenlabs_file(text, v, out, custom_map=_MAPDOCS_CUSTOM_MAP, fallback_cleaner=clean_arabic_tts)


def _openrouter(text, v, out):
    return _vc.synthesize_openrouter_file(text, v, out, custom_map=_MAPDOCS_CUSTOM_MAP, fallback_cleaner=clean_arabic_tts)


PROVIDERS = {'free': _free, 'elevenlabs': _elevenlabs, 'openrouter': _openrouter}


def resolve_voice_id(vid, pool, slot):
    return _vc.resolve_voice_id(vid, pool, slot, presets=VOICE_PRESETS)


def voice_for(provider, narr, slot, lang='ar', beat=None):
    cfg = dict(narr or {})
    if beat:
        bv = beat.get('voice') if isinstance(beat.get('voice'), dict) else {}
        for k in ('rate', 'pitch', 'speed', 'model', provider):
            if k in bv and bv[k] is not None:
                cfg[k] = bv[k]
            elif k in beat and beat[k] is not None and k in ('rate', 'pitch', 'speed'):
                cfg[k] = beat[k]
    pool = (DEFAULTS_AR.get(provider) if lang == 'ar' else None) or DEFAULTS.get(provider, [''])
    vid = resolve_voice_id(cfg.get(provider), pool, slot)
    return {'id': vid, 'rate': cfg.get('rate'), 'pitch': cfg.get('pitch') if provider == 'free' else None,
            'model': cfg.get('model'), 'speed': float(cfg.get('speed', 1.0))}


def make_line(provider, text, v, cache_dir, src_file=None):
    return _vc.make_wav_line(provider, text, v, cache_dir, PROVIDERS, src_file=src_file, sample_rate=RATE)
