"""Shared lightweight TTS transport helpers for standalone skill voice.py modules.

Unifies FFmpeg lookup, HTTP POST with retry/backoff, Arabic speech preparation,
edge-tts (with WordBoundary timestamps)/ElevenLabs/OpenRouter synthesis, parallel
batch synthesis, voice preset resolution, cached WAV conversion, and RMS lip-sync.
"""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
import hashlib
import http.client
import json
import math
import os
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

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


def _timings_sidecar_path(audio_path: str) -> str:
    base = audio_path[:-5] if audio_path.endswith(".part") else audio_path
    stem, _ = os.path.splitext(base)
    return stem + ".timings.json"


def synthesize_free_edge(
    text: str,
    v: Mapping[str, Any],
    out: str,
    *,
    custom_map: Optional[Dict[str, str]] = None,
    fallback_cleaner: Optional[Callable[[str], str]] = None,
) -> None:
    """Synthesize speech with edge-tts while also capturing real WordBoundary timestamps."""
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

    async def _stream_with_boundaries() -> List[Dict[str, Any]]:
        comm = edge_tts.Communicate(prepared, str(v["id"]), boundary="WordBoundary", **kw)
        timings: List[Dict[str, Any]] = []
        with open(out, "wb") as stream:
            async for chunk in comm.stream():
                ctype = chunk.get("type")
                if ctype == "audio":
                    stream.write(chunk["data"])
                elif ctype == "WordBoundary":
                    offset_s = float(chunk.get("offset", 0)) / 10_000_000.0
                    dur_s = max(0.02, float(chunk.get("duration", 0)) / 10_000_000.0)
                    word = str(chunk.get("text", "")).strip()
                    if word:
                        timings.append(
                            {"word": word, "start": round(offset_s, 3), "end": round(offset_s + dur_s, 3)}
                        )
        return timings

    timings = asyncio.run(_stream_with_boundaries())
    if timings:
        try:
            sidecar = _timings_sidecar_path(out)
            with open(sidecar, "w", encoding="utf-8") as fh:
                json.dump({"word_timings": timings}, fh, ensure_ascii=False)
        except OSError:
            pass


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


def align_timings_to_display_words(
    display_text: str,
    raw_timings: Sequence[Mapping[str, Any]],
    total_duration: float,
) -> List[Dict[str, Any]]:
    """Map provider/acoustic word timings cleanly onto visible caption words.

    Preserves exact provider timestamps when word counts match (or scales proportionally
    inside the active speech span when numbers/abbreviations expand differently in TTS).
    """
    clean_disp = re.sub(r"[*^_~]", "", display_text or "").strip()
    disp_words = [w for w in clean_disp.split() if w]
    if not disp_words:
        return []

    dur = max(0.05, float(total_duration))
    if raw_timings:
        t_start = max(0.0, float(raw_timings[0].get("start", 0.0)))
        t_end = max(t_start + 0.05, float(raw_timings[-1].get("end", dur)))
        # Normalize timestamps so they sit cleanly inside the trimmed WAV duration [0, dur]
        scale = dur / max(0.05, t_end - t_start) if (t_end - t_start) > 0.05 else 1.0
        if len(raw_timings) == len(disp_words):
            out: List[Dict[str, Any]] = []
            for w, item in zip(disp_words, raw_timings):
                s = max(0.0, (float(item.get("start", 0.0)) - t_start) * scale)
                e = min(dur, max(s + 0.03, (float(item.get("end", s + 0.05)) - t_start) * scale))
                out.append({"word": w, "start": round(s, 3), "end": round(e, 3)})
            return out

    # Proportional character-weighted distribution across [0, dur]
    weights = [max(1, len(re.sub(r"[\u064B-\u0655\u0670]", "", w))) for w in disp_words]
    total_w = float(sum(weights))
    cursor = 0.0
    result: List[Dict[str, Any]] = []
    for w, wt in zip(disp_words, weights):
        seg = dur * (wt / total_w)
        result.append({"word": w, "start": round(cursor, 3), "end": round(min(dur, cursor + seg), 3)})
        cursor += seg
    return result


def load_or_estimate_word_timings(
    wav_path: str,
    display_text: str,
    pcm: Optional[np.ndarray] = None,
    sample_rate: int = RATE,
) -> List[Dict[str, Any]]:
    """Load real WordBoundary sidecar timings if cached, else derive acoustic PCM timings."""
    dur = (len(pcm) / float(sample_rate)) if pcm is not None and len(pcm) > 0 else 0.0
    sidecar = _timings_sidecar_path(wav_path)
    raw_timings: List[Dict[str, Any]] = []
    if os.path.isfile(sidecar):
        try:
            data = json.loads(open(sidecar, encoding="utf-8").read())
            raw_timings = list(data.get("word_timings") or [])
        except Exception:
            raw_timings = []
    if not raw_timings and pcm is not None and len(pcm) > 0:
        from .audio_engine import estimate_word_timings_from_pcm

        clean = re.sub(r"[*^_~]", "", display_text or "").strip()
        est = estimate_word_timings_from_pcm(clean, pcm, sample_rate=sample_rate)
        raw_timings = [{"word": w.word, "start": w.start, "end": w.end} for w in est]
    if dur <= 0.0 and raw_timings:
        dur = float(raw_timings[-1].get("end", 1.0))
    return align_timings_to_display_words(display_text, raw_timings, max(0.1, dur))


def compute_mouth_envelope(
    pcm: Optional[np.ndarray],
    fps: int = 30,
    sample_rate: int = RATE,
) -> List[float]:
    """Compute compact 0..1 RMS mouth amplitude per frame for crisp character lip-sync."""
    if pcm is None or len(pcm) == 0:
        return []
    hop = max(1, int(sample_rate / max(1, fps)))
    n_frames = max(1, int(math.ceil(len(pcm) / float(hop))))
    rms = np.zeros(n_frames, dtype=np.float32)
    for i in range(n_frames):
        seg = pcm[i * hop : (i + 1) * hop]
        if len(seg):
            rms[i] = float(np.sqrt(np.mean(seg * seg) + 1e-10))
    ref = float(np.percentile(rms, 90)) if len(rms) else 1.0
    if ref < 1e-6:
        return [0.0] * n_frames
    norm = np.clip(rms / ref, 0.0, 1.0)
    return [round(float(v), 2) for v in norm]


def synthesize_lines_parallel(
    items: Sequence[Any],
    worker_fn: Callable[[Any], Any],
    max_workers: int = 4,
) -> List[Any]:
    """Execute independent TTS synthesis calls concurrently while preserving exact order."""
    if not items:
        return []
    if len(items) == 1 or max_workers <= 1:
        return [worker_fn(it) for it in items]
    workers = min(max(1, int(max_workers)), len(items))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(worker_fn, items))
