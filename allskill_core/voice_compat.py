"""Shared lightweight TTS transport helpers for standalone skill voice.py modules.

Unifies FFmpeg lookup, HTTP POST with retry/backoff, Arabic speech preparation,
edge-tts/ElevenLabs/OpenRouter synthesis, voice preset resolution, and cached
WAV conversion so every skill shares one hardened transport implementation.
"""

from __future__ import annotations

import asyncio
import hashlib
import http.client
import json
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, Mapping, Optional, Sequence

from .arabic import has_arabic
from .arabic_tts import (
    OPTIMAL_ARABIC_ELEVENLABS_SETTINGS,
    clean_arabic_tts as _core_clean_arabic_tts,
    default_elevenlabs_model,
    prepare_arabic_speech,
)

RATE = 44100

SHARED_VOICE_PRESETS: Dict[str, str] = {
    "hamed": "ar-SA-HamedNeural",
    "hamdan": "ar-AE-HamdanNeural",
    "saleh": "ar-YE-SalehNeural",
    "maryam": "ar-YE-MaryamNeural",
    "taim": "ar-JO-TaimNeural",
    "laith": "ar-SY-LaithNeural",
    "shakir": "ar-EG-ShakirNeural",
    "rami": "ar-LB-RamiNeural",
    "moaz": "ar-QA-MoazNeural",
    "fahed": "ar-KW-FahedNeural",
    "zariyah": "ar-SA-ZariyahNeural",
    "fatima": "ar-AE-FatimaNeural",
    "salma": "ar-EG-SalmaNeural",
    "sana": "ar-JO-SanaNeural",
    "george": "JBFqnCBsd6RMkjVDRZzb",
    "charlie": "IKne3meq5aSn9XLyUdCD",
    "brian": "nPczCjzI2devNBz1zQrb",
    "daniel": "onwK4e9ZLuTAKqWW03F9",
    "bill": "pqHfZKP75CvOlQylNhV4",
    "adam": "pNInz6obpgDQGcFmaJgB",
    "sarah": "EXAVITQu4vr4xnSDxMaL",
}


def ffmpeg_bin() -> str:
    """Return system ffmpeg or imageio-ffmpeg bundled binary path."""
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        raise SystemExit(
            "ffmpeg not found. Install it (https://ffmpeg.org/download.html) or `pip install imageio-ffmpeg`."
        )


def post_json_with_retry(
    url: str,
    headers: Mapping[str, str],
    body: Dict[str, Any],
    *,
    retries: int = 3,
    timeout: int = 120,
) -> bytes:
    """POST JSON payload with linear retry backoff on transient network errors."""
    payload = json.dumps(body).encode("utf-8")
    last_err: Optional[Exception] = None
    for attempt in range(max(1, retries)):
        req = urllib.request.Request(url, data=payload, headers=dict(headers), method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            msg = exc.read()[:300].decode("utf-8", "replace")
            raise SystemExit(f"Voice API error {exc.code}: {msg}")
        except (http.client.RemoteDisconnected, urllib.error.URLError, ConnectionResetError, TimeoutError) as exc:
            last_err = exc
            if attempt + 1 < retries:
                time.sleep(1.5 * (attempt + 1))
    raise SystemExit(f"Voice API network error after {retries} tries: {last_err}")


def prepare_ar_text(
    text: str,
    *,
    custom_map: Optional[Dict[str, str]] = None,
    fallback_cleaner: Optional[Callable[[str], str]] = None,
) -> str:
    """Run full broadcast Arabic speech prep when Arabic letters are detected."""
    try:
        if has_arabic(text):
            return prepare_arabic_speech(text, custom_map=custom_map)
        return text
    except Exception:
        if fallback_cleaner is not None:
            return fallback_cleaner(text)
        return _core_clean_arabic_tts(text, custom_map=custom_map)


def resolve_voice_id(
    vid: Optional[str],
    pool: Sequence[str],
    slot: int,
    presets: Mapping[str, str] = SHARED_VOICE_PRESETS,
) -> str:
    if not vid or vid == "auto":
        return pool[slot % len(pool)]
    return presets.get(vid.lower(), vid)


def synthesize_free_edge(
    text: str,
    v: Mapping[str, Any],
    out: str,
    *,
    custom_map: Optional[Dict[str, str]] = None,
    fallback_cleaner: Optional[Callable[[str], str]] = None,
) -> None:
    prepared = prepare_ar_text(text, custom_map=custom_map, fallback_cleaner=fallback_cleaner)
    if os.environ.get("SSL_CERT_FILE"):
        try:
            import certifi

            certifi.where = lambda: os.environ["SSL_CERT_FILE"]
        except ImportError:
            pass
    try:
        import edge_tts
    except ImportError:
        raise SystemExit("Free voice needs: pip install edge-tts")
    kw = {k: v[k] for k in ("rate", "pitch") if v.get(k)}
    asyncio.run(edge_tts.Communicate(prepared, str(v["id"]), **kw).save(out))


def synthesize_elevenlabs_bytes(
    text: str,
    voice_id: str,
    api_key: str,
    *,
    model_id: Optional[str] = None,
    stability: Optional[float] = None,
    similarity_boost: Optional[float] = None,
    style: Optional[float] = None,
    use_speaker_boost: bool = True,
    custom_map: Optional[Dict[str, str]] = None,
    fallback_cleaner: Optional[Callable[[str], str]] = None,
    prepare: bool = True,
    retries: int = 3,
    timeout: int = 120,
) -> bytes:
    prepared = (
        prepare_ar_text(text, custom_map=custom_map, fallback_cleaner=fallback_cleaner)
        if prepare
        else text
    )
    resolved_model = model_id or default_elevenlabs_model("eleven_multilingual_v2")
    body = {
        "text": prepared,
        "model_id": resolved_model,
        "voice_settings": {
            "stability": float(
                OPTIMAL_ARABIC_ELEVENLABS_SETTINGS["stability"] if stability is None else stability
            ),
            "similarity_boost": float(
                OPTIMAL_ARABIC_ELEVENLABS_SETTINGS["similarity_boost"]
                if similarity_boost is None
                else similarity_boost
            ),
            "style": float(OPTIMAL_ARABIC_ELEVENLABS_SETTINGS["style"] if style is None else style),
            "use_speaker_boost": bool(use_speaker_boost),
        },
    }
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}?output_format=mp3_44100_128"
    return post_json_with_retry(
        url,
        {"xi-api-key": api_key, "Content-Type": "application/json"},
        body,
        retries=retries,
        timeout=timeout,
    )


def synthesize_elevenlabs_file(
    text: str,
    v: Mapping[str, Any],
    out: str,
    *,
    custom_map: Optional[Dict[str, str]] = None,
    fallback_cleaner: Optional[Callable[[str], str]] = None,
) -> None:
    key = os.environ.get("ELEVENLABS_API_KEY")
    if not key:
        raise SystemExit("Set ELEVENLABS_API_KEY first (ElevenLabs -> Profile -> API keys).")
    data = synthesize_elevenlabs_bytes(
        text,
        str(v["id"]),
        key,
        model_id=v.get("model"),
        custom_map=custom_map,
        fallback_cleaner=fallback_cleaner,
    )
    with open(out, "wb") as fh:
        fh.write(data)


def synthesize_openrouter_file(
    text: str,
    v: Mapping[str, Any],
    out: str,
    *,
    custom_map: Optional[Dict[str, str]] = None,
    fallback_cleaner: Optional[Callable[[str], str]] = None,
) -> None:
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        raise SystemExit("Set OPENROUTER_API_KEY first (openrouter.ai -> Keys).")
    prepared = prepare_ar_text(text, custom_map=custom_map, fallback_cleaner=fallback_cleaner)
    data = post_json_with_retry(
        "https://openrouter.ai/api/v1/audio/speech",
        {"Authorization": "Bearer " + key, "Content-Type": "application/json"},
        {
            "model": v.get("model") or "elevenlabs/eleven-v3",
            "voice": v["id"],
            "input": prepared,
            "response_format": "mp3",
        },
    )
    with open(out, "wb") as fh:
        fh.write(data)


def make_wav_line(
    provider: str,
    text: str,
    v: Mapping[str, Any],
    cache_dir: str,
    providers: Mapping[str, Callable[[str, Mapping[str, Any], str], None]],
    src_file: Optional[str] = None,
    sample_rate: int = RATE,
    ensure_ascii: bool = True,
) -> str:
    """Synthesize (or reuse cached) line audio and return a trimmed mono WAV."""
    os.makedirs(cache_dir, exist_ok=True)
    tag = hashlib.sha1(
        json.dumps([provider, text, dict(v)], sort_keys=True, ensure_ascii=ensure_ascii).encode("utf-8")
    ).hexdigest()[:16]
    raw = os.path.join(cache_dir, tag + ".mp3")
    wav = os.path.join(cache_dir, tag + ".wav")
    if os.path.exists(wav):
        return wav
    if provider == "files":
        raw = str(src_file)
    elif not os.path.exists(raw):
        tmp = raw + ".part"
        providers[provider](text, v, tmp)
        if not os.path.exists(tmp) or os.path.getsize(tmp) < 500:
            raise SystemExit("Voice service returned no audio. Check your internet / key and try again.")
        os.replace(tmp, raw)
    p = float(v.get("cartoon", 1.0))
    sp = float(v.get("speed", 1.0))
    af = [
        "silenceremove=start_periods=1:start_threshold=-45dB",
        "areverse",
        "silenceremove=start_periods=1:start_threshold=-45dB",
        "areverse",
    ]
    if abs(p - 1.0) > 0.01:
        af += [f"asetrate={int(sample_rate * p)}", f"aresample={sample_rate}", f"atempo={1 / p:.4f}"]
    if abs(sp - 1.0) > 0.01:
        af += [f"atempo={sp:.4f}"]
    subprocess.run(
        [ffmpeg_bin(), "-y", "-v", "error", "-i", raw, "-af", ",".join(af), "-ac", "1", "-ar", str(sample_rate), wav],
        check=True,
    )
    return wav
