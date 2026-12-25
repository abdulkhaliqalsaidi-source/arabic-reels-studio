"""Broadcast motion graphics helpers: kinetic Arabic captions and cut-synced SFX."""

from __future__ import annotations

import os
import wave
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from .audio_engine import synthesize_procedural_sfx, synthesize_procedural_sfx_stereo
from .subtitles import SubtitleCue, WordTiming
from .timeline import Clip, Keyframe, Project, Track, TrackKind, TransitionKind


def _write_wav_pcm(path: str, samples: np.ndarray, sample_rate: int = 48000) -> str:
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


def estimate_word_timings(cue: SubtitleCue) -> List[WordTiming]:
    """Use real word_timings when supplied, otherwise distribute cue duration by word weight."""
    if cue.word_timings:
        return list(cue.word_timings)
    words = [w for w in cue.text.split() if w.strip()]
    if not words:
        return []
    weights = [max(1.0, len(w) * 0.8 + (1.2 if any(ch in w for ch in ".,،؛:!؟…") else 0.0)) for w in words]
    total_w = sum(weights)
    dur = max(0.2, cue.end - cue.start)
    cursor = cue.start
    out: List[WordTiming] = []
    for idx, (word, wt) in enumerate(zip(words, weights)):
        span = dur * (wt / total_w)
        end_t = cue.end if idx == len(words) - 1 else (cursor + span)
        out.append(WordTiming(word=word, start=round(cursor, 3), end=round(max(cursor + 0.02, end_t), 3)))
        cursor = end_t
    return out


def build_kinetic_caption_clips(
    cues: Sequence[SubtitleCue],
    width: int,
    height: int,
    max_words_per_card: int = 4,
    accent_color: str = "#FFD43B",
    text_color: str = "#FFFFFF",
    background: str = "#0A0F1CD8",
    y_ratio: float = 0.75,
    font_size: Optional[int] = None,
    z_index: int = 40,
    track_id: str = "kinetic-captions",
) -> Track:
    """Build strictly non-overlapping animated Arabic/Latin word-highlighted caption clips."""
    scale = min(width, height) / 1080.0
    fs = int(font_size or max(20, round(44 * scale)))
    card_w = int(round(width * 0.86))
    card_h = int(round(max(fs * 3.4, height * 0.14)))
    card_x = (width - card_w) // 2
    card_y = int(round(height * y_ratio - card_h / 2))
    card_y = max(int(24 * scale), min(height - card_h - int(24 * scale), card_y))
    clips: List[Clip] = []
    counter = 0
    global_cursor = 0.0

    for cue in sorted(cues, key=lambda c: c.start):
        timings = estimate_word_timings(cue)
        if not timings:
            continue
        # Ensure contiguous, strictly non-overlapping spans inside [cue.start, cue.end].
        # If a cue packs many words into a very short hook (< 0.14s/word), advance at exact
        # proportional timestamps without inflating past the next word's start.
        cue_start = max(global_cursor, float(cue.start))
        cue_end = max(cue_start + 0.08, float(cue.end))
        span_total = cue_end - cue_start
        avg_per_word = span_total / len(timings)

        normalized: List[Tuple[str, float, float]] = []
        if avg_per_word < 0.085 and len(timings) > 1:
            step = span_total / len(timings)
            for idx, wt in enumerate(timings):
                ws = cue_start + idx * step
                we = cue_end if idx == len(timings) - 1 else (cue_start + (idx + 1) * step)
                normalized.append((wt.word, ws, we))
        else:
            t_cur = cue_start
            for idx, wt in enumerate(timings):
                raw_s = max(t_cur, float(wt.start))
                raw_e = cue_end if idx == len(timings) - 1 else min(cue_end, max(raw_s + 0.04, float(wt.end)))
                if raw_e <= raw_s:
                    continue
                normalized.append((wt.word, raw_s, raw_e))
                t_cur = raw_e

        for g_start in range(0, len(normalized), max(1, max_words_per_card)):
            group = normalized[g_start:g_start + max(1, max_words_per_card)]
            plain_words = [w for w, _, _ in group]
            for active_idx, (_word, ws, we) in enumerate(group):
                dur = round(we - ws, 3)
                if dur < 0.03:
                    continue
                marked = " ".join(
                    f"*{w}*" if i == active_idx else w
                    for i, w in enumerate(plain_words)
                )
                pop_t = min(0.08, dur * 0.40)
                kfs = (
                    {
                        "scale": [
                            Keyframe(0.0, 0.95, "ease_out_back"),
                            Keyframe(pop_t, 1.0, "ease_out_cubic"),
                        ]
                    }
                    if dur >= 0.09 else {}
                )
                clips.append(
                    Clip(
                        id=f"kin-{counter:04d}",
                        asset_id="",
                        start=round(ws, 3),
                        duration=dur,
                        x=card_x,
                        y=card_y,
                        width=card_w,
                        height=card_h,
                        z_index=z_index,
                        transition_in=TransitionKind.NONE,
                        transition_out=TransitionKind.NONE,
                        keyframes=kfs,
                        metadata={
                            "text": marked,
                            "style": "glass_card",
                            "font_size": fs,
                            "color": text_color,
                            "highlight_color": accent_color,
                            "background": background,
                            "corner_radius": max(10, int(round(24 * scale))),
                            "border_color": "#FFFFFF28",
                            "border_width": max(1, int(round(2 * scale))),
                            "shadow_blur": max(4, int(round(14 * scale))),
                            "shadow_color": "#00000090",
                            "stroke_color": "#05070D",
                            "stroke_width": max(1, int(round(2 * scale))),
                            "padding": max(10, int(round(22 * scale))),
                            "align": "center",
                            "valign": "center",
                            "layout_role": "caption",
                        },
                    )
                )
                counter += 1
                global_cursor = max(global_cursor, ws + dur)

    return Track(id=track_id, kind=TrackKind.TEXT, name="Kinetic Arabic Captions", clips=clips)


def build_cut_sfx_track(
    project: Project,
    asset_dir: str,
    sample_rate: int = 48000,
    gain_db: float = -15.0,
    stereo: bool = True,
) -> Tuple[Optional[Track], Dict[str, str]]:
    """Inspect visual scene cuts and synthesize crisp transition-matched stereo/mono SFX clips."""
    visual_tracks = [
        tr for tr in project.tracks
        if tr.enabled and tr.kind in (TrackKind.VIDEO, TrackKind.IMAGE, TrackKind.BACKGROUND)
    ]
    if not visual_tracks:
        return None, {}

    primary = max(visual_tracks, key=lambda tr: len(tr.clips))
    if len(primary.clips) < 2:
        return None, {}

    os.makedirs(asset_dir, exist_ok=True)
    kind_map = {
        TransitionKind.WHIP: "whoosh",
        TransitionKind.MOTION_BLUR: "whoosh",
        TransitionKind.SEAMLESS_ZOOM: "whoosh",
        TransitionKind.PARALLAX: "whoosh",
        TransitionKind.LIGHT_SWEEP: "chime",
        TransitionKind.MASK_REVEAL: "pop",
        TransitionKind.FOCUS: "chime",
        TransitionKind.CROSS_DISSOLVE: "whoosh",
        TransitionKind.FADE: "chime",
        TransitionKind.MATCH_CUT: "pop",
    }

    assets: Dict[str, str] = {}
    clips: List[Clip] = []
    cached_wavs: Dict[str, Tuple[str, float]] = {}

    for idx, sc in enumerate(sorted(primary.clips, key=lambda c: c.start)):
        if idx == 0 and sc.transition_in == TransitionKind.NONE:
            continue
        sfx_kind = kind_map.get(sc.transition_in, "whoosh" if idx > 0 else "chime")
        if sc.metadata.get("role") == "endcard":
            sfx_kind = "chime"
        elif sc.metadata.get("beat_role") == "cta":
            sfx_kind = "pop"
        if sfx_kind not in cached_wavs:
            dur = 0.42 if sfx_kind == "whoosh" else (0.55 if sfx_kind == "chime" else 0.18)
            suffix = "-st" if stereo else ""
            wav_path = os.path.join(asset_dir, f"sfx-{sfx_kind}{suffix}.wav")
            samples = (
                synthesize_procedural_sfx_stereo(sfx_kind, sample_rate=sample_rate, duration=dur)
                if stereo else
                synthesize_procedural_sfx(sfx_kind, sample_rate=sample_rate, duration=dur)
            )
            _write_wav_pcm(wav_path, samples, sample_rate=sample_rate)
            cached_wavs[sfx_kind] = (wav_path, float(samples.shape[0]) / sample_rate)
        wav_path, wav_dur = cached_wavs[sfx_kind]
        asset_id = f"auto-sfx-{sfx_kind}"
        assets[asset_id] = wav_path
        lead = 0.14 if sfx_kind == "whoosh" else 0.0
        start_at = max(0.0, round(sc.start - lead, 3))
        if start_at >= project.duration:
            continue
        clip_dur = min(wav_dur, project.duration - start_at)
        if clip_dur <= 0.05:
            continue
        clips.append(
            Clip(
                id=f"auto-sfx-{idx:02d}",
                asset_id=asset_id,
                start=start_at,
                duration=round(clip_dur, 3),
                gain_db=gain_db,
                metadata={"media_type": "audio", "sfx_kind": sfx_kind, "auto_generated": True, "stereo": stereo},
            )
        )

    if not clips:
        return None, {}
    return Track(id="auto-cut-sfx", kind=TrackKind.SOUND_EFFECTS, name="Auto Transition SFX", clips=clips), assets
