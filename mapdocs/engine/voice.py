"""Voice-over for Map Documentary Studio.

Providers:
  free        Microsoft Edge neural voices via `edge-tts`. No key, no cost.
  elevenlabs  ElevenLabs API (`eleven_multilingual_v2`). Needs ELEVENLABS_API_KEY.
  openrouter  ElevenLabs voices through OpenRouter. Needs OPENROUTER_API_KEY.
  files       Your own recordings: voices/line01.mp3, line02.mp3 ...
  none        No voice: captions + documentary soundtrack & SFX only.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import urllib.request

RATE = 44100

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
    'hamed': 'ar-SA-HamedNeural',
    'hamdan': 'ar-AE-HamdanNeural',
    'saleh': 'ar-YE-SalehNeural',
    'maryam': 'ar-YE-MaryamNeural',
    'taim': 'ar-JO-TaimNeural',
    'shakir': 'ar-EG-ShakirNeural',
    'rami': 'ar-LB-RamiNeural',
    'zariyah': 'ar-SA-ZariyahNeural',
    'fatima': 'ar-AE-FatimaNeural',
    'george': 'JBFqnCBsd6RMkjVDRZzb',
    'charlie': 'IKne3meq5aSn9XLyUdCD',
    'brian': 'nPczCjzI2devNBz1zQrb',
    'daniel': 'onwK4e9ZLuTAKqWW03F9',
    'bill': 'pqHfZKP75CvOlQylNhV4',
    'adam': 'pNInz6obpgDQGcFmaJgB',
    'sarah': 'EXAVITQu4vr4xnSDxMaL',
}

_AR_PRON_MAP = (
    (r'\bكاش\b|\bكَاشْ?\b', 'نقداً'),
    (r'%', ' بالمئة'),
    (r'\.\.+', '،'),
    # Permanent Arabic pronunciation dictionary for documentary & historical names
    (r'\bأدرنة\b', 'أَدِرنَة'),
    (r'\bالعاصمة\b', 'العاصِمَة'),
    (r'\bعاصمة\b', 'عاصِمَة'),
    (r'\bالقسطنطينية\b', 'القُسطَنطينِيَّة'),
    (r'\bغاليبولي\b', 'غالِيبولِي'),
    (r'\bتراقيا\b', 'تِراقْيا'),
    (r'\bماريتسا\b', 'مَارِيتْسَا'),
    (r'\bنيش\b', 'نِيش'),
    (r'\bبايزيد\b', 'بَايَزِيد'),
    (r'\bوبايزيد\b', 'وَبَايَزِيد'),
    (r'\bمراد\b', 'مُرَاد'),
    (r'\bومراد\b', 'وَمُرَاد'),
    (r'\bأنقرة\b', 'أَنْقَرَة'),
    (r'\bوأنقرة\b', 'وَأَنْقَرَة'),
    (r'\bتيمور\b', 'تِيمُور'),
    (r'\bوتيمور\b', 'وَتِيمُور'),
    (r'\bنيقوبوليس\b', 'نِيقُوبُولِيس'),
    (r'\bتشوبوك\b', 'تْشُوبُوك'),
    (r'\bالأناضول\b', 'الأَنَاضُول'),
    (r'\bوالأناضول\b', 'وَالأَنَاضُول'),
    (r'\bمحمد\b', 'مُحَمَّد'),
    (r'\bجلبي\b', 'جَلَبِي'),
    (r'\bأورخان\b', 'أُورخان'),
    (r'\bأرطغرل\b', 'أَرطُغرُل'),
    (r'\bسليمان\b', 'سُلَيمان'),
    (r'\bبيزنطة\b', 'بِيزَنطَة'),
    (r'\bالبيزنطيون\b', 'البِيزَنطِيّون'),
    (r'\bالبيزنطيين\b', 'البِيزَنطِيّين'),
    (r'\bالعثمانيون\b', 'العُثمانِيّون'),
    (r'\bالعثمانية\b', 'العُثمانِيَّة'),
    (r'\bالدردنيل\b', 'الدَّردَنيل'),
    (r'\bالبلقان\b', 'البَلقان'),
)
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
    exe = shutil.which('ffmpeg')
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        raise SystemExit('ffmpeg not found. Install it or `pip install imageio-ffmpeg`.')


def _post(url, headers, body):
    import http.client
    import time
    data = json.dumps(body).encode()
    last_err = None
    for attempt in range(3):
        req = urllib.request.Request(url, data=data, headers=headers, method='POST')
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            msg = e.read()[:300].decode('utf8', 'replace')
            raise SystemExit(f'Voice API error {e.code}: {msg}')
        except (http.client.RemoteDisconnected, urllib.error.URLError, ConnectionResetError, TimeoutError) as e:
            last_err = e
            if attempt < 2:
                time.sleep(1.5 * (attempt + 1))
    raise SystemExit(f'Voice API network error after 3 tries: {last_err}')


def _prepare_ar_if_needed(text):
    try:
        from allskill_core.arabic import has_arabic
        from allskill_core.arabic_tts import prepare_arabic_speech
        return prepare_arabic_speech(text) if has_arabic(text) else text
    except Exception:
        return clean_arabic_tts(text)


def _free(text, v, out):
    text = _prepare_ar_if_needed(text)
    if os.environ.get('SSL_CERT_FILE'):
        try:
            import certifi
            certifi.where = lambda: os.environ['SSL_CERT_FILE']
        except ImportError:
            pass
    try:
        import edge_tts
    except ImportError:
        raise SystemExit('Free voice needs: pip install edge-tts')
    import asyncio
    kw = {k: v[k] for k in ('rate', 'pitch') if v.get(k)}
    asyncio.run(edge_tts.Communicate(text, v['id'], **kw).save(out))


def _elevenlabs(text, v, out):
    key = os.environ.get('ELEVENLABS_API_KEY')
    if not key:
        raise SystemExit('Set ELEVENLABS_API_KEY first.')
    text = _prepare_ar_if_needed(text)
    model_id = v.get('model') or os.environ.get('ELEVENLABS_MODEL') or 'eleven_multilingual_v2'
    body = {'text': text, 'model_id': model_id,
            'voice_settings': {'stability': 0.48, 'similarity_boost': 0.80, 'style': 0.08, 'use_speaker_boost': True}}
    data = _post(f"https://api.elevenlabs.io/v1/text-to-speech/{v['id']}?output_format=mp3_44100_128",
                 {'xi-api-key': key, 'Content-Type': 'application/json'}, body)
    with open(out, 'wb') as fh:
        fh.write(data)


def _openrouter(text, v, out):
    text = _prepare_ar_if_needed(text)
    key = os.environ.get('OPENROUTER_API_KEY')
    if not key:
        raise SystemExit('Set OPENROUTER_API_KEY first.')
    data = _post('https://openrouter.ai/api/v1/audio/speech',
                 {'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'},
                 {'model': v.get('model') or 'elevenlabs/eleven-v3', 'voice': v['id'], 'input': text,
                  'response_format': 'mp3'})
    with open(out, 'wb') as fh:
        fh.write(data)


PROVIDERS = {'free': _free, 'elevenlabs': _elevenlabs, 'openrouter': _openrouter}


def resolve_voice_id(vid, pool, slot):
    if not vid or vid == 'auto':
        return pool[slot % len(pool)]
    return VOICE_PRESETS.get(vid.lower(), vid)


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
    os.makedirs(cache_dir, exist_ok=True)
    tag = hashlib.sha1(json.dumps([provider, text, v], sort_keys=True).encode()).hexdigest()[:16]
    raw, wav = os.path.join(cache_dir, tag + '.mp3'), os.path.join(cache_dir, tag + '.wav')
    if os.path.exists(wav):
        return wav
    if provider == 'files':
        raw = src_file
    elif not os.path.exists(raw):
        tmp = raw + '.part'
        PROVIDERS[provider](text, v, tmp)
        if not os.path.exists(tmp) or os.path.getsize(tmp) < 500:
            raise SystemExit('Voice service returned no audio.')
        os.replace(tmp, raw)
    sp = v['speed']
    af = ['silenceremove=start_periods=1:start_threshold=-45dB',
          'areverse', 'silenceremove=start_periods=1:start_threshold=-45dB', 'areverse']
    if abs(sp - 1.0) > 0.01:
        af += [f'atempo={sp:.4f}']
    subprocess.run([ffmpeg_bin(), '-y', '-v', 'error', '-i', raw, '-af', ','.join(af),
                    '-ac', '1', '-ar', str(RATE), wav], check=True)
    return wav
