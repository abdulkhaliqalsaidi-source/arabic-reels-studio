"""Media inspection helpers with explicit PASS/WARN/FAIL results."""

import json
import math
import os
import re
import shutil
import subprocess
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class Check:
    name: str
    status: str
    detail: str = ""


@dataclass
class QualityReport:
    path: str
    status: str
    checks: List[Check] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self):
        return asdict(self)


def ffmpeg_path() -> Optional[str]:
    path = shutil.which("ffmpeg")
    if path:
        return path
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError, RuntimeError):
        return None


def inspect_image(path: str) -> QualityReport:
    checks = []
    if not os.path.isfile(path):
        return QualityReport(path, "FAIL", [Check("exists", "FAIL", "file does not exist")])
    if os.path.getsize(path) == 0:
        return QualityReport(path, "FAIL", [Check("non_empty", "FAIL", "file is empty")])
    checks.append(Check("exists", "PASS", "file exists"))
    try:
        from PIL import Image
        with Image.open(path) as image:
            image.verify()
        with Image.open(path) as image:
            metadata = {"width": image.width, "height": image.height, "mode": image.mode, "format": image.format}
        checks.append(Check("decode", "PASS", "Pillow decoded image metadata"))
    except Exception as exc:
        return QualityReport(path, "FAIL", checks + [Check("decode", "FAIL", str(exc))])
    return QualityReport(path, "PASS", checks, metadata)


def inspect_audio(path: str, executable: Optional[str] = None, silence_noise_db: float = -50.0,
                  silence_min_seconds: float = 0.5) -> QualityReport:
    """Decode an audio stream and report level, clipping risk, and long silence."""
    checks: List[Check] = []
    if not os.path.isfile(path):
        return QualityReport(path, "FAIL", [Check("exists", "FAIL", "file does not exist")])
    if os.path.getsize(path) == 0:
        return QualityReport(path, "FAIL", [Check("non_empty", "FAIL", "file is empty")])
    checks.append(Check("exists", "PASS", "file exists"))
    executable = executable or ffmpeg_path()
    if not executable:
        return QualityReport(path, "WARN", checks + [Check("decode", "WARN", "FFmpeg is unavailable")])
    if (not math.isfinite(silence_noise_db) or not -120 <= silence_noise_db <= 0
            or not math.isfinite(silence_min_seconds) or silence_min_seconds <= 0):
        raise ValueError("silence noise must be between -120 and 0 dB and duration must be positive")
    audio_filter = "volumedetect,silencedetect=noise=%.3fdB:d=%.3f" % (
        silence_noise_db, silence_min_seconds
    )
    result = subprocess.run(
        [executable, "-hide_banner", "-i", path, "-map", "0:a:0", "-af", audio_filter,
         "-f", "null", "-"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=180,
    )
    details = result.stderr or result.stdout
    if result.returncode != 0:
        return QualityReport(path, "FAIL", checks + [Check("decode", "FAIL", details[-1200:])])
    checks.append(Check("decode", "PASS", "FFmpeg decoded the audio stream"))

    duration = _duration_seconds(details)
    metadata: Dict[str, Any] = {"duration_seconds": duration}
    mean_match = re.search(r"mean_volume:\s*(-?inf|-?\d+(?:\.\d+)?)\s*dB", details, re.IGNORECASE)
    peak_match = re.search(r"max_volume:\s*(-?inf|-?\d+(?:\.\d+)?)\s*dB", details, re.IGNORECASE)
    mean_volume = float(mean_match.group(1)) if mean_match else None
    peak_volume = float(peak_match.group(1)) if peak_match else None
    metadata["mean_volume_db"] = mean_volume if mean_volume is not None and math.isfinite(mean_volume) else None
    metadata["max_volume_db"] = peak_volume if peak_volume is not None and math.isfinite(peak_volume) else None
    if mean_volume is None or not math.isfinite(mean_volume):
        checks.append(Check("mean_level", "WARN", "mean volume was not available or the signal is silent"))
    elif mean_volume <= -50.0:
        checks.append(Check("mean_level", "WARN", "mean volume is very low (%.2f dB)" % mean_volume))
    else:
        checks.append(Check("mean_level", "PASS", "mean volume %.2f dB" % mean_volume))
    if peak_volume is None or not math.isfinite(peak_volume):
        checks.append(Check("peak_level", "WARN", "peak volume was not available or the signal is silent"))
    elif peak_volume >= -0.1:
        checks.append(Check("peak_level", "WARN", "peak reaches %.2f dBFS; clipping risk is high" % peak_volume))
    else:
        checks.append(Check("peak_level", "PASS", "peak volume %.2f dBFS" % peak_volume))

    silence_starts = [float(value) for value in re.findall(r"silence_start:\s*([0-9.]+)", details)]
    silence_ends = re.findall(
        r"silence_end:\s*([0-9.]+)\s*\|\s*silence_duration:\s*([0-9.]+)", details
    )
    silence_seconds = sum(float(length) for _, length in silence_ends)
    if duration is not None and len(silence_starts) > len(silence_ends):
        silence_seconds += max(0.0, duration - silence_starts[-1])
    silence_ratio = min(1.0, silence_seconds / duration) if duration and duration > 0 else None
    metadata["detected_silence_seconds"] = silence_seconds
    metadata["detected_silence_ratio"] = silence_ratio
    if silence_ratio is not None and silence_ratio >= 0.8:
        checks.append(Check("silence", "WARN", "%.1f%% of the clip is below %.1f dB" %
                            (silence_ratio * 100, silence_noise_db)))
    elif silence_seconds > 0:
        checks.append(Check("silence", "PASS", "%.3f seconds below %.1f dB" %
                            (silence_seconds, silence_noise_db)))
    else:
        checks.append(Check("silence", "PASS", "no silence longer than %.3f seconds detected" %
                            silence_min_seconds))
    if duration is not None and duration > 0:
        checks.append(Check("duration", "PASS", "%.3f seconds" % duration))
    else:
        checks.append(Check("duration", "WARN", "duration was not available"))
    status = "FAIL" if any(check.status == "FAIL" for check in checks) else (
        "WARN" if any(check.status == "WARN" for check in checks) else "PASS"
    )
    return QualityReport(path, status, checks, metadata)


def _duration_seconds(value: str) -> Optional[float]:
    match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", value)
    if not match:
        return None
    hours, minutes, seconds = match.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


_FILTER_NUMBER = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"


def _video_filter_segments(details: str, event_name: str, duration: Optional[float]) -> List[Dict[str, float]]:
    """Collect complete FFmpeg blackdetect/freezedetect events from their log lines."""
    start_key = event_name + "_start"
    end_key = event_name + "_end"
    duration_key = event_name + "_duration"
    active_start: Optional[float] = None
    segments: List[Dict[str, float]] = []
    for line in details.splitlines():
        values: Dict[str, float] = {}
        for key in (start_key, end_key, duration_key):
            match = re.search(r"\b%s:\s*(%s)" % (key, _FILTER_NUMBER), line)
            if match:
                values[key] = float(match.group(1))
        if start_key in values:
            active_start = values[start_key]
        if duration_key in values and (active_start is not None or start_key in values):
            start = active_start if active_start is not None else values[start_key]
            length = max(0.0, values[duration_key])
            end = values.get(end_key, start + length)
            segments.append({"start_seconds": start, "end_seconds": end, "duration_seconds": length})
            active_start = None
        elif end_key in values and active_start is not None:
            start = active_start
            end = values[end_key]
            segments.append({"start_seconds": start, "end_seconds": end,
                             "duration_seconds": max(0.0, end - start)})
            active_start = None
    # FFmpeg may omit an end event when a black/frozen interval reaches EOF.
    if active_start is not None and duration is not None and duration > active_start:
        segments.append({"start_seconds": active_start, "end_seconds": duration,
                         "duration_seconds": duration - active_start})
    return segments


def inspect_video(path: str, executable: Optional[str] = None,
                  black_min_seconds: float = 1.5, freeze_min_seconds: float = 2.5,
                  black_pixel_threshold: float = 0.10) -> QualityReport:
    """Decode a video and screen for long black or frozen sections.

    Black/freeze thresholds are review heuristics. A long deliberate static shot
    can be reported as a freeze and still deserves human review.
    """
    checks: List[Check] = []
    if not os.path.isfile(path):
        return QualityReport(path, "FAIL", [Check("exists", "FAIL", "file does not exist")])
    if os.path.getsize(path) == 0:
        return QualityReport(path, "FAIL", [Check("non_empty", "FAIL", "file is empty")])
    checks.append(Check("exists", "PASS", "file exists"))
    executable = executable or ffmpeg_path()
    if not executable:
        return QualityReport(path, "WARN", checks + [Check("decode", "WARN", "FFmpeg is unavailable")])
    if (not math.isfinite(black_min_seconds) or black_min_seconds <= 0
            or not math.isfinite(freeze_min_seconds) or freeze_min_seconds <= 0
            or not math.isfinite(black_pixel_threshold) or not 0 < black_pixel_threshold <= 1):
        raise ValueError("black/freeze durations must be positive and black threshold must be in (0, 1]")
    result = subprocess.run([executable, "-hide_banner", "-i", path, "-map", "0:v:0", "-f", "null", "-"],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=180)
    details = result.stderr or result.stdout
    if result.returncode != 0:
        return QualityReport(path, "FAIL", checks + [Check("decode", "FAIL", details[-1200:])])
    checks.append(Check("decode", "PASS", "FFmpeg decoded the video stream"))
    resolution_match = re.search(r"\b(\d{2,5})x(\d{2,5})\b", details)
    duration = _duration_seconds(details)
    audio_present = bool(re.search(r"\bAudio:", details))
    metadata: Dict[str, Any] = {"duration_seconds": duration, "audio_present": audio_present}
    if resolution_match:
        metadata["width"], metadata["height"] = map(int, resolution_match.groups())
        checks.append(Check("resolution", "PASS", "%sx%s" % (metadata["width"], metadata["height"])))
    else:
        checks.append(Check("resolution", "WARN", "FFmpeg did not report a video size"))
    if duration is not None and duration > 0:
        checks.append(Check("duration", "PASS", "%.3f seconds" % duration))
    else:
        checks.append(Check("duration", "WARN", "duration was not available"))
    checks.append(Check("audio_stream", "PASS" if audio_present else "WARN",
                        "audio stream present" if audio_present else "no audio stream reported"))
    if audio_present:
        audio_report = inspect_audio(path, executable=executable)
        metadata["audio_quality"] = audio_report.to_dict()
        for check in audio_report.checks:
            if check.name != "exists":
                checks.append(Check("audio_" + check.name, check.status, check.detail))
    metadata["black_freeze_thresholds"] = {
        "black_min_seconds": black_min_seconds,
        "freeze_min_seconds": freeze_min_seconds,
        "black_pixel_threshold": black_pixel_threshold,
    }
    filter_value = "blackdetect=d=%.3f:pix_th=%.3f,freezedetect=n=-60dB:d=%.3f" % (
        black_min_seconds, black_pixel_threshold, freeze_min_seconds
    )
    try:
        filter_result = subprocess.run(
            [executable, "-hide_banner", "-i", path, "-map", "0:v:0", "-vf", filter_value,
             "-an", "-f", "null", "-"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=180,
        )
        filter_details = filter_result.stderr or filter_result.stdout
        if filter_result.returncode != 0:
            checks.append(Check("black_freeze", "WARN", "FFmpeg black/freeze filters were unavailable"))
            metadata["black_freeze_filter_error"] = filter_details[-800:]
        else:
            black_segments = _video_filter_segments(filter_details, "black", duration)
            freeze_segments = _video_filter_segments(filter_details, "freeze", duration)
            metadata["black_segments"] = black_segments
            metadata["freeze_segments"] = freeze_segments
            findings = []
            if black_segments:
                findings.append("%d black interval(s) at least %.2f seconds" %
                                (len(black_segments), black_min_seconds))
            if freeze_segments:
                findings.append("%d frozen interval(s) at least %.2f seconds" %
                                (len(freeze_segments), freeze_min_seconds))
            checks.append(Check("black_freeze", "WARN" if findings else "PASS",
                                "; ".join(findings) if findings else "no long black or frozen interval detected"))
    except (OSError, subprocess.TimeoutExpired) as exc:
        checks.append(Check("black_freeze", "WARN", "black/freeze screening did not finish: %s" % exc))
    status = "FAIL" if any(check.status == "FAIL" for check in checks) else ("WARN" if any(check.status == "WARN" for check in checks) else "PASS")
    return QualityReport(path, status, checks, metadata)


def write_report(report: QualityReport, path: str) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as stream:
        json.dump(report.to_dict(), stream, ensure_ascii=False, indent=2)
        stream.write("\n")
