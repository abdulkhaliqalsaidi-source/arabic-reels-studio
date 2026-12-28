"""Voice synthesis, mandatory Arabic diacritics check, and ElevenLabs tier guard."""
import hashlib
import http.client
import json
import os
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.request

RATE = 44100

ELEVENLABS_VOICES = {
    'george': 'JBFqnCBsd6RMkjVDRZzb',
    'charlie': 'IKne3meq5aSn9XLyUdCD',
    'brian': 'nPczCjzI2devNBz1zQrb',
    'daniel': 'onwK4e9ZLuTAKqWW03F9',
    'bill': 'pqHfZKP75CvOlQylNhV4',
    'sarah': 'EXAVITQu4vr4xnSDxMaL',
    'alice': 'Xb7hH8MSUJpSbSDYk0k2',
    'lily': 'pFZP5JQG7iQjIQuC4Bku',
    'laura': 'FGY2WhTYpPnrIDTdsKH5',
    'jessica': 'cgSgspJ2msm6clMCkdW9',
}

FORBIDDEN_FREE_VOICES = {'ar-sa-hamedneural', 'laith'}

_AR_PRON_MAP = (
    (r'\bكاش\b|\bكَاشْ?\b', 'نقداً'),
    (r'%', ' بالمئة'),
    (r'\.\.+', '،'),
)
_AR_PAUSE_DIAC_RE = re.compile(r'[\u064B-\u0650\u0652]+(?=\s*[\.،؛؟!:,]|$)')
_AR_LETTER_RE = re.compile(r'[\u0621-\u064A]')
_AR_DIAC_RE = re.compile(r'[\u064B-\u0652]')


def diacritics_ratio(text):
    letters = len(_AR_LETTER_RE.findall(text or ''))
    if letters == 0:
        return 1.0
    diacs = len(_AR_DIAC_RE.findall(text or ''))
    return diacs / float(letters)


def clean_arabic_tts(text):
    if not text:
        return text
    out = re.sub(r'[*^_~]', '', text)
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


def check_elevenlabs_subscription(api_key=None):
    """Query ElevenLabs /v1/user/subscription to verify commercial rights eligibility."""
    key = api_key or os.environ.get('ELEVENLABS_API_KEY')
    if not key:
        return {'checked': False, 'tier': 'unverified', 'status': 'missing_api_key', 'commercial_allowed': False}
    req = urllib.request.Request('https://api.elevenlabs.io/v1/user/subscription', headers={'xi-api-key': key})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            info = json.loads(r.read().decode('utf8', 'replace'))
        tier = str(info.get('tier', 'unknown')).lower()
        paid_tiers = {'starter', 'creator', 'pro', 'independent_publisher', 'growing_business', 'scale', 'business', 'enterprise'}
        return {
            'checked': True,
            'tier': tier,
            'status': info.get('status', 'unknown'),
            'character_count': info.get('character_count'),
            'character_limit': info.get('character_limit'),
            'commercial_allowed': tier in paid_tiers,
        }
    except urllib.error.HTTPError as e:
        return {
            'checked': False,
            'tier': 'unverified',
            'status': f'http_{e.code}',
            'commercial_allowed': False,
            'detail': 'Subscription endpoint unreachable or API key lacks user_read permission.',
        }
    except Exception as e:
        return {'checked': False, 'tier': 'unverified', 'status': 'network_error', 'commercial_allowed': False, 'detail': str(e)}


def _post_json(url, headers, body):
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


def _elevenlabs_keys():
    raw = os.environ.get('ELEVENLABS_API_KEYS') or os.environ.get('ELEVENLABS_API_KEY') or ''
    return [k.strip() for k in raw.split(',') if k.strip()]


def synthesize_elevenlabs(text, voice_preset, cache_dir, stability=0.48, style=0.08):
    keys = _elevenlabs_keys()
    if not keys:
        raise SystemExit('ELEVENLABS_API_KEY (or ELEVENLABS_API_KEYS) is not set in environment.')
    preset_l = str(voice_preset or '').lower()
    if preset_l in FORBIDDEN_FREE_VOICES:
        raise SystemExit(f'Voice {voice_preset!r} is forbidden by studio rules.')
    vid = ELEVENLABS_VOICES.get(preset_l, voice_preset)
    try:
        from allskill_core.arabic_tts import prepare_arabic_speech
        cleaned = prepare_arabic_speech(text)
    except Exception:
        cleaned = clean_arabic_tts(text)
    model_id = os.environ.get('ELEVENLABS_MODEL') or 'eleven_multilingual_v2'
    h = hashlib.sha256(f'elevenlabs|{model_id}|{vid}|{stability}|{style}|{cleaned}'.encode('utf8')).hexdigest()[:16]
    os.makedirs(cache_dir, exist_ok=True)
    out = os.path.join(cache_dir, f'{h}.mp3')
    if os.path.exists(out) and os.path.getsize(out) > 256:
        return out
    body = {
        'text': cleaned,
        'model_id': model_id,
        'voice_settings': {
            'stability': stability,
            'similarity_boost': 0.80,
            'style': style,
            'use_speaker_boost': True,
        },
    }
    url = f'https://api.elevenlabs.io/v1/text-to-speech/{vid}?output_format=mp3_44100_128'
    last_err = None
    for idx, key in enumerate(keys):
        try:
            raw = _post_json(url, {'xi-api-key': key, 'Content-Type': 'application/json'}, body)
            tmp = out + '.tmp'
            with open(tmp, 'wb') as fh:
                fh.write(raw)
            os.replace(tmp, out)
            return out
        except SystemExit as e:
            msg = str(e)
            last_err = e
            if ('quota_exceeded' in msg or '401' in msg or '429' in msg) and idx + 1 < len(keys):
                continue
            raise
    raise last_err


def decode_pcm(path, pitch_semitones=0.0):
    af = []
    if pitch_semitones and abs(float(pitch_semitones)) > 0.05:
        factor = 2.0 ** (float(pitch_semitones) / 12.0)
        new_rate = int(round(RATE * factor))
        tempo = 1.0 / factor
        # Tempo-preserving pitch shift for authentic bright cartoon/child voice timbre
        af = ['-af', f'asetrate={new_rate},aresample={RATE},atempo={tempo:.4f}']
    cmd = [ffmpeg_bin(), '-v', 'error', '-i', path] + af + ['-f', 'f32le', '-ac', '1', '-ar', str(RATE), '-']
    out = subprocess.run(cmd, check=True, capture_output=True).stdout
    import numpy as np
    return np.frombuffer(out, dtype=np.float32).copy()


def estimate_speech_duration_sec(text, speed=0.95):
    """Natural Arabic reading pace estimate (~2.15 words/sec for gentle kids narration)."""
    words = max(1, len((text or '').split()))
    return max(2.0, words / (2.15 * max(0.7, speed)) + 0.55)
