"""Shared Audio Engine: TTS contracts, voice profiles, word timings, music/SFX registry, ducking, and loudness."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import math
import os
import re
import subprocess
import wave
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from .arabic_tts import (
    OPTIMAL_ARABIC_ELEVENLABS_SETTINGS,
    clean_arabic_tts as _core_clean_arabic_tts,
    default_elevenlabs_model,
    prepare_arabic_speech,
)
from .errors import ProviderConfigurationError, ProviderError, ProviderNotSupportedError, ValidationError
from .quality import ffmpeg_path
from .subtitles import WordTiming
from .providers.http import UrlLibTransport

DEFAULT_SAMPLE_RATE = 44100


def clean_arabic_tts(text: str, custom_map: Optional[Dict[str, str]] = None) -> str:
    """Normalize Arabic loanwords, symbols, and trailing tanween before punctuation."""
    return _core_clean_arabic_tts(text, custom_map=custom_map)


@dataclass(frozen=True)
class VoiceProfile:
    id: str
    provider: str
    voice_id: str
    language: str = "ar"
    dialect: str = "msa"
    gender: str = "unspecified"
    style: str = "neutral"
    emotion: str = "neutral"
    rate: Optional[str] = None
    pitch: Optional[str] = None
    speed: float = 1.0
    stability: float = 0.55
    similarity_boost: float = 0.78
    license: str = "unspecified"
    commercial_allowed: Optional[bool] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def validate(self) -> None:
        if not self.id.strip() or not self.provider.strip() or not self.voice_id.strip():
            raise ValidationError("VoiceProfile requires id, provider, and voice_id")
        if not math.isfinite(self.speed) or not 0.25 <= self.speed <= 4.0:
            raise ValidationError("VoiceProfile speed must be between 0.25 and 4.0")
        if not 0.0 <= self.stability <= 1.0 or not 0.0 <= self.similarity_boost <= 1.0:
            raise ValidationError("VoiceProfile stability and similarity_boost must be in [0, 1]")


BUILTIN_VOICE_PROFILES: Dict[str, VoiceProfile] = {
    "ar_sa_hamed": VoiceProfile(
        id="ar_sa_hamed", provider="edge-tts", voice_id="ar-SA-HamedNeural",
        language="ar", dialect="gulf_sa", gender="male", style="narration",
        license="edge-tts-unverified", commercial_allowed=False,
    ),
    "ar_ye_saleh": VoiceProfile(
        id="ar_ye_saleh", provider="edge-tts", voice_id="ar-YE-SalehNeural",
        language="ar", dialect="yemeni", gender="male", style="conversational",
        license="edge-tts-unverified", commercial_allowed=False,
    ),
    "ar_eg_shakir": VoiceProfile(
        id="ar_eg_shakir", provider="edge-tts", voice_id="ar-EG-ShakirNeural",
        language="ar", dialect="egyptian", gender="male", style="storytelling",
        license="edge-tts-unverified", commercial_allowed=False,
    ),
    "ar_ae_fatima": VoiceProfile(
        id="ar_ae_fatima", provider="edge-tts", voice_id="ar-AE-FatimaNeural",
        language="ar", dialect="gulf_ae", gender="female", style="editorial",
        license="edge-tts-unverified", commercial_allowed=False,
    ),
    "ar_jo_taim": VoiceProfile(
        id="ar_jo_taim", provider="edge-tts", voice_id="ar-JO-TaimNeural",
        language="ar", dialect="levantine_jo", gender="male", style="friendly",
        license="edge-tts-unverified", commercial_allowed=False,
    ),
    "elevenlabs_george": VoiceProfile(
        id="elevenlabs_george", provider="elevenlabs", voice_id="JBFqnCBsd6RMkjVDRZzb",
        language="ar", dialect="multilingual", gender="male", style="documentary",
        license="elevenlabs-subscription-required", commercial_allowed=None,
    ),
    "elevenlabs_sarah": VoiceProfile(
        id="elevenlabs_sarah", provider="elevenlabs", voice_id="EXAVITQu4vr4xnSDxMaL",
        language="ar", dialect="multilingual", gender="female", style="warm",
        license="elevenlabs-subscription-required", commercial_allowed=None,
    ),
}


@dataclass(frozen=True)
class ProviderCapabilities:
    supports_word_timestamps: bool
    supports_emotion_controls: bool
    supports_dialect_voices: bool
    requires_api_key: bool
    license_status: str


@dataclass
class SynthesisResult:
    provider: str
    voice_id: str
    text: str
    audio_path: str
    duration_seconds: float
    sample_rate: int
    word_timings: List[WordTiming] = field(default_factory=list)
    timing_source: str = "none"
    cached: bool = False
    license: str = "unspecified"
    commercial_allowed: Optional[bool] = None
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["word_timings"] = [w.to_dict() for w in self.word_timings]
        return data


class TTSProvider(ABC):
    name: str = "tts-provider"
    capabilities: ProviderCapabilities

    @abstractmethod
    def synthesize(self, text: str, profile: VoiceProfile, cache_dir: str,
                   source_file: Optional[str] = None) -> SynthesisResult:
        """Synthesize or import speech audio and return path, duration, and timings."""


def decode_audio_pcm(path: str, sample_rate: int = DEFAULT_SAMPLE_RATE,
                     executable: Optional[str] = None) -> np.ndarray:
    exe = executable or ffmpeg_path()
    if not exe:
        raise ValidationError("FFmpeg is required to decode audio files")
    result = subprocess.run(
        [exe, "-v", "error", "-i", path, "-f", "f32le", "-ac", "1", "-ar", str(sample_rate), "-"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180,
    )
    if result.returncode != 0:
        raise ValidationError("Could not decode audio %s: %s" % (path, result.stderr.decode("utf-8", "replace")[-500:]))
    return np.frombuffer(result.stdout, dtype=np.float32).copy()


def write_wav(path: str, samples: np.ndarray, sample_rate: int = DEFAULT_SAMPLE_RATE) -> str:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    pcm = (np.clip(samples, -1.0, 1.0) * 32767.0).astype("<i2")
    with wave.open(str(target), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm.tobytes())
    return str(target.resolve())


def estimate_word_timings_from_pcm(
    text: str,
    pcm: np.ndarray,
    sample_rate: int = DEFAULT_SAMPLE_RATE,
    energy_threshold: float = 0.015,
) -> List[WordTiming]:
    """Derive word timing estimates aligned to the active acoustic speech window."""
    words = [w for w in re.sub(r"\s+", " ", (text or "").strip()).split(" ") if w]
    if not words or len(pcm) == 0:
        return []
    duration = len(pcm) / float(sample_rate)
    hop = max(1, int(sample_rate * 0.02))
    rms = np.array([
        float(np.sqrt(np.mean(pcm[i:i + hop] ** 2)))
        for i in range(0, len(pcm), hop)
    ])
    active = np.where(rms >= energy_threshold)[0]
    if len(active) > 0:
        start_s = float(active[0]) * hop / float(sample_rate)
        end_s = min(duration, float(active[-1] + 1) * hop / float(sample_rate))
    else:
        start_s, end_s = 0.0, duration
    span = max(0.05, end_s - start_s)
    weights = [max(1, len(w)) for w in words]
    total_weight = float(sum(weights))
    cursor = start_s
    timings: List[WordTiming] = []
    for word, weight in zip(words, weights):
        seg = span * (weight / total_weight)
        timings.append(WordTiming(word=word, start=round(cursor, 3), end=round(cursor + seg, 3),
                                  source="acoustic_energy_estimate"))
        cursor += seg
    return timings


def word_timings_from_character_alignment(alignment: Dict[str, Any]) -> List[WordTiming]:
    """Convert ElevenLabs character alignment arrays into word-level timings."""
    chars = alignment.get("characters") or []
    starts = alignment.get("character_start_times_seconds") or []
    ends = alignment.get("character_end_times_seconds") or []
    n = min(len(chars), len(starts), len(ends))
    words: List[WordTiming] = []
    buf: List[str] = []
    w_start: Optional[float] = None
    w_end: Optional[float] = None
    for i in range(n):
        ch = str(chars[i])
        if ch.isspace():
            if buf and w_start is not None and w_end is not None:
                words.append(WordTiming("".join(buf), round(w_start, 3), round(w_end, 3),
                                        source="provider_alignment"))
            buf, w_start, w_end = [], None, None
            continue
        if not buf:
            w_start = float(starts[i])
        w_end = float(ends[i])
        buf.append(ch)
    if buf and w_start is not None and w_end is not None:
        words.append(WordTiming("".join(buf), round(w_start, 3), round(w_end, 3),
                                source="provider_alignment"))
    return words


def _cache_key(provider: str, text: str, profile: VoiceProfile) -> str:
    payload = json.dumps([provider, text, asdict(profile)], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:20]


class LocalFileTTSProvider(TTSProvider):
    """Imports user-supplied local voice recordings with honest acoustic word timings."""

    name = "files"
    capabilities = ProviderCapabilities(
        supports_word_timestamps=False,
        supports_emotion_controls=False,
        supports_dialect_voices=True,
        requires_api_key=False,
        license_status="user-supplied",
    )

    def synthesize(self, text: str, profile: VoiceProfile, cache_dir: str,
                   source_file: Optional[str] = None) -> SynthesisResult:
        if not source_file or not os.path.isfile(source_file):
            raise ValidationError("LocalFileTTSProvider requires an existing source_file")
        pcm = decode_audio_pcm(source_file)
        duration = len(pcm) / float(DEFAULT_SAMPLE_RATE)
        timings = estimate_word_timings_from_pcm(text, pcm, DEFAULT_SAMPLE_RATE)
        return SynthesisResult(
            provider=self.name,
            voice_id=profile.voice_id,
            text=text,
            audio_path=os.path.abspath(source_file),
            duration_seconds=round(duration, 4),
            sample_rate=DEFAULT_SAMPLE_RATE,
            word_timings=timings,
            timing_source="acoustic_energy_estimate" if timings else "none",
            cached=True,
            license=profile.license if profile.license != "unspecified" else "user-provided",
            commercial_allowed=profile.commercial_allowed,
        )


class EdgeTTSProvider(TTSProvider):
    """Microsoft Edge neural TTS via edge-tts with real WordBoundary timestamps."""

    name = "edge-tts"
    capabilities = ProviderCapabilities(
        supports_word_timestamps=True,
        supports_emotion_controls=False,
        supports_dialect_voices=True,
        requires_api_key=False,
        license_status="unverified-free-tier",
    )

    def synthesize(self, text: str, profile: VoiceProfile, cache_dir: str,
                   source_file: Optional[str] = None) -> SynthesisResult:
        profile.validate()
        warnings: List[str] = []
        if profile.emotion and profile.emotion != "neutral":
            warnings.append("edge-tts does not expose explicit emotion controls; emotion=%r ignored" % profile.emotion)
        try:
            import edge_tts
        except ImportError as exc:
            raise ProviderConfigurationError("edge-tts package is required for EdgeTTSProvider") from exc

        cleaned = prepare_arabic_speech(text) if profile.language == "ar" else clean_arabic_tts(text)
        key = _cache_key(self.name, cleaned, profile)
        cache_path = Path(cache_dir)
        cache_path.mkdir(parents=True, exist_ok=True)
        mp3_path = cache_path / ("%s.mp3" % key)
        meta_path = cache_path / ("%s.timings.json" % key)
        if mp3_path.is_file() and meta_path.is_file():
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            pcm = decode_audio_pcm(str(mp3_path))
            return SynthesisResult(
                provider=self.name, voice_id=profile.voice_id, text=cleaned,
                audio_path=str(mp3_path.resolve()), duration_seconds=round(len(pcm) / float(DEFAULT_SAMPLE_RATE), 4),
                sample_rate=DEFAULT_SAMPLE_RATE,
                word_timings=[WordTiming(**item) for item in meta.get("word_timings", [])],
                timing_source="provider_alignment", cached=True,
                license="edge-tts-unverified", commercial_allowed=False, warnings=warnings,
            )

        kwargs: Dict[str, Any] = {}
        if profile.rate:
            kwargs["rate"] = profile.rate
        if profile.pitch:
            kwargs["pitch"] = profile.pitch

        async def _run():
            comm = edge_tts.Communicate(cleaned, profile.voice_id, boundary="WordBoundary", **kwargs)
            timings: List[WordTiming] = []
            tmp_mp3 = str(mp3_path) + ".part"
            with open(tmp_mp3, "wb") as stream:
                async for chunk in comm.stream():
                    if chunk["type"] == "audio":
                        stream.write(chunk["data"])
                    elif chunk["type"] == "WordBoundary":
                        offset_s = float(chunk["offset"]) / 10_000_000.0
                        dur_s = float(chunk["duration"]) / 10_000_000.0
                        timings.append(WordTiming(
                            word=str(chunk["text"]),
                            start=round(offset_s, 3),
                            end=round(offset_s + max(0.02, dur_s), 3),
                            source="provider_alignment",
                        ))
            os.replace(tmp_mp3, str(mp3_path))
            return timings

        word_timings = asyncio.run(_run())
        meta_path.write_text(json.dumps({"word_timings": [w.to_dict() for w in word_timings]},
                                        ensure_ascii=False, indent=2), encoding="utf-8")
        pcm = decode_audio_pcm(str(mp3_path))
        return SynthesisResult(
            provider=self.name, voice_id=profile.voice_id, text=cleaned,
            audio_path=str(mp3_path.resolve()), duration_seconds=round(len(pcm) / float(DEFAULT_SAMPLE_RATE), 4),
            sample_rate=DEFAULT_SAMPLE_RATE, word_timings=word_timings,
            timing_source="provider_alignment" if word_timings else "none",
            cached=False, license="edge-tts-unverified", commercial_allowed=False, warnings=warnings,
        )


class ElevenLabsTTSProvider(TTSProvider):
    """ElevenLabs REST adapter using /with-timestamps for real word alignment."""

    name = "elevenlabs"
    capabilities = ProviderCapabilities(
        supports_word_timestamps=True,
        supports_emotion_controls=True,
        supports_dialect_voices=True,
        requires_api_key=True,
        license_status="subscription-dependent",
    )

    def __init__(self, api_key: Optional[str] = None, model_id: Optional[str] = None,
                 transport=None, timeout: int = 120):
        self.api_key = api_key or os.environ.get("ELEVENLABS_API_KEY")
        self.model_id = model_id or default_elevenlabs_model("eleven_multilingual_v2")
        self.transport = transport or UrlLibTransport()
        self.timeout = timeout

    def synthesize(self, text: str, profile: VoiceProfile, cache_dir: str,
                   source_file: Optional[str] = None) -> SynthesisResult:
        profile.validate()
        if not self.api_key:
            raise ProviderConfigurationError("Set ELEVENLABS_API_KEY before using ElevenLabsTTSProvider")
        cleaned = prepare_arabic_speech(text) if profile.language == "ar" else clean_arabic_tts(text)
        key = _cache_key(self.name, cleaned, profile)
        cache_path = Path(cache_dir)
        cache_path.mkdir(parents=True, exist_ok=True)
        mp3_path = cache_path / ("%s.mp3" % key)
        meta_path = cache_path / ("%s.timings.json" % key)
        if mp3_path.is_file() and meta_path.is_file():
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            dur = meta.get("duration_seconds")
            if dur is None:
                dur = len(decode_audio_pcm(str(mp3_path))) / float(DEFAULT_SAMPLE_RATE)
            return SynthesisResult(
                provider=self.name, voice_id=profile.voice_id, text=cleaned,
                audio_path=str(mp3_path.resolve()), duration_seconds=round(float(dur), 4),
                sample_rate=DEFAULT_SAMPLE_RATE,
                word_timings=[WordTiming(**item) for item in meta.get("word_timings", [])],
                timing_source=meta.get("timing_source", "provider_alignment"),
                cached=True, license=profile.license, commercial_allowed=profile.commercial_allowed,
            )

        style_val = float(OPTIMAL_ARABIC_ELEVENLABS_SETTINGS["style"]) if profile.language == "ar" else (
            0.45 if profile.emotion in ("excited", "angry", "happy") else 0.14
        )
        stab_val = float(OPTIMAL_ARABIC_ELEVENLABS_SETTINGS["stability"]) if profile.language == "ar" and profile.stability == 0.55 else profile.stability
        sim_val = float(OPTIMAL_ARABIC_ELEVENLABS_SETTINGS["similarity_boost"]) if profile.language == "ar" and profile.similarity_boost == 0.78 else profile.similarity_boost
        body = {
            "text": cleaned,
            "model_id": profile.metadata.get("model_id", self.model_id),
            "voice_settings": {
                "stability": stab_val,
                "similarity_boost": sim_val,
                "style": float(profile.metadata.get("style", style_val)),
                "use_speaker_boost": True,
            },
        }
        url = "https://api.elevenlabs.io/v1/text-to-speech/%s/with-timestamps?output_format=mp3_44100_128" % profile.voice_id
        raw = self.transport.request("POST", url, headers={
            "xi-api-key": self.api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }, body=body, timeout=self.timeout)
        try:
            data = json.loads(raw.decode("utf-8"))
            audio_bytes = base64.b64decode(data["audio_base64"], validate=True)
        except (AttributeError, UnicodeDecodeError, json.JSONDecodeError, KeyError, ValueError) as exc:
            raise ProviderError("ElevenLabs with-timestamps returned malformed response") from exc
        alignment = data.get("normalized_alignment") or data.get("alignment") or {}
        word_timings = word_timings_from_character_alignment(alignment)
        tmp = str(mp3_path) + ".part"
        with open(tmp, "wb") as stream:
            stream.write(audio_bytes)
        os.replace(tmp, str(mp3_path))
        duration = (word_timings[-1].end if word_timings else None)
        if ffmpeg_path():
            try:
                duration = len(decode_audio_pcm(str(mp3_path))) / float(DEFAULT_SAMPLE_RATE)
            except ValidationError:
                # Keep alignment duration when transport fixture supplies non-audio stub bytes in unit tests.
                pass
        meta = {
            "duration_seconds": duration or 0.0,
            "word_timings": [w.to_dict() for w in word_timings],
            "timing_source": "provider_alignment" if word_timings else "none",
        }
        meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        return SynthesisResult(
            provider=self.name, voice_id=profile.voice_id, text=cleaned,
            audio_path=str(mp3_path.resolve()), duration_seconds=round(float(duration or 0.0), 4),
            sample_rate=DEFAULT_SAMPLE_RATE, word_timings=word_timings,
            timing_source=meta["timing_source"], cached=False,
            license=profile.license, commercial_allowed=profile.commercial_allowed,
        )


class OpenRouterTTSProvider(TTSProvider):
    """OpenRouter audio/speech adapter without word-level timestamp claims."""

    name = "openrouter"
    capabilities = ProviderCapabilities(
        supports_word_timestamps=False,
        supports_emotion_controls=False,
        supports_dialect_voices=True,
        requires_api_key=True,
        license_status="provider-dependent",
    )

    def __init__(self, api_key: Optional[str] = None, model: str = "elevenlabs/eleven-v3",
                 transport=None, timeout: int = 120):
        self.api_key = api_key or os.environ.get("OPENROUTER_API_KEY")
        self.model = model
        self.transport = transport or UrlLibTransport()
        self.timeout = timeout

    def synthesize(self, text: str, profile: VoiceProfile, cache_dir: str,
                   source_file: Optional[str] = None) -> SynthesisResult:
        profile.validate()
        if not self.api_key:
            raise ProviderConfigurationError("Set OPENROUTER_API_KEY before using OpenRouterTTSProvider")
        warnings = []
        if profile.emotion and profile.emotion != "neutral":
            warnings.append("openrouter audio/speech adapter does not expose emotion controls")
        cleaned = prepare_arabic_speech(text) if profile.language == "ar" else clean_arabic_tts(text)
        key = _cache_key(self.name, cleaned, profile)
        cache_path = Path(cache_dir)
        cache_path.mkdir(parents=True, exist_ok=True)
        mp3_path = cache_path / ("%s.mp3" % key)
        if not mp3_path.is_file():
            audio_bytes = self.transport.request(
                "POST", "https://openrouter.ai/api/v1/audio/speech",
                headers={"Authorization": "Bearer " + self.api_key, "Content-Type": "application/json"},
                body={"model": profile.metadata.get("model", self.model), "voice": profile.voice_id,
                      "input": cleaned, "response_format": "mp3"},
                timeout=self.timeout,
            )
            tmp = str(mp3_path) + ".part"
            with open(tmp, "wb") as stream:
                stream.write(audio_bytes)
            os.replace(tmp, str(mp3_path))
        duration = 0.0
        timings: List[WordTiming] = []
        if ffmpeg_path():
            try:
                pcm = decode_audio_pcm(str(mp3_path))
                duration = len(pcm) / float(DEFAULT_SAMPLE_RATE)
                timings = estimate_word_timings_from_pcm(cleaned, pcm, DEFAULT_SAMPLE_RATE)
            except ValidationError:
                pass
        return SynthesisResult(
            provider=self.name, voice_id=profile.voice_id, text=cleaned,
            audio_path=str(mp3_path.resolve()), duration_seconds=round(duration, 4),
            sample_rate=DEFAULT_SAMPLE_RATE, word_timings=timings,
            timing_source="acoustic_energy_estimate" if timings else "none",
            cached=False, license=profile.license, commercial_allowed=profile.commercial_allowed,
            warnings=warnings,
        )


@dataclass
class AudioAsset:
    id: str
    kind: str  # music | sfx | ambience
    source: str
    license: str
    commercial_allowed: bool
    path: Optional[str] = None
    mood: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


def synthesize_procedural_sfx(name: str, sample_rate: int = DEFAULT_SAMPLE_RATE,
                              duration: Optional[float] = None) -> np.ndarray:
    """Original procedural studio sound effects (no third-party samples)."""
    key = (name or "").strip().lower()
    if key == "pop":
        dur = float(duration or 0.14)
        t = np.linspace(0, dur, int(sample_rate * dur), endpoint=False)
        freq = 560.0 * np.exp(-20.0 * t) + 150.0
        sig = 0.65 * np.sin(2 * np.pi * np.cumsum(freq) / sample_rate) * np.exp(-26.0 * t)
        sig += 0.18 * np.sin(2 * np.pi * 1100.0 * t) * np.exp(-42.0 * t)
        return np.tanh(sig).astype(np.float32)
    if key == "whoosh":
        dur = float(duration or 0.40)
        n = int(sample_rate * dur)
        rng = np.random.default_rng(7)
        noise = rng.standard_normal(n).astype(np.float32)
        env = np.sin(np.linspace(0, np.pi, n)) ** 2.2
        # Sweeping moving-average smoothness + subtle low tonal air rush.
        kernel = np.hanning(31).astype(np.float32)
        kernel /= kernel.sum()
        air = np.convolve(noise, kernel, mode="same")
        t = np.linspace(0, dur, n, endpoint=False)
        sub_sweep = 0.18 * np.sin(2 * np.pi * np.cumsum(90.0 + 180.0 * env) / sample_rate)
        return (np.clip((air * 1.15 + sub_sweep) * env * 0.58, -1.0, 1.0)).astype(np.float32)
    if key == "chime":
        dur = float(duration or 0.65)
        t = np.linspace(0, dur, int(sample_rate * dur), endpoint=False)
        attack = np.minimum(1.0, t / 0.008)
        sig = (
            0.34 * np.sin(2 * np.pi * 783.99 * t) * np.exp(-4.8 * t)
            + 0.24 * np.sin(2 * np.pi * 1174.66 * t) * np.exp(-5.6 * t)
            + 0.16 * np.sin(2 * np.pi * 1567.98 * t) * np.exp(-7.5 * t)
        ) * attack
        return np.tanh(sig).astype(np.float32)
    if key in ("boom", "impact"):
        dur = float(duration or 0.55)
        n = int(sample_rate * dur)
        t = np.linspace(0, dur, n, endpoint=False)
        freq = 135.0 * np.exp(-7.5 * t) + 38.0
        sub = 0.78 * np.sin(2 * np.pi * np.cumsum(freq) / sample_rate) * np.exp(-4.8 * t)
        rng = np.random.default_rng(19)
        hit = rng.standard_normal(n).astype(np.float32) * np.exp(-28.0 * t) * 0.22
        return np.tanh(sub + hit).astype(np.float32)
    if key == "riser":
        dur = float(duration or 0.85)
        n = int(sample_rate * dur)
        t = np.linspace(0, dur, n, endpoint=False)
        ramp = (t / max(0.001, dur)) ** 2.0
        rng = np.random.default_rng(11)
        air = np.convolve(rng.standard_normal(n).astype(np.float32), np.hanning(21) / np.hanning(21).sum(), mode="same")
        tone = np.sin(2 * np.pi * np.cumsum(140.0 + 520.0 * ramp) / sample_rate) * 0.35
        return np.tanh((air * 0.45 + tone) * ramp * 0.65).astype(np.float32)
    if key == "coin":
        dur = float(duration or 0.36)
        t = np.linspace(0, dur, int(sample_rate * dur), endpoint=False)
        rng = np.random.default_rng(13)
        hit = rng.standard_normal(len(t)).astype(np.float32) * np.exp(-140.0 * t) * 0.14
        s1 = (0.7 * np.sin(2 * np.pi * 1568.0 * t) + 0.4 * np.sin(2 * np.pi * 2349.0 * t)) * np.exp(-18.0 * t)
        t2 = np.maximum(0.0, t - 0.04)
        m2 = (t >= 0.04).astype(np.float32)
        s2 = m2 * (0.55 * np.sin(2 * np.pi * 2093.0 * t2) + 0.25 * np.sin(2 * np.pi * 3136.0 * t2)) * np.exp(-14.0 * t2)
        return np.tanh((s1 + s2) * 0.42 + hit).astype(np.float32)
    if key == "notify":
        dur = float(duration or 0.55)
        t = np.linspace(0, dur, int(sample_rate * dur), endpoint=False)
        s1 = np.sin(2 * np.pi * 880.0 * t) * np.exp(-14.0 * t)
        t2 = np.maximum(0.0, t - 0.105)
        m2 = (t >= 0.105).astype(np.float32)
        s2 = m2 * (np.sin(2 * np.pi * 1318.5 * t2) + 0.3 * np.sin(2 * np.pi * 2637.0 * t2)) * np.exp(-8.5 * t2)
        return np.tanh(0.32 * (s1 + s2)).astype(np.float32)
    if key == "page_turn":
        dur = float(duration or 0.32)
        n = int(sample_rate * dur)
        t = np.linspace(0, dur, n, endpoint=False)
        rng = np.random.default_rng(43)
        rustle = rng.standard_normal(n).astype(np.float32)
        k = np.hanning(15).astype(np.float32)
        k /= k.sum()
        soft = np.convolve(rustle, k, mode="same")
        env = np.sin(np.pi * t / max(0.001, dur)) ** 1.6
        return np.clip(soft * env * 0.55, -1.0, 1.0).astype(np.float32)
    if key == "radar_ping":
        dur = float(duration or 0.90)
        t = np.linspace(0, dur, int(sample_rate * dur), endpoint=False)
        p1 = (np.sin(2 * np.pi * 1180.0 * t) + 0.28 * np.sin(2 * np.pi * 2360.0 * t)) * np.exp(-7.0 * t)
        t2 = np.maximum(0.0, t - 0.26)
        m2 = (t >= 0.26).astype(np.float32)
        p2 = m2 * 0.42 * np.sin(2 * np.pi * 1180.0 * t2) * np.exp(-6.0 * t2)
        attack = np.minimum(1.0, t / 0.006)
        return np.tanh(0.32 * (p1 + p2) * attack).astype(np.float32)
    raise ValidationError("Unknown procedural SFX: %s" % name)


def apply_subtle_reverb_stereo(
    stereo: np.ndarray,
    sample_rate: int = DEFAULT_SAMPLE_RATE,
    mix: float = 0.14,
    decay: float = 0.38,
) -> np.ndarray:
    """Apply lush, decorrelated stereo early-reflection room tail (pure NumPy, zero deps)."""
    arr = np.asarray(stereo, dtype=np.float32)
    if arr.ndim != 2 or arr.shape[1] != 2 or len(arr) < 16 or mix <= 0.0:
        return arr
    n = len(arr)
    wet = np.zeros_like(arr)
    # Prime-spaced L/R taps avoid metallic comb ringing
    taps = ((0.019, 0.023, 0.46), (0.037, 0.043, 0.34), (0.061, 0.067, 0.22), (0.097, 0.109, 0.14))
    for dl_s, dr_s, gain in taps:
        dl = int(dl_s * sample_rate)
        dr = int(dr_s * sample_rate)
        if 0 < dl < n:
            wet[dl:, 0] += arr[: n - dl, 0] * gain * (0.65 + 0.35 * decay)
        if 0 < dr < n:
            wet[dr:, 1] += arr[: n - dr, 1] * gain * (0.65 + 0.35 * decay)
    # Light smoothing on wet tail so reflections stay warm & silky
    k = np.hanning(9).astype(np.float32)
    k /= k.sum()
    wet[:, 0] = np.convolve(wet[:, 0], k, mode="same")
    wet[:, 1] = np.convolve(wet[:, 1], k, mode="same")
    out = arr * (1.0 - mix * 0.45) + wet * mix
    peak = float(np.abs(out).max()) if len(out) else 0.0
    if peak > 0.96:
        out *= 0.96 / peak
    return out.astype(np.float32)


def polish_voice_pcm(pcm: np.ndarray, sample_rate: int = DEFAULT_SAMPLE_RATE) -> np.ndarray:
    """Broadcast-grade pure-NumPy voice mastering chain for crystal-clear Arabic narration.

    Stages:
      1. DC offset removal + gentle high-pass (~80-100 Hz) to cut rumble & plosives.
      2. Subtle presence air tilt (~3 kHz) enhancing Arabic consonant articulation.
      3. Gentle soft-knee analog saturation & loudness evenness.
      4. Click-free 8ms linear fade-in/out.
    """
    x = np.asarray(pcm, dtype=np.float32).copy()
    if len(x) < 32:
        return x
    x -= float(np.mean(x))
    # 1) Gentle high-pass by subtracting low-frequency moving average baseline
    hp_win = max(5, int(sample_rate / 180) | 1)
    hp_k = np.ones(hp_win, dtype=np.float32) / float(hp_win)
    x = x - np.convolve(x, hp_k, mode="same")
    # 2) Subtle presence tilt for crisp Arabic sibilants/consonants
    lp_win = max(5, int(sample_rate / 3600) | 1)
    lp_k = np.hanning(lp_win).astype(np.float32)
    lp_k /= lp_k.sum()
    low_body = np.convolve(x, lp_k, mode="same")
    x = x + 0.14 * (x - low_body)
    # 3) Soft-knee gentle warmth compression & peak protection
    peak = float(np.max(np.abs(x))) or 1.0
    x = np.tanh((x / peak) * 1.18) * 0.90
    # 4) Click-free micro fades
    fade = min(len(x) // 4, int(sample_rate * 0.008))
    if fade > 1:
        ramp = np.linspace(0.0, 1.0, fade, dtype=np.float32)
        x[:fade] *= ramp
        x[-fade:] *= ramp[::-1]
    return x.astype(np.float32)


def synthesize_procedural_music(duration_seconds: float, mood: str = "calm",
                                sample_rate: int = DEFAULT_SAMPLE_RATE) -> np.ndarray:
    """Original evolving procedural studio underscore bed (CC0, multi-voice progressions)."""
    if duration_seconds <= 0:
        raise ValidationError("Music duration must be positive")
    n = int(round(duration_seconds * sample_rate))
    t = np.arange(n, dtype=np.float32) / float(sample_rate)
    key = (mood or "calm").lower()

    progressions = {
        "calm": (
            [(220.0, 261.63, 329.63), (174.61, 220.0, 261.63), (196.0, 246.94, 293.66), (164.81, 196.0, 246.94)],
            4.0, 0.35, False,
        ),
        "documentary": (
            [(146.83, 220.0, 261.63), (130.81, 196.0, 246.94), (116.54, 174.61, 220.0), (146.83, 220.0, 261.63)],
            4.5, 0.25, False,
        ),
        "upbeat": (
            [(261.63, 329.63, 392.0), (220.0, 261.63, 329.63), (174.61, 220.0, 261.63), (196.0, 246.94, 293.66)],
            2.0, 1.8, True,
        ),
        "commercial": (
            [(261.63, 329.63, 392.0, 493.88), (220.0, 261.63, 329.63, 392.0),
             (174.61, 220.0, 261.63, 329.63), (196.0, 246.94, 293.66, 392.0)],
            2.5, 1.6, True,
        ),
        "cinematic": (
            [(130.81, 196.0, 261.63, 311.13), (116.54, 174.61, 233.08, 293.66),
             (103.83, 155.56, 207.65, 261.63), (116.54, 174.61, 233.08, 349.23)],
            4.0, 0.5, False,
        ),
        "luxury": (
            [(164.81, 246.94, 311.13, 392.0), (146.83, 220.0, 277.18, 329.63),
             (130.81, 196.0, 246.94, 329.63), (123.47, 185.0, 246.94, 369.99)],
            3.5, 0.4, False,
        ),
        "tense": (
            [(130.81, 155.56, 196.0), (123.47, 155.56, 185.0)],
            3.0, 1.2, False,
        ),
    }
    chords, bar_s, pulse_hz, has_hat = progressions.get(key, progressions["calm"])
    bed = np.zeros(n, dtype=np.float32)

    # Soft crossfaded harmonic pad across chord progression.
    bar_n = max(1, int(bar_s * sample_rate))
    num_bars = int(np.ceil(n / float(bar_n)))
    xfade_n = min(bar_n // 4, int(0.45 * sample_rate))
    for b in range(num_bars):
        chord = chords[b % len(chords)]
        i0 = b * bar_n
        i1 = min(n, i0 + bar_n)
        seg_n = i1 - i0
        if seg_n <= 0:
            continue
        ts = np.arange(seg_n, dtype=np.float32) / float(sample_rate)
        # Warm slightly detuned pad + sub-bass root octave below.
        pad = np.zeros(seg_n, dtype=np.float32)
        for f in chord:
            pad += 0.045 * np.sin(2 * np.pi * f * ts)
            pad += 0.020 * np.sin(2 * np.pi * (f * 1.003) * ts)
            pad += 0.012 * np.sin(2 * np.pi * (f * 2.0) * ts)
        root_f = chord[0] * 0.5
        pad += 0.055 * np.sin(2 * np.pi * root_f * ts)
        # Delicate arpeggiated shimmer note per half-beat.
        arp_step = max(0.22, bar_s / (len(chord) * 2.0))
        note_idx = (np.floor(ts / arp_step).astype(np.int32)) % len(chord)
        local_t = np.mod(ts, arp_step)
        arp_env = np.exp(-5.5 * local_t / arp_step) * np.minimum(1.0, local_t / 0.015)
        arp_freqs = np.array([chord[k] * 2.0 for k in range(len(chord))], dtype=np.float32)[note_idx]
        pad += 0.022 * np.sin(2 * np.pi * arp_freqs * ts) * arp_env
        # Smooth bar envelope to prevent clicks between chord changes.
        env = np.ones(seg_n, dtype=np.float32)
        ef = min(xfade_n, seg_n // 2)
        if ef > 0:
            if b > 0:
                env[:ef] = np.linspace(0.25, 1.0, ef, dtype=np.float32)
            env[-ef:] = np.linspace(1.0, 0.25, ef, dtype=np.float32)
        bed[i0:i1] += pad * env

    # Gentle rhythmic sidechain-feel breathing.
    breath = 0.80 + 0.20 * np.sin(2 * np.pi * pulse_hz * t)
    bed *= breath.astype(np.float32)

    # Subtle soft percussive pulse for upbeat/commercial beds.
    if has_hat:
        step_s = 0.5 / max(0.5, pulse_hz / 1.0)
        rng = np.random.default_rng(29)
        pos = 0.0
        while pos < duration_seconds:
            s0 = int(pos * sample_rate)
            h_n = min(n - s0, int(0.038 * sample_rate))
            if h_n > 4:
                ht = np.linspace(0, h_n / float(sample_rate), h_n, endpoint=False)
                tick = rng.standard_normal(h_n).astype(np.float32) * np.exp(-75.0 * ht) * 0.024
                bed[s0:s0 + h_n] += tick
            pos += max(0.25, step_s)

    # Gentle soft saturation & head/tail fade.
    bed = np.tanh(bed * 1.15).astype(np.float32) * 0.72
    fade = min(n // 4, int(0.30 * sample_rate))
    if fade > 0:
        bed[:fade] *= np.linspace(0.0, 1.0, fade, dtype=np.float32)
        bed[-fade:] *= np.linspace(1.0, 0.0, fade, dtype=np.float32)
    return bed


def synthesize_procedural_sfx_stereo(name: str, sample_rate: int = DEFAULT_SAMPLE_RATE,
                                     duration: Optional[float] = None) -> np.ndarray:
    """Stereo (N, 2) procedural studio SFX with natural L/R width and sweep panning."""
    mono = synthesize_procedural_sfx(name, sample_rate=sample_rate, duration=duration)
    n = len(mono)
    key = (name or "").strip().lower()
    if key == "whoosh":
        # Pan air sweep smoothly left-to-right (constant-power curve).
        pan = np.linspace(0.25, 0.75, n, dtype=np.float32)
        left = mono * np.cos(pan * (np.pi / 2.0)) * 1.15
        right = mono * np.sin(pan * (np.pi / 2.0)) * 1.15
        return np.stack([left, right], axis=1).astype(np.float32)
    if key == "chime":
        # Gentle stereo shimmer delay on the right channel (11 ms Haas width).
        shift = min(n // 4, max(1, int(0.011 * sample_rate)))
        right = np.zeros_like(mono)
        right[shift:] = mono[:-shift] * 0.96
        right[:shift] = mono[:shift] * 0.6
        return np.stack([mono, right], axis=1).astype(np.float32)
    if key == "riser":
        t = np.linspace(0.0, 1.0, n, dtype=np.float32)
        width = 0.5 + 0.35 * np.sin(2.0 * np.pi * 1.5 * t)
        left = mono * np.cos(width * (np.pi / 2.0)) * 1.1
        right = mono * np.sin(width * (np.pi / 2.0)) * 1.1
        return apply_subtle_reverb_stereo(np.stack([left, right], axis=1).astype(np.float32), sample_rate=sample_rate, mix=0.18)
    raw_st = np.stack([mono, mono], axis=1).astype(np.float32)
    if key in ("boom", "impact", "coin", "notify", "radar_ping"):
        return apply_subtle_reverb_stereo(raw_st, sample_rate=sample_rate, mix=0.16)
    return raw_st


def synthesize_procedural_music_stereo(duration_seconds: float, mood: str = "calm",
                                       sample_rate: int = DEFAULT_SAMPLE_RATE) -> np.ndarray:
    """True stereo (N, 2) procedural studio underscore bed (centered mono-safe sub + wide warm pads)."""
    base = synthesize_procedural_music(duration_seconds, mood=mood, sample_rate=sample_rate)
    n = len(base)
    t = np.arange(n, dtype=np.float32) / float(sample_rate)
    # Gentle warm smoothing leaves mid-high vocal pocket clear for Arabic speech
    warm_k = np.hanning(7).astype(np.float32)
    warm_k /= warm_k.sum()
    base = np.convolve(base, warm_k, mode="same")
    # Subtle Haas + slow auto-pan harmonic shimmer layer on L/R sides for cinema width.
    shift = min(n // 8, max(1, int(0.017 * sample_rate)))
    delayed = np.zeros_like(base)
    delayed[shift:] = base[:-shift]
    side_lfo = 0.14 * np.sin(2.0 * np.pi * 0.22 * t)
    # Keep ~80% centered energy (mono-safe) + 20% lush side spread.
    left = base * (0.88 + side_lfo) + delayed * 0.18
    right = base * (0.88 - side_lfo) - delayed * 0.04 + np.roll(base, min(n - 1, shift * 2)) * 0.14
    stereo = np.stack([left, right], axis=1)
    # Zero out wrapped roll samples at head.
    head = min(n, shift * 2)
    if head > 0:
        stereo[:head, 1] = stereo[:head, 0]
    stereo = apply_subtle_reverb_stereo(stereo, sample_rate=sample_rate, mix=0.14, decay=0.45)
    fade = min(n // 4, int(0.30 * sample_rate))
    if fade > 0:
        ramp = np.linspace(0.0, 1.0, fade, dtype=np.float32)[:, None]
        stereo[:fade] *= ramp
        stereo[-fade:] *= ramp[::-1]
    peak = float(np.abs(stereo).max())
    if peak > 0.92:
        stereo *= 0.92 / peak
    return stereo.astype(np.float32)


def write_wav_auto(path: str, samples: np.ndarray, sample_rate: int = DEFAULT_SAMPLE_RATE) -> str:
    """Write either 1D mono (N,) or 2D stereo (N, 2) float32 PCM samples cleanly."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    arr = np.asarray(samples, dtype=np.float32)
    channels = 1 if arr.ndim == 1 else arr.shape[1]
    pcm = (np.clip(arr, -1.0, 1.0) * 32767.0).astype("<i2")
    with wave.open(path, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm.tobytes())
    return os.path.abspath(path)


class MusicSfxRegistry:
    """Track music and SFX assets alongside required source/license provenance."""

    def __init__(self):
        self.assets: Dict[str, AudioAsset] = {
            "sfx:pop": AudioAsset("sfx:pop", "sfx", "allskill-procedural", "CC0-original", True),
            "sfx:whoosh": AudioAsset("sfx:whoosh", "sfx", "allskill-procedural", "CC0-original", True),
            "sfx:chime": AudioAsset("sfx:chime", "sfx", "allskill-procedural", "CC0-original", True),
            "sfx:boom": AudioAsset("sfx:boom", "sfx", "allskill-procedural", "CC0-original", True),
            "sfx:impact": AudioAsset("sfx:impact", "sfx", "allskill-procedural", "CC0-original", True),
            "sfx:riser": AudioAsset("sfx:riser", "sfx", "allskill-procedural", "CC0-original", True),
            "sfx:coin": AudioAsset("sfx:coin", "sfx", "allskill-procedural", "CC0-original", True),
            "sfx:notify": AudioAsset("sfx:notify", "sfx", "allskill-procedural", "CC0-original", True),
            "sfx:page_turn": AudioAsset("sfx:page_turn", "sfx", "allskill-procedural", "CC0-original", True),
            "sfx:radar_ping": AudioAsset("sfx:radar_ping", "sfx", "allskill-procedural", "CC0-original", True),
            "music:calm": AudioAsset("music:calm", "music", "allskill-procedural", "CC0-original", True, mood="calm"),
            "music:documentary": AudioAsset("music:documentary", "music", "allskill-procedural", "CC0-original", True, mood="documentary"),
            "music:upbeat": AudioAsset("music:upbeat", "music", "allskill-procedural", "CC0-original", True, mood="upbeat"),
            "music:commercial": AudioAsset("music:commercial", "music", "allskill-procedural", "CC0-original", True, mood="commercial"),
            "music:cinematic": AudioAsset("music:cinematic", "music", "allskill-procedural", "CC0-original", True, mood="cinematic"),
            "music:luxury": AudioAsset("music:luxury", "music", "allskill-procedural", "CC0-original", True, mood="luxury"),
            "music:tense": AudioAsset("music:tense", "music", "allskill-procedural", "CC0-original", True, mood="tense"),
        }

    def register_file(self, asset_id: str, kind: str, path: str, source: str, license: str,
                      commercial_allowed: bool, mood: Optional[str] = None) -> AudioAsset:
        if not source.strip() or not license.strip():
            raise ValidationError("Audio asset requires explicit source and license metadata")
        if not os.path.isfile(path):
            raise ValidationError("Audio asset file does not exist: %s" % path)
        asset = AudioAsset(asset_id, kind, source, license, bool(commercial_allowed),
                           path=os.path.abspath(path), mood=mood)
        self.assets[asset_id] = asset
        return asset

    def license_report(self) -> List[Dict[str, Any]]:
        return [asdict(item) for item in self.assets.values()]


@dataclass
class AudioMixClip:
    id: str
    role: str  # voice | sfx | music | ambience
    start: float
    samples: np.ndarray
    gain_db: float = 0.0
    priority: int = 0
    duck_under_voice: bool = True
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class LoudnessMetrics:
    integrated_lufs: Optional[float]
    loudness_range_lu: Optional[float]
    true_peak_dbtp: Optional[float]
    sample_peak_dbfs: Optional[float]
    raw_summary: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def measure_loudness(audio_path: str, executable: Optional[str] = None) -> LoudnessMetrics:
    """Measure integrated LUFS, LRA, True Peak (dBTP), and sample peak in one FFmpeg pass."""
    exe = executable or ffmpeg_path()
    if not exe:
        raise ValidationError("FFmpeg is required for loudness measurement")
    if not os.path.isfile(audio_path):
        raise ValidationError("Audio file does not exist: %s" % audio_path)
    proc = subprocess.run(
        [exe, "-hide_banner", "-i", audio_path, "-af", "ebur128=peak=true,volumedetect", "-f", "null", "-"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=180,
    )
    log = proc.stderr or proc.stdout
    if proc.returncode != 0:
        raise ValidationError("FFmpeg ebur128 failed: %s" % log[-800:])
    i_matches = re.findall(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", log)
    lra_matches = re.findall(r"LRA:\s*(-?\d+(?:\.\d+)?)\s*LU", log)
    tp_matches = re.findall(r"Peak:\s*(-?\d+(?:\.\d+)?)\s*dBFS", log)
    sp_match = re.search(r"max_volume:\s*(-?\d+(?:\.\d+)?)\s*dB", log)
    sample_peak = float(sp_match.group(1)) if sp_match else None
    return LoudnessMetrics(
        integrated_lufs=float(i_matches[-1]) if i_matches else None,
        loudness_range_lu=float(lra_matches[-1]) if lra_matches else None,
        true_peak_dbtp=float(tp_matches[-1]) if tp_matches else None,
        sample_peak_dbfs=sample_peak,
        raw_summary=log[-600:],
    )


def normalize_loudness(input_path: str, output_path: str, target_lufs: float = -14.0,
                       target_tp: float = -1.0, target_lra: float = 11.0,
                       executable: Optional[str] = None,
                       two_pass: bool = False) -> LoudnessMetrics:
    """Apply FFmpeg EBU R128 loudnorm (optional exact two-pass linear mastering for short reels)."""
    exe = executable or ffmpeg_path()
    if not exe:
        raise ValidationError("FFmpeg is required for loudness normalization")
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    if two_pass:
        probe_af = "loudnorm=I=%.2f:TP=%.2f:LRA=%.2f:print_format=json" % (target_lufs, target_tp, target_lra)
        p1 = subprocess.run(
            [exe, "-hide_banner", "-i", input_path, "-af", probe_af, "-f", "null", "-"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=180,
        )
        m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", p1.stderr or p1.stdout, re.DOTALL)
        if p1.returncode == 0 and m:
            try:
                stats = json.loads(m.group(0))
                if all(k in stats for k in ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")):
                    af = (
                        "loudnorm=I=%.2f:TP=%.2f:LRA=%.2f:measured_I=%s:measured_TP=%s:"
                        "measured_LRA=%s:measured_thresh=%s:offset=%s:linear=true"
                        % (
                            target_lufs, target_tp, target_lra,
                            stats["input_i"], stats["input_tp"], stats["input_lra"],
                            stats["input_thresh"], stats["target_offset"],
                        )
                    )
                else:
                    af = "loudnorm=I=%.2f:TP=%.2f:LRA=%.2f" % (target_lufs, target_tp, target_lra)
            except json.JSONDecodeError:
                af = "loudnorm=I=%.2f:TP=%.2f:LRA=%.2f" % (target_lufs, target_tp, target_lra)
        else:
            af = "loudnorm=I=%.2f:TP=%.2f:LRA=%.2f" % (target_lufs, target_tp, target_lra)
    else:
        af = "loudnorm=I=%.2f:TP=%.2f:LRA=%.2f" % (target_lufs, target_tp, target_lra)
    proc = subprocess.run(
        [exe, "-hide_banner", "-loglevel", "error", "-y", "-i", input_path, "-af", af,
         "-ar", str(DEFAULT_SAMPLE_RATE), output_path],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=180,
    )
    if proc.returncode != 0:
        raise ValidationError("FFmpeg loudnorm failed: %s" % proc.stderr[-800:])
    return measure_loudness(output_path, executable=exe)


def measure_sync_offset_ms(pcm: np.ndarray, expected_onset_sec: float,
                           sample_rate: int = DEFAULT_SAMPLE_RATE,
                           threshold: float = 0.02) -> Optional[float]:
    """Return onset offset in milliseconds relative to expected_onset_sec."""
    if len(pcm) == 0:
        return None
    hop = max(1, int(sample_rate * 0.005))
    rms = np.array([float(np.sqrt(np.mean(pcm[i:i + hop] ** 2))) for i in range(0, len(pcm), hop)])
    hits = np.where(rms >= threshold)[0]
    if len(hits) == 0:
        return None
    detected_sec = float(hits[0]) * hop / float(sample_rate)
    return round((detected_sec - expected_onset_sec) * 1000.0, 2)


class AudioMixer:
    """Priority-aware multi-track mixer with smooth voice-triggered ducking."""

    ROLE_PRIORITY = {"voice": 30, "sfx": 20, "music": 10, "ambience": 5}

    def __init__(self, sample_rate: int = DEFAULT_SAMPLE_RATE, duck_db: float = -12.0,
                 attack_ms: float = 90.0, release_ms: float = 220.0, peak_limit: float = 0.92):
        self.sample_rate = sample_rate
        self.duck_linear = float(10.0 ** (duck_db / 20.0))
        self.attack_samples = max(1, int(sample_rate * attack_ms / 1000.0))
        self.release_samples = max(1, int(sample_rate * release_ms / 1000.0))
        self.peak_limit = peak_limit

    def mix(self, clips: Sequence[AudioMixClip], total_duration: float,
            allow_voice_overlap: bool = True) -> Tuple[np.ndarray, Dict[str, Any]]:
        if total_duration <= 0:
            raise ValidationError("Audio mix duration must be positive")
        n = max(1, int(round(total_duration * self.sample_rate)))
        voice_bus = np.zeros(n, dtype=np.float32)
        duck_bus = np.zeros(n, dtype=np.float32)
        direct_bus = np.zeros(n, dtype=np.float32)
        voice_mask = np.zeros(n, dtype=np.float32)
        overlap_warnings: List[str] = []
        voice_windows: List[Tuple[float, float, str]] = []

        ordered = sorted(clips, key=lambda c: (self.ROLE_PRIORITY.get(c.role, 0) + c.priority, c.start))
        for clip in ordered:
            start_i = int(round(max(0.0, clip.start) * self.sample_rate))
            if start_i >= n or len(clip.samples) == 0:
                continue
            seg_len = min(len(clip.samples), n - start_i)
            gain = float(10.0 ** (clip.gain_db / 20.0))
            seg = clip.samples[:seg_len].astype(np.float32) * gain
            end_i = start_i + seg_len
            if clip.role == "voice":
                clip_end = clip.start + seg_len / float(self.sample_rate)
                for prev_s, prev_e, prev_id in voice_windows:
                    if clip.start < prev_e - 0.02 and clip_end > prev_s + 0.02:
                        msg = "voice overlap between %s and %s" % (prev_id, clip.id)
                        if not allow_voice_overlap:
                            raise ValidationError(msg)
                        overlap_warnings.append(msg)
                voice_windows.append((clip.start, clip_end, clip.id))
                voice_bus[start_i:end_i] += seg
                voice_mask[start_i:end_i] = 1.0
            elif clip.duck_under_voice:
                duck_bus[start_i:end_i] += seg
            else:
                direct_bus[start_i:end_i] += seg

        # Build smooth ducking gain envelope around voice windows.
        gain_env = np.ones(n, dtype=np.float32)
        if np.any(voice_mask > 0):
            active = np.where(voice_mask > 0)[0]
            # Group contiguous active voice spans.
            splits = np.where(np.diff(active) > 1)[0] + 1
            for group in np.split(active, splits):
                i0, i1 = int(group[0]), int(group[-1]) + 1
                gain_env[i0:i1] = np.minimum(gain_env[i0:i1], self.duck_linear)
                a0 = max(0, i0 - self.attack_samples)
                if i0 > a0:
                    gain_env[a0:i0] = np.minimum(
                        gain_env[a0:i0],
                        np.linspace(1.0, self.duck_linear, i0 - a0, dtype=np.float32),
                    )
                r1 = min(n, i1 + self.release_samples)
                if r1 > i1:
                    gain_env[i1:r1] = np.minimum(
                        gain_env[i1:r1],
                        np.linspace(self.duck_linear, 1.0, r1 - i1, dtype=np.float32),
                    )

        combined = voice_bus + direct_bus + duck_bus * gain_env
        peak = float(np.max(np.abs(combined))) if len(combined) else 0.0
        scaled = False
        if peak > self.peak_limit:
            combined = combined * (self.peak_limit / peak)
            scaled = True
        diagnostics = {
            "sample_rate": self.sample_rate,
            "duration_seconds": round(n / float(self.sample_rate), 4),
            "peak_before_limit": round(peak, 4),
            "peak_limited": scaled,
            "duck_min_gain": round(float(np.min(gain_env)), 4),
            "voice_overlaps": overlap_warnings,
            "clips_mixed": len(clips),
        }
        return combined, diagnostics
