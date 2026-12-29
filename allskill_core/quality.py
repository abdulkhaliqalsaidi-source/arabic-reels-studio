"""Media inspection, layout/text/logo QC, honest OCR hook, contact sheets, and loudness/SNR checks."""

from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from .errors import ValidationError
from .fonts import default_arabic_font_path, default_latin_font_path, load_truetype_font


@dataclass
class Check:
    name: str
    status: str
    detail: str = ""
    classification: str = "deterministic"  # deterministic | heuristic_review | optional_tool
    review_required: bool = False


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


def detect_ocr_backend() -> Optional[str]:
    """Detect whether a real OCR backend is installed locally."""
    if shutil.which("tesseract"):
        return "tesseract"
    try:
        import rapidocr_onnxruntime  # noqa: F401
        return "rapidocr_onnxruntime"
    except ImportError:
        pass
    try:
        import easyocr  # noqa: F401
        return "easyocr"
    except ImportError:
        pass
    return None


def run_ocr_on_image(image_path: str, lang: str = "ara+eng") -> Dict[str, Any]:
    """Run an installed local OCR backend or honestly report that none is installed."""
    backend = detect_ocr_backend()
    if backend is None:
        return {
            "executed": False,
            "backend": None,
            "text": "",
            "reason": "no local OCR backend installed (install tesseract, rapidocr_onnxruntime, or easyocr)",
        }
    if backend == "tesseract":
        proc = subprocess.run(
            ["tesseract", image_path, "stdout", "-l", lang],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=60,
        )
        if proc.returncode != 0 and lang != "eng":
            proc = subprocess.run(
                ["tesseract", image_path, "stdout", "-l", "eng"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=60,
            )
        return {
            "executed": proc.returncode == 0,
            "backend": "tesseract",
            "text": (proc.stdout or "").strip(),
            "reason": "" if proc.returncode == 0 else (proc.stderr or "")[-400:],
        }
    if backend == "rapidocr_onnxruntime":
        from rapidocr_onnxruntime import RapidOCR
        engine = RapidOCR()
        result, _ = engine(image_path)
        lines = [item[1] for item in (result or []) if len(item) >= 2]
        return {"executed": True, "backend": "rapidocr_onnxruntime", "text": "\n".join(lines), "reason": ""}
    import easyocr
    reader = easyocr.Reader(["ar", "en"], gpu=False)
    lines = reader.readtext(image_path, detail=0)
    return {"executed": True, "backend": "easyocr", "text": "\n".join(lines), "reason": ""}


def inspect_image(path: str, expected_width: Optional[int] = None,
                  expected_height: Optional[int] = None) -> QualityReport:
    checks: List[Check] = []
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
    if expected_width and metadata["width"] != expected_width:
        checks.append(Check("expected_width", "FAIL", "%d != expected %d" % (metadata["width"], expected_width)))
    if expected_height and metadata["height"] != expected_height:
        checks.append(Check("expected_height", "FAIL", "%d != expected %d" % (metadata["height"], expected_height)))
    status = "FAIL" if any(c.status == "FAIL" for c in checks) else (
        "WARN" if any(c.status == "WARN" for c in checks) else "PASS"
    )
    return QualityReport(path, status, checks, metadata)


def _estimate_noise_floor_snr(path: str, executable: str) -> Dict[str, Optional[float]]:
    """Estimate active vs quiet RMS levels and rough SNR in dB using decoded PCM."""
    try:
        import numpy as np
        proc = subprocess.run(
            [executable, "-v", "error", "-i", path, "-map", "0:a:0", "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120,
        )
        if proc.returncode != 0 or not proc.stdout:
            return {"noise_floor_dbfs": None, "active_rms_dbfs": None, "estimated_snr_db": None}
        pcm = np.frombuffer(proc.stdout, dtype=np.float32)
        if len(pcm) < 320:
            return {"noise_floor_dbfs": None, "active_rms_dbfs": None, "estimated_snr_db": None}
        hop = 800  # 50ms windows at 16kHz
        windows = len(pcm) // hop
        if windows < 4:
            return {"noise_floor_dbfs": None, "active_rms_dbfs": None, "estimated_snr_db": None}
        frames = pcm[:windows * hop].reshape((windows, hop))
        rms = np.sqrt(np.mean(frames ** 2, axis=1) + 1e-12)
        quiet = float(np.percentile(rms, 15))
        active = float(np.percentile(rms, 90))
        noise_db = 20.0 * math.log10(max(quiet, 1e-9))
        active_db = 20.0 * math.log10(max(active, 1e-9))
        snr = active_db - noise_db
        return {
            "noise_floor_dbfs": round(noise_db, 2),
            "active_rms_dbfs": round(active_db, 2),
            "estimated_snr_db": round(snr, 2),
        }
    except Exception:
        return {"noise_floor_dbfs": None, "active_rms_dbfs": None, "estimated_snr_db": None}


def _parse_ebur128(executable: str, path: str) -> Dict[str, Optional[float]]:
    try:
        proc = subprocess.run(
            [executable, "-hide_banner", "-i", path, "-map", "0:a:0", "-af", "ebur128=peak=true", "-f", "null", "-"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=180,
        )
        log = proc.stderr or proc.stdout
        if proc.returncode != 0:
            return {"integrated_lufs": None, "loudness_range_lu": None, "true_peak_dbtp": None}
        i_matches = re.findall(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", log)
        lra_matches = re.findall(r"LRA:\s*(-?\d+(?:\.\d+)?)\s*LU", log)
        tp_matches = re.findall(r"Peak:\s*(-?\d+(?:\.\d+)?)\s*dBFS", log)
        return {
            "integrated_lufs": float(i_matches[-1]) if i_matches else None,
            "loudness_range_lu": float(lra_matches[-1]) if lra_matches else None,
            "true_peak_dbtp": float(tp_matches[-1]) if tp_matches else None,
        }
    except (OSError, subprocess.TimeoutExpired):
        return {"integrated_lufs": None, "loudness_range_lu": None, "true_peak_dbtp": None}


def inspect_audio(path: str, executable: Optional[str] = None, silence_noise_db: float = -50.0,
                  silence_min_seconds: float = 0.5, target_lufs: Optional[float] = None,
                  max_true_peak_dbtp: float = -0.5) -> QualityReport:
    """Decode an audio stream and report level, loudness, true peak, noise floor, and long silence."""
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

    # Loudness (EBU R128) & True Peak metadata.
    loudness = _parse_ebur128(executable, path)
    metadata.update(loudness)
    if loudness["true_peak_dbtp"] is not None:
        if loudness["true_peak_dbtp"] > max_true_peak_dbtp:
            checks.append(Check("true_peak", "WARN",
                                "true peak %.2f dBTP exceeds %.2f dBTP ceiling"
                                % (loudness["true_peak_dbtp"], max_true_peak_dbtp)))
        else:
            checks.append(Check("true_peak", "PASS", "true peak %.2f dBTP" % loudness["true_peak_dbtp"]))
    if loudness["integrated_lufs"] is not None and target_lufs is not None:
        diff = abs(loudness["integrated_lufs"] - target_lufs)
        if loudness["integrated_lufs"] <= -65.0:
            checks.append(Check("loudness", "WARN", "integrated loudness %.1f LUFS (near silent)" % loudness["integrated_lufs"]))
        elif diff > 6.0:
            checks.append(Check("loudness", "WARN",
                                "integrated loudness %.1f LUFS deviates %.1f LU from %.1f LUFS target"
                                % (loudness["integrated_lufs"], diff, target_lufs),
                                classification="heuristic_review", review_required=True))
        else:
            checks.append(Check("loudness", "PASS", "integrated loudness %.1f LUFS" % loudness["integrated_lufs"]))

    # Noise floor / rough SNR (skip false alarm on constant steady-state test tones).
    noise_stats = _estimate_noise_floor_snr(path, executable)
    metadata.update(noise_stats)
    if noise_stats["noise_floor_dbfs"] is not None and noise_stats["active_rms_dbfs"] is not None:
        snr = noise_stats["estimated_snr_db"] or 0.0
        if noise_stats["active_rms_dbfs"] > -45.0 and noise_stats["noise_floor_dbfs"] > -35.0 and 1.0 < snr < 12.0:
            checks.append(Check("noise_floor", "WARN",
                                "elevated noise floor %.1f dBFS (SNR %.1f dB)"
                                % (noise_stats["noise_floor_dbfs"], snr),
                                classification="heuristic_review", review_required=True))
        else:
            checks.append(Check("noise_floor", "PASS",
                                "noise floor %.1f dBFS (SNR %.1f dB)"
                                % (noise_stats["noise_floor_dbfs"], snr)))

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


def _stream_duration_seconds(executable: str, path: str, stream_spec: str) -> Optional[float]:
    """Probe approximate decoded stream duration via FFmpeg null sink."""
    try:
        proc = subprocess.run(
            [executable, "-hide_banner", "-i", path, "-map", stream_spec, "-f", "null", "-"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=120,
        )
        matches = re.findall(r"time=(\d+):(\d+):(\d+(?:\.\d+)?)", proc.stderr or "")
        if not matches:
            return None
        h, m, s = matches[-1]
        return int(h) * 3600 + int(m) * 60 + float(s)
    except (OSError, subprocess.TimeoutExpired):
        return None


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
    if active_start is not None and duration is not None and duration > active_start:
        segments.append({"start_seconds": active_start, "end_seconds": duration,
                         "duration_seconds": duration - active_start})
    return segments


def _segment_covered(seg: Dict[str, float], allowed_ranges: Sequence[Tuple[float, float]]) -> bool:
    s0, s1 = seg["start_seconds"], seg["end_seconds"]
    return any(a0 - 0.1 <= s0 and s1 <= a1 + 0.1 for a0, a1 in allowed_ranges)


def _boxes_overlap(a: Tuple[float, float, float, float], b: Tuple[float, float, float, float]) -> bool:
    return a[0] < b[2] - 1.0 and a[2] > b[0] + 1.0 and a[1] < b[3] - 1.0 and a[3] > b[1] + 1.0


def inspect_project_layout(project, asset_paths: Optional[Mapping[str, str]] = None,
                           expected_numbers: Optional[Sequence[str]] = None) -> List[Check]:
    """Check scene coverage, Arabic/Latin text clipping, overlapping overlays, logos, and expected numbers."""
    from PIL import Image
    from .text_layer import render_text_layer
    from .timeline import TrackKind

    checks: List[Check] = []
    width, height = project.width, project.height
    all_text_strings: List[str] = []
    visual_boxes: List[Tuple[str, float, float, Tuple[float, float, float, float], str]] = []
    scene_intervals: List[Tuple[float, float]] = []

    for track in project.tracks:
        if not track.enabled:
            continue
        for clip in track.clips:
            if track.kind in (TrackKind.VIDEO, TrackKind.BACKGROUND, TrackKind.IMAGE):
                if (clip.width or width) >= width * 0.8 and (clip.height or height) >= height * 0.8:
                    scene_intervals.append((clip.start, clip.end))
            meta = clip.metadata if isinstance(clip.metadata, dict) else {}
            if track.kind == TrackKind.TEXT and isinstance(meta.get("text"), str) and meta["text"].strip():
                text = meta["text"]
                all_text_strings.append(text)
                cw = int(round(clip.width or width))
                ch = int(round(clip.height or height))
                try:
                    img = render_text_layer(text, cw, ch, meta)
                    bbox = img.getbbox()
                    if bbox is None:
                        checks.append(Check("text_visible:%s" % clip.id, "WARN", "native text rendered empty canvas"))
                    elif bbox[0] <= 0 or bbox[1] <= 0 or bbox[2] >= cw or bbox[3] >= ch:
                        checks.append(Check("text_clip:%s" % clip.id, "WARN",
                                            "rendered text touches layer edge %s inside %dx%d" % (bbox, cw, ch),
                                            classification="heuristic_review", review_required=True))
                except Exception as exc:
                    checks.append(Check("text_clip:%s" % clip.id, "FAIL", "text clipping/fit failure: %s" % exc))
                box = (clip.x, clip.y, clip.x + cw, clip.y + ch)
                if box[0] < -1 or box[1] < -1 or box[2] > width + 1 or box[3] > height + 1:
                    checks.append(Check("text_bounds:%s" % clip.id, "WARN",
                                        "text layer extends outside canvas %dx%d: %s" % (width, height, box)))
                visual_boxes.append((clip.id, clip.start, clip.end, box, "text"))

            if track.kind == TrackKind.LOGO:
                cw = float(clip.width or width)
                ch = float(clip.height or height)
                box = (clip.x, clip.y, clip.x + cw, clip.y + ch)
                visual_boxes.append((clip.id, clip.start, clip.end, box, "logo"))
                if asset_paths and clip.asset_id in asset_paths and os.path.isfile(asset_paths[clip.asset_id]):
                    try:
                        with Image.open(asset_paths[clip.asset_id]) as logo:
                            if logo.width < 32 or logo.height < 32:
                                checks.append(Check("logo_res:%s" % clip.id, "WARN",
                                                    "logo resolution %dx%d is very small" % (logo.width, logo.height)))
                            src_ar = logo.width / max(1.0, logo.height)
                            dst_ar = cw / max(1.0, ch)
                            if max(src_ar / dst_ar, dst_ar / src_ar) > 1.35:
                                checks.append(Check("logo_aspect:%s" % clip.id, "WARN",
                                                    "logo box aspect %.2f distorts source %.2f" % (dst_ar, src_ar)))
                    except Exception as exc:
                        checks.append(Check("logo_decode:%s" % clip.id, "FAIL", str(exc)))

    # Pairwise overlap check between simultaneously visible text/logo boxes.
    overlap_found = []
    for i in range(len(visual_boxes)):
        id_a, s_a, e_a, box_a, kind_a = visual_boxes[i]
        for j in range(i + 1, len(visual_boxes)):
            id_b, s_b, e_b, box_b, kind_b = visual_boxes[j]
            if s_a < e_b - 0.05 and e_a > s_b + 0.05 and _boxes_overlap(box_a, box_b):
                overlap_found.append("%s(%s) <-> %s(%s)" % (id_a, kind_a, id_b, kind_b))
    if overlap_found:
        checks.append(Check("overlay_overlap", "WARN", "overlapping text/logo layers: " + "; ".join(overlap_found[:6]),
                            classification="heuristic_review", review_required=True))
    elif visual_boxes:
        checks.append(Check("overlay_overlap", "PASS", "no overlapping text/logo layers detected"))

    # Scene gap check.
    if scene_intervals:
        ordered = sorted(scene_intervals)
        gaps = []
        cursor = 0.0
        for s0, s1 in ordered:
            if s0 - cursor > 0.15:
                gaps.append((round(cursor, 2), round(s0, 2)))
            cursor = max(cursor, s1)
        if project.duration - cursor > 0.15:
            gaps.append((round(cursor, 2), round(project.duration, 2)))
        if gaps:
            checks.append(Check("missing_scenes", "WARN", "uncovered timeline gap(s): %s" % gaps,
                                classification="heuristic_review", review_required=True))
        else:
            checks.append(Check("missing_scenes", "PASS", "full timeline covered by scene layers"))

    # Deterministic check for expected numbers/prices/hotlines in native text layers.
    if expected_numbers:
        joined = "\n".join(all_text_strings)
        missing_nums = [num for num in expected_numbers if str(num) not in joined]
        if missing_nums:
            checks.append(Check("expected_numbers", "WARN",
                                "expected number/price strings missing from native text layers: %s" % missing_nums))
        else:
            checks.append(Check("expected_numbers", "PASS", "all expected numbers verified in native text layers"))

    return checks


def inspect_video(
    path: str,
    executable: Optional[str] = None,
    black_min_seconds: float = 1.5,
    freeze_min_seconds: float = 2.5,
    black_pixel_threshold: float = 0.10,
    expected_width: Optional[int] = None,
    expected_height: Optional[int] = None,
    expected_fps: Optional[float] = None,
    expected_aspect_ratio: Optional[str] = None,
    expected_duration: Optional[float] = None,
    expected_scene_count: Optional[int] = None,
    expected_static_ranges: Optional[Sequence[Tuple[float, float]]] = None,
    project=None,
    asset_paths: Optional[Mapping[str, str]] = None,
    expected_numbers: Optional[Sequence[str]] = None,
    run_ocr: bool = False,
) -> QualityReport:
    """Decode a video and screen dimensions, FPS, duration, audio sync/loudness, black/freeze heuristics, and optional layout/OCR."""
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

    resolution_match = re.search(r"Video:.*?\b(\d{2,5})x(\d{2,5})\b", details)
    if not resolution_match:
        resolution_match = re.search(r"\b(\d{2,5})x(\d{2,5})\b", details)
    fps_match = re.search(r"(\d+(?:\.\d+)?)\s*fps", details)
    codec_match = re.search(r"Video:\s*([A-Za-z0-9_]+)", details)
    pixfmt_match = re.search(r"Video:.*?\b(yuv420p|yuvj420p|yuv422p|yuv444p|nv12|rgb24|rgba|bgra|argb)\b", details)
    duration = _duration_seconds(details)
    audio_present = bool(re.search(r"\bAudio:", details))
    metadata: Dict[str, Any] = {
        "duration_seconds": duration,
        "audio_present": audio_present,
        "fps": float(fps_match.group(1)) if fps_match else None,
        "video_codec": codec_match.group(1).lower() if codec_match else None,
        "pixel_format": pixfmt_match.group(1).lower() if pixfmt_match else None,
        "ocr_backend": detect_ocr_backend(),
    }
    if metadata["pixel_format"] and metadata["pixel_format"] not in ("yuv420p", "yuvj420p", "nv12"):
        checks.append(Check(
            "mobile_pixel_format", "WARN",
            "pixel format %s may fail on Instagram/WhatsApp/iOS; prefer yuv420p" % metadata["pixel_format"],
        ))
    elif metadata["pixel_format"]:
        checks.append(Check("mobile_pixel_format", "PASS", "pixel format %s" % metadata["pixel_format"]))
    if resolution_match:
        metadata["width"], metadata["height"] = map(int, resolution_match.groups())
        checks.append(Check("resolution", "PASS", "%sx%s" % (metadata["width"], metadata["height"])))
        if expected_width and metadata["width"] != expected_width:
            checks.append(Check("expected_width", "FAIL", "%d != expected %d" % (metadata["width"], expected_width)))
        if expected_height and metadata["height"] != expected_height:
            checks.append(Check("expected_height", "FAIL", "%d != expected %d" % (metadata["height"], expected_height)))
        if expected_aspect_ratio and ":" in expected_aspect_ratio:
            rw, rh = (float(part) for part in expected_aspect_ratio.split(":", 1))
            actual_ar = metadata["width"] / float(metadata["height"])
            target_ar = rw / rh
            if abs(actual_ar - target_ar) > 0.03:
                checks.append(Check("aspect_ratio", "FAIL",
                                    "ratio %.3f != expected %s (%.3f)" % (actual_ar, expected_aspect_ratio, target_ar)))
            else:
                checks.append(Check("aspect_ratio", "PASS", "matches %s" % expected_aspect_ratio))
    else:
        checks.append(Check("resolution", "WARN", "FFmpeg did not report a video size"))

    if expected_fps and metadata["fps"] is not None:
        if abs(metadata["fps"] - expected_fps) > 0.5:
            checks.append(Check("expected_fps", "WARN", "%.2f fps != expected %.2f fps" % (metadata["fps"], expected_fps)))
        else:
            checks.append(Check("expected_fps", "PASS", "%.2f fps" % metadata["fps"]))

    if duration is not None and duration > 0:
        checks.append(Check("duration", "PASS", "%.3f seconds" % duration))
        if expected_duration and abs(duration - expected_duration) > max(0.35, expected_duration * 0.05):
            checks.append(Check("expected_duration", "WARN",
                                "%.2fs differs from expected %.2fs" % (duration, expected_duration)))
    else:
        checks.append(Check("duration", "WARN", "duration was not available"))

    if expected_scene_count is not None:
        metadata["expected_scene_count"] = expected_scene_count

    checks.append(Check("audio_stream", "PASS" if audio_present else "WARN",
                        "audio stream present" if audio_present else "no audio stream reported"))
    if audio_present:
        audio_report = inspect_audio(path, executable=executable)
        metadata["audio_quality"] = audio_report.to_dict()
        for check in audio_report.checks:
            if check.name != "exists":
                checks.append(Check("audio_" + check.name, check.status, check.detail,
                                    check.classification, check.review_required))
        # Audio/video stream duration sync check.
        v_dur = _stream_duration_seconds(executable, path, "0:v:0")
        a_dur = _stream_duration_seconds(executable, path, "0:a:0")
        if v_dur is not None and a_dur is not None:
            drift = abs(v_dur - a_dur)
            metadata["av_sync_drift_seconds"] = round(drift, 3)
            if drift > 0.35:
                checks.append(Check("av_sync", "WARN",
                                    "audio/video duration mismatch %.3fs (video %.2fs, audio %.2fs)" % (drift, v_dur, a_dur)))
            else:
                checks.append(Check("av_sync", "PASS", "audio/video sync drift %.3fs" % drift))

    metadata["black_freeze_thresholds"] = {
        "black_min_seconds": black_min_seconds,
        "freeze_min_seconds": freeze_min_seconds,
        "black_pixel_threshold": black_pixel_threshold,
    }
    static_ranges = list(expected_static_ranges or [])
    if project is not None and isinstance(project.metadata, dict):
        for rng in project.metadata.get("expected_static_ranges") or []:
            if isinstance(rng, (list, tuple)) and len(rng) == 2:
                static_ranges.append((float(rng[0]), float(rng[1])))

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
            unexplained_freeze = [seg for seg in freeze_segments if not _segment_covered(seg, static_ranges)]
            metadata["black_segments"] = black_segments
            metadata["freeze_segments"] = freeze_segments
            metadata["expected_static_ranges"] = static_ranges
            findings = []
            if black_segments:
                findings.append("%d black interval(s) at least %.2f seconds" %
                                (len(black_segments), black_min_seconds))
            if unexplained_freeze:
                findings.append("%d frozen interval(s) at least %.2f seconds (review heuristic)" %
                                (len(unexplained_freeze), freeze_min_seconds))
            checks.append(Check(
                "black_freeze",
                "WARN" if findings else "PASS",
                "; ".join(findings) if findings else "no unexpected long black or frozen interval detected",
                classification="heuristic_review",
                review_required=bool(findings),
            ))
    except (OSError, subprocess.TimeoutExpired) as exc:
        checks.append(Check("black_freeze", "WARN", "black/freeze screening did not finish: %s" % exc,
                            classification="heuristic_review", review_required=True))

    if project is not None:
        checks.extend(inspect_project_layout(project, asset_paths=asset_paths, expected_numbers=expected_numbers))

    if run_ocr:
        backend = detect_ocr_backend()
        if not backend:
            checks.append(Check(
                "ocr", "WARN",
                "OCR skipped: no local OCR backend installed (install tesseract, rapidocr_onnxruntime, or easyocr)",
                classification="optional_tool",
                review_required=True,
            ))
        else:
            with tempfile.TemporaryDirectory(prefix="allskill-ocr-") as tmp:
                sample_t = max(0.0, (duration or 1.0) / 2.0)
                frame = os.path.join(tmp, "sample.png")
                subprocess.run([executable, "-hide_banner", "-loglevel", "error", "-y",
                                "-ss", "%.3f" % sample_t, "-i", path, "-frames:v", "1", frame],
                               check=False, timeout=30)
                if os.path.isfile(frame):
                    ocr_res = run_ocr_on_image(frame)
                    metadata["ocr_result"] = ocr_res
                    checks.append(Check("ocr", "PASS" if ocr_res["executed"] else "WARN",
                                        "OCR backend %s executed" % backend if ocr_res["executed"] else ocr_res["reason"],
                                        classification="optional_tool"))
                    if expected_numbers and ocr_res["executed"]:
                        missing = [n for n in expected_numbers if str(n) not in ocr_res["text"]]
                        checks.append(Check("ocr_numbers", "WARN" if missing else "PASS",
                                            "OCR missing expected numbers: %s" % missing if missing else "expected numbers found via OCR",
                                            classification="optional_tool"))

    status = "FAIL" if any(check.status == "FAIL" for check in checks) else (
        "WARN" if any(check.status == "WARN" for check in checks) else "PASS"
    )
    return QualityReport(path, status, checks, metadata)


def generate_contact_sheet(
    video_path: str,
    output_path: str,
    scenes: Optional[Sequence[Dict[str, Any]]] = None,
    cols: int = 3,
    thumb_width: int = 320,
    max_samples: int = 12,
    executable: Optional[str] = None,
) -> Path:
    """Extract one labeled frame per scene (or evenly sampled) into a contact sheet PNG."""
    from PIL import Image, ImageDraw, ImageFont
    from .arabic import has_arabic, shape_text

    exe = executable or ffmpeg_path()
    if not exe:
        raise ValidationError("FFmpeg is required to build a contact sheet")
    if not os.path.isfile(video_path):
        raise ValidationError("Video does not exist: %s" % video_path)
    probe = subprocess.run([exe, "-hide_banner", "-i", video_path, "-f", "null", "-"],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=120)
    duration = _duration_seconds(probe.stderr or "") or 1.0
    if scenes:
        items = list(scenes)
    else:
        count = min(max_samples, max(1, int(math.ceil(duration / 2.0))))
        step = duration / count
        items = [
            {"label": "Frame %d" % (i + 1), "start": i * step, "duration": step}
            for i in range(count)
        ]

    try:
        ar_font_path = default_arabic_font_path()
        label_font = load_truetype_font(ar_font_path, 18)
    except (ValidationError, OSError):
        try:
            label_font = load_truetype_font(default_latin_font_path(bold_only=True), 18)
        except (ValidationError, OSError):
            label_font = ImageFont.load_default()

    thumbs: List[Tuple[Image.Image, str]] = []
    with tempfile.TemporaryDirectory(prefix="allskill-sheet-") as tmp:
        for idx, scene in enumerate(items):
            start = float(scene.get("start", 0.0))
            dur = float(scene.get("duration", 0.5))
            sample_t = max(0.0, min(max(0.0, duration - 0.05), start + dur * 0.5))
            frame_path = os.path.join(tmp, "f-%03d.png" % idx)
            subprocess.run(
                [exe, "-hide_banner", "-loglevel", "error", "-y",
                 "-ss", "%.3f" % sample_t, "-i", video_path, "-frames:v", "1", frame_path],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60,
            )
            if not os.path.isfile(frame_path):
                continue
            with Image.open(frame_path) as img:
                rgb = img.convert("RGB")
                aspect = rgb.height / max(1.0, rgb.width)
                th = max(60, int(round(thumb_width * aspect)))
                rgb = rgb.resize((thumb_width, th), Image.LANCZOS)
            title = str(scene.get("label") or ("Scene %d" % (idx + 1)))
            caption = "%s (%.1fs)" % (title, sample_t)
            thumbs.append((rgb, caption))

    if not thumbs:
        raise ValidationError("Could not extract any frames for contact sheet from %s" % video_path)
    cols = max(1, min(cols, len(thumbs)))
    rows = int(math.ceil(len(thumbs) / float(cols)))
    cell_h = max(img.height for img, _ in thumbs)
    label_h = 34
    pad = 16
    sheet_w = cols * thumb_width + (cols + 1) * pad
    sheet_h = rows * (cell_h + label_h) + (rows + 1) * pad
    sheet = Image.new("RGB", (sheet_w, sheet_h), (14, 18, 28))
    draw = ImageDraw.Draw(sheet)
    for idx, (img, caption) in enumerate(thumbs):
        r, c = divmod(idx, cols)
        x = pad + c * (thumb_width + pad)
        y = pad + r * (cell_h + label_h + pad)
        sheet.paste(img, (x, y))
        rendered = shape_text(caption, rtl=True) if has_arabic(caption) else caption
        draw.text((x + 6, y + cell_h + 7), rendered, fill=(235, 240, 248), font=label_font)
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(str(target))
    return target


def write_report(report: QualityReport, path: str) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as stream:
        json.dump(report.to_dict(), stream, ensure_ascii=False, indent=2)
        stream.write("\n")
