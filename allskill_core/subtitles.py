"""Shared Subtitle Engine supporting SRT/VTT, real word timings, and safe zones."""

from __future__ import annotations

import math
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .arabic import has_arabic
from .errors import ValidationError
from .export_profiles import get_export_profile
from .timeline import Clip, Track, TrackKind

_AR_DIAC_RE = re.compile(r"[\u064B-\u0652]")
_AR_LETTER_RE = re.compile(r"[\u0621-\u064A]")


@dataclass
class WordTiming:
    word: str
    start: float
    end: float
    source: str = "provider_alignment"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SubtitleCue:
    index: int
    start: float
    end: float
    text: str
    speaker: Optional[str] = None
    word_timings: List[WordTiming] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["word_timings"] = [item.to_dict() for item in self.word_timings]
        return data


def _format_timestamp(seconds: float, comma: bool) -> str:
    if not math.isfinite(seconds) or seconds < 0:
        raise ValidationError("Subtitle timestamp must be finite and non-negative")
    total_ms = int(round(seconds * 1000.0))
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, millis = divmod(rem, 1000)
    sep = "," if comma else "."
    return "%02d:%02d:%02d%s%03d" % (hours, minutes, secs, sep, millis)


def _parse_timestamp(value: str) -> float:
    match = re.match(r"^\s*(?:(\d+):)?(\d{2}):(\d{2})[,.](\d{3})\s*$", value)
    if not match:
        raise ValidationError("Invalid subtitle timestamp: %r" % value)
    hours = int(match.group(1) or 0)
    minutes = int(match.group(2))
    secs = int(match.group(3))
    millis = int(match.group(4))
    return hours * 3600.0 + minutes * 60.0 + secs + millis / 1000.0


def wrap_subtitle_lines(text: str, max_chars_per_line: int = 32, max_lines: int = 2) -> List[str]:
    """Wrap Arabic or Latin caption text into balanced lines."""
    clean = re.sub(r"\s+", " ", (text or "").strip())
    if not clean:
        return []
    if max_chars_per_line <= 4 or max_lines < 1:
        raise ValidationError("Invalid subtitle wrapping bounds")
    words = clean.split(" ")
    if len(clean) <= max_chars_per_line or max_lines == 1:
        return [clean]
    if max_lines == 2 and len(words) >= 2:
        # Pick the most balanced split point whose sides both fit when possible.
        best_split = None
        best_score = None
        for split in range(1, len(words)):
            left = " ".join(words[:split])
            right = " ".join(words[split:])
            fits = len(left) <= max_chars_per_line and len(right) <= max_chars_per_line
            score = (0 if fits else 1, abs(len(left) - len(right)), max(len(left), len(right)))
            if best_score is None or score < best_score:
                best_score = score
                best_split = (left, right)
        if best_split and best_score[0] == 0:
            return [best_split[0], best_split[1]]

    lines: List[str] = []
    current = ""
    for word in words:
        candidate = (current + " " + word).strip()
        if len(candidate) <= max_chars_per_line or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def format_srt(cues: Sequence[SubtitleCue], max_chars_per_line: Optional[int] = None,
               include_speaker: bool = False) -> str:
    """Serialize cues to SubRip (SRT) format."""
    blocks: List[str] = []
    for idx, cue in enumerate(cues, start=1):
        if cue.end <= cue.start:
            raise ValidationError("Subtitle cue %d end must be after start" % idx)
        body = cue.text.strip()
        if max_chars_per_line:
            body = "\n".join(wrap_subtitle_lines(body, max_chars_per_line=max_chars_per_line, max_lines=2))
        if include_speaker and cue.speaker:
            body = "%s: %s" % (cue.speaker, body)
        blocks.append("%d\n%s --> %s\n%s" % (
            idx,
            _format_timestamp(cue.start, comma=True),
            _format_timestamp(cue.end, comma=True),
            body,
        ))
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def format_vtt(cues: Sequence[SubtitleCue], max_chars_per_line: Optional[int] = None,
               include_word_tags: bool = False) -> str:
    """Serialize cues to WebVTT format with optional per-word timestamp tags."""
    lines = ["WEBVTT", ""]
    for idx, cue in enumerate(cues, start=1):
        if cue.end <= cue.start:
            raise ValidationError("Subtitle cue %d end must be after start" % idx)
        if include_word_tags and cue.word_timings:
            parts: List[str] = []
            for wi, wt in enumerate(cue.word_timings):
                if wi > 0:
                    parts.append("<%s> " % _format_timestamp(wt.start, comma=False))
                parts.append(wt.word)
            body = "".join(parts)
        else:
            body = cue.text.strip()
            if max_chars_per_line:
                body = "\n".join(wrap_subtitle_lines(body, max_chars_per_line=max_chars_per_line, max_lines=2))
        if cue.speaker:
            body = "<v %s>%s" % (cue.speaker, body)
        lines.append("%d" % idx)
        lines.append("%s --> %s" % (
            _format_timestamp(cue.start, comma=False),
            _format_timestamp(cue.end, comma=False),
        ))
        lines.append(body)
        lines.append("")
    return "\n".join(lines)


def parse_srt(content: str) -> List[SubtitleCue]:
    """Parse an SRT string back into typed SubtitleCue entries."""
    normalized = content.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not normalized:
        return []
    cues: List[SubtitleCue] = []
    for block in re.split(r"\n{2,}", normalized):
        rows = [row for row in block.split("\n") if row.strip() != ""]
        if len(rows) < 2:
            continue
        ts_idx = 1 if "-->" in rows[1] else (0 if "-->" in rows[0] else -1)
        if ts_idx < 0:
            raise ValidationError("Malformed SRT block: %r" % block)
        start_raw, end_raw = rows[ts_idx].split("-->", 1)
        index = int(rows[0].strip()) if ts_idx == 1 and rows[0].strip().isdigit() else len(cues) + 1
        text = "\n".join(rows[ts_idx + 1:]).strip()
        cues.append(SubtitleCue(index, _parse_timestamp(start_raw), _parse_timestamp(end_raw.split()[0]), text))
    return cues


def parse_vtt(content: str) -> List[SubtitleCue]:
    """Parse a WebVTT string back into typed SubtitleCue entries."""
    normalized = content.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not normalized.startswith("WEBVTT"):
        raise ValidationError("WebVTT file must start with WEBVTT header")
    body = normalized.split("\n", 1)[1].strip() if "\n" in normalized else ""
    if not body:
        return []
    cues: List[SubtitleCue] = []
    for block in re.split(r"\n{2,}", body):
        rows = [row for row in block.split("\n") if row.strip() != ""]
        if not rows or rows[0].startswith("NOTE"):
            continue
        ts_idx = 1 if len(rows) > 1 and "-->" in rows[1] else (0 if "-->" in rows[0] else -1)
        if ts_idx < 0:
            continue
        start_raw, end_raw = rows[ts_idx].split("-->", 1)
        raw_text = "\n".join(rows[ts_idx + 1:]).strip()
        speaker = None
        voice_match = re.match(r"^<v\s+([^>]+)>(.*)$", raw_text, re.DOTALL)
        if voice_match:
            speaker = voice_match.group(1).strip()
            raw_text = voice_match.group(2).strip()
        clean_text = re.sub(r"<\d{2}:\d{2}(?::\d{2})?[.,]\d{3}>", "", raw_text)
        cues.append(SubtitleCue(
            index=len(cues) + 1,
            start=_parse_timestamp(start_raw),
            end=_parse_timestamp(end_raw.split()[0]),
            text=re.sub(r"[ \t]+", " ", clean_text).strip(),
            speaker=speaker,
        ))
    return cues


def write_subtitles(cues: Sequence[SubtitleCue], path: str, fmt: Optional[str] = None,
                    max_chars_per_line: Optional[int] = None, include_word_tags: bool = False) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    format_name = (fmt or target.suffix.lstrip(".")).lower()
    if format_name == "srt":
        payload = format_srt(cues, max_chars_per_line=max_chars_per_line)
    elif format_name == "vtt":
        payload = format_vtt(cues, max_chars_per_line=max_chars_per_line, include_word_tags=include_word_tags)
    else:
        raise ValidationError("Unsupported subtitle format: %s (expected srt or vtt)" % format_name)
    target.write_text(payload, encoding="utf-8")
    return target


def cues_from_word_timings(
    word_timings: Sequence[WordTiming],
    max_chars_per_line: int = 24,
    max_lines: int = 2,
    max_duration: float = 4.0,
    speaker: Optional[str] = None,
    start_index: int = 1,
) -> List[SubtitleCue]:
    """Group word-level timings into readable timed subtitle cues."""
    if not word_timings:
        return []
    max_chars = max_chars_per_line * max_lines
    cues: List[SubtitleCue] = []
    bucket: List[WordTiming] = []
    for item in word_timings:
        if not item.word.strip():
            continue
        candidate_text = " ".join([w.word for w in bucket] + [item.word])
        candidate_dur = item.end - (bucket[0].start if bucket else item.start)
        if bucket and (len(candidate_text) > max_chars or candidate_dur > max_duration):
            cues.append(SubtitleCue(
                index=start_index + len(cues),
                start=bucket[0].start,
                end=max(bucket[-1].end, bucket[0].start + 0.1),
                text=" ".join(w.word for w in bucket),
                speaker=speaker,
                word_timings=list(bucket),
                metadata={"timing_source": bucket[0].source},
            ))
            bucket = []
        bucket.append(item)
    if bucket:
        cues.append(SubtitleCue(
            index=start_index + len(cues),
            start=bucket[0].start,
            end=max(bucket[-1].end, bucket[0].start + 0.1),
            text=" ".join(w.word for w in bucket),
            speaker=speaker,
            word_timings=list(bucket),
            metadata={"timing_source": bucket[0].source},
        ))
    return cues


def check_subtitle_safe_zone(
    cues: Sequence[SubtitleCue],
    profile_name: str = "9:16",
    max_chars_per_line: Optional[int] = None,
    max_lines: int = 2,
    max_cps: float = 22.0,
    min_duration: float = 0.5,
) -> List[Dict[str, Any]]:
    """Return structured safe-zone, pacing, overlap, and readability issues."""
    profile = get_export_profile(profile_name)
    char_limit = max_chars_per_line or profile.max_caption_chars
    issues: List[Dict[str, Any]] = []
    prev_end = -1.0
    for cue in cues:
        if cue.duration <= 0:
            issues.append({"cue": cue.index, "severity": "FAIL", "code": "invalid_duration",
                           "detail": "end time %.3f must exceed start %.3f" % (cue.end, cue.start)})
            continue
        if cue.start < prev_end - 0.005:
            issues.append({"cue": cue.index, "severity": "WARN", "code": "overlap",
                           "detail": "starts at %.3f before previous cue ends at %.3f" % (cue.start, prev_end)})
        if cue.duration < min_duration:
            issues.append({"cue": cue.index, "severity": "WARN", "code": "too_short",
                           "detail": "duration %.3fs is below %.2fs" % (cue.duration, min_duration)})
        lines = wrap_subtitle_lines(cue.text, max_chars_per_line=char_limit, max_lines=max_lines)
        if len(lines) > max_lines:
            issues.append({"cue": cue.index, "severity": "WARN", "code": "line_overflow",
                           "detail": "wraps to %d lines (limit %d for %s)" % (len(lines), max_lines, profile.name)})
        if any(len(line) > int(char_limit * 1.15) for line in lines):
            issues.append({"cue": cue.index, "severity": "WARN", "code": "line_too_wide",
                           "detail": "line exceeds safe width %d chars for %s" % (char_limit, profile.name)})
        cps = len(re.sub(r"\s+", "", cue.text)) / cue.duration
        if cps > max_cps:
            issues.append({"cue": cue.index, "severity": "WARN", "code": "reading_speed",
                           "detail": "%.1f chars/sec exceeds %.1f CPS" % (cps, max_cps)})
        if has_arabic(cue.text):
            letters = max(1, len(_AR_LETTER_RE.findall(cue.text)))
            diacs = len(_AR_DIAC_RE.findall(cue.text))
            if diacs / float(letters) > 0.25:
                issues.append({"cue": cue.index, "severity": "WARN", "code": "heavy_diacritics",
                               "detail": "heavy diacritics on screen captions (%d/%d); prefer clean display text" % (diacs, letters)})
        prev_end = max(prev_end, cue.end)
    return issues


def subtitles_to_timeline_track(
    cues: Sequence[SubtitleCue],
    profile_name: str = "9:16",
    style: Optional[Dict[str, Any]] = None,
    track_id: str = "subtitles-track",
) -> Track:
    """Convert SubtitleCue list into an editable native TEXT timeline track inside the profile safe zone."""
    profile = get_export_profile(profile_name)
    base_style = {
        "font_size": 46 if profile.is_tall else 42,
        "color": "#FFFFFF",
        "stroke_color": "#101622",
        "stroke_width": 3,
        "align": "center",
        "valign": "center",
        "background": "#0B101CB0",
        "padding": 18,
    }
    base_style.update(style or {})
    th = max(84.0, round(profile.height * profile.caption_height_ratio))
    ty = float(profile.height - profile.caption_bottom_margin - th)
    clips: List[Clip] = []
    for cue in cues:
        if cue.duration <= 0 or not cue.text.strip():
            continue
        wrapped = "\n".join(wrap_subtitle_lines(cue.text, max_chars_per_line=profile.max_caption_chars, max_lines=2))
        meta = dict(base_style)
        meta["text"] = wrapped
        meta["layout_role"] = "caption"
        meta["speaker"] = cue.speaker
        if cue.word_timings:
            meta["word_timings"] = [w.to_dict() for w in cue.word_timings]
        clips.append(Clip(
            asset_id="",
            start=cue.start,
            duration=cue.duration,
            id="sub-%04d" % cue.index,
            x=float(profile.safe_left),
            y=ty,
            width=float(profile.safe_width),
            height=th,
            z_index=90,
            metadata=meta,
        ))
    return Track(TrackKind.TEXT, "Subtitles", clips, id=track_id)
