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


def _wrap_bidi(text: str, rtl_mark: bool = False) -> str:
    if not rtl_mark or not text or not has_arabic(text):
        return text
    return "\n".join(("\u200F" + ln) if ln.strip() else ln for ln in text.split("\n"))


def format_srt(cues: Sequence[SubtitleCue], max_chars_per_line: Optional[int] = None,
               include_speaker: bool = False, rtl_mark: bool = False) -> str:
    """Serialize cues to SubRip (SRT) format with optional Arabic RLM BiDi safety mark."""
    blocks: List[str] = []
    for idx, cue in enumerate(cues, start=1):
        if cue.end <= cue.start:
            raise ValidationError("Subtitle cue %d end must be after start" % idx)
        body = cue.text.strip()
        if max_chars_per_line:
            body = "\n".join(wrap_subtitle_lines(body, max_chars_per_line=max_chars_per_line, max_lines=2))
        if include_speaker and cue.speaker:
            body = "%s: %s" % (cue.speaker, body)
        body = _wrap_bidi(body, rtl_mark=rtl_mark)
        blocks.append("%d\n%s --> %s\n%s" % (
            idx,
            _format_timestamp(cue.start, comma=True),
            _format_timestamp(cue.end, comma=True),
            body,
        ))
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def format_vtt(cues: Sequence[SubtitleCue], max_chars_per_line: Optional[int] = None,
               include_word_tags: bool = False, rtl_mark: bool = False) -> str:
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
        body = _wrap_bidi(body, rtl_mark=rtl_mark)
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


def _format_ass_time(seconds: float) -> str:
    if not math.isfinite(seconds) or seconds < 0:
        raise ValidationError("ASS timestamp must be finite and non-negative")
    cs = int(round(seconds * 100.0))
    hours, rem = divmod(cs, 360_000)
    minutes, rem = divmod(rem, 6_000)
    secs, centis = divmod(rem, 100)
    return "%d:%02d:%02d.%02d" % (hours, minutes, secs, centis)


def _hex_to_ass_color(hex_col: str, alpha: int = 0) -> str:
    clean = hex_col.strip().lstrip("#")
    if len(clean) == 3:
        clean = "".join(c * 2 for c in clean)
    if len(clean) != 6:
        clean = "FFFFFF"
    rr, gg, bb = clean[0:2], clean[2:4], clean[4:6]
    return "&H%02X%s%s%s" % (max(0, min(255, alpha)), bb.upper(), gg.upper(), rr.upper())


def format_ass(
    cues: Sequence[SubtitleCue],
    width: int = 1080,
    height: int = 1920,
    font_name: str = "Cairo",
    font_size: int = 58,
    primary_color: str = "#FFFFFF",
    highlight_color: str = "#FFD54F",
    outline_color: str = "#0A0E18",
    outline_width: float = 4.5,
    margin_v: int = 240,
    max_chars_per_line: Optional[int] = 28,
) -> str:
    """Serialize cues to ASS (Advanced SubStation Alpha) with transparent outline & word karaoke.

    Zero solid box background (`BorderStyle=1`), works natively with FFmpeg `libass`,
    CapCut, Premiere, and DaVinci Resolve for broadcast Arabic RTL reels.
    """
    header = [
        "[Script Info]",
        "ScriptType: v4.00+",
        "PlayResX: %d" % int(width),
        "PlayResY: %d" % int(height),
        "WrapStyle: 1",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding",
        "Style: Default,%s,%d,%s,%s,%s,&H80000000,-1,0,0,0,100,100,0,0,1,%.1f,1.5,2,64,64,%d,1"
        % (
            font_name,
            int(font_size),
            _hex_to_ass_color(highlight_color),
            _hex_to_ass_color(primary_color),
            _hex_to_ass_color(outline_color),
            float(outline_width),
            int(margin_v),
        ),
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    events: List[str] = []
    for idx, cue in enumerate(cues, start=1):
        if cue.end <= cue.start:
            raise ValidationError("Subtitle cue %d end must be after start" % idx)
        if cue.word_timings:
            parts: List[str] = []
            for wi, wt in enumerate(cue.word_timings):
                dur_cs = max(5, int(round((wt.end - wt.start) * 100.0)))
                word_txt = wt.word.replace("{", "(").replace("}", ")")
                parts.append("{\\kf%d}%s" % (dur_cs, word_txt))
            text = " ".join(parts)
        else:
            raw = cue.text.strip().replace("{", "(").replace("}", ")")
            if max_chars_per_line:
                raw = "\\N".join(wrap_subtitle_lines(raw, max_chars_per_line=max_chars_per_line, max_lines=2))
            else:
                raw = raw.replace("\n", "\\N")
            text = raw
        speaker = (cue.speaker or "").replace(",", " ")
        events.append(
            "Dialogue: 0,%s,%s,Default,%s,0,0,0,,%s"
            % (_format_ass_time(cue.start), _format_ass_time(cue.end), speaker, text)
        )
    return "\n".join(header + events) + "\n"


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
                    max_chars_per_line: Optional[int] = None, include_word_tags: bool = False,
                    rtl_mark: bool = False) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    format_name = (fmt or target.suffix.lstrip(".")).lower()
    if format_name == "srt":
        payload = format_srt(cues, max_chars_per_line=max_chars_per_line, rtl_mark=rtl_mark)
    elif format_name == "vtt":
        payload = format_vtt(cues, max_chars_per_line=max_chars_per_line, include_word_tags=include_word_tags, rtl_mark=rtl_mark)
    elif format_name == "ass":
        payload = format_ass(cues, max_chars_per_line=max_chars_per_line)
    else:
        raise ValidationError("Unsupported subtitle format: %s (expected srt, vtt, or ass)" % format_name)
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
        "stroke_color": "#0A0E18",
        "stroke_width": 4,
        "align": "center",
        "valign": "center",
        "background": None,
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
