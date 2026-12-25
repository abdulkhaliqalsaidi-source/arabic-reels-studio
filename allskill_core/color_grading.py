"""Broadcast color grading, 3D LUT support, encoding presets, and GPU encoder probing."""

from __future__ import annotations

from dataclasses import dataclass
import functools
import os
import subprocess
from typing import Any, Dict, List, Mapping, Optional, Tuple

from .errors import ValidationError


@dataclass(frozen=True)
class ColorLook:
    name: str
    description: str
    filter_chain: str


COLOR_LOOKS: Dict[str, ColorLook] = {
    "none": ColorLook("none", "No color grading", ""),
    "clean_commercial": ColorLook(
        "clean_commercial",
        "Crisp commercial contrast, gentle saturation boost, clean detail",
        "eq=contrast=1.06:saturation=1.08:brightness=0.01,unsharp=3:3:0.35:3:3:0.0",
    ),
    "cinematic_teal_orange": ColorLook(
        "cinematic_teal_orange",
        "Teal shadows, warm golden highlights, filmic S-curve, subtle vignette and grain",
        (
            "curves=all='0/0.02 0.25/0.22 0.5/0.51 0.75/0.78 1/0.98',"
            "colorbalance=rs=-0.04:gs=0.00:bs=0.06:rm=0.02:gm=0.01:bm=-0.02:rh=0.06:gh=0.02:bh=-0.05,"
            "eq=contrast=1.05:saturation=1.06,unsharp=3:3:0.30:3:3:0.0,"
            "vignette=PI/5:mode=forward,noise=alls=3:allf=t+u"
        ),
    ),
    "warm_golden": ColorLook(
        "warm_golden",
        "Rich amber glow ideal for coffee, food, lifestyle, and warm storytelling",
        (
            "colorbalance=rs=0.04:gs=0.01:bs=-0.04:rm=0.06:gm=0.02:bm=-0.05:rh=0.07:gh=0.03:bh=-0.04,"
            "eq=contrast=1.05:saturation=1.10:brightness=0.015,"
            "unsharp=3:3:0.25:3:3:0.0,vignette=PI/5.5:mode=forward,noise=alls=2:allf=t+u"
        ),
    ),
    "editorial_doc": ColorLook(
        "editorial_doc",
        "Restrained documentary grade with refined contrast and subtle desaturation",
        (
            "eq=contrast=1.08:saturation=0.90:brightness=-0.01,"
            "colorbalance=rs=-0.02:gs=0.00:bs=0.02:rh=0.02:gh=0.01:bh=-0.01,"
            "unsharp=3:3:0.45:3:3:0.0,vignette=PI/5:mode=forward,noise=alls=3:allf=t+u"
        ),
    ),
    "noir_contrast": ColorLook(
        "noir_contrast",
        "High-contrast monochrome film look with deep blacks and organic grain",
        (
            "hue=s=0,curves=all='0/0.0 0.2/0.14 0.5/0.50 0.8/0.86 1/0.98',"
            "unsharp=3:3:0.35:3:3:0.0,vignette=PI/4.5:mode=forward,noise=alls=6:allf=t+u"
        ),
    ),
    "pastel_storybook": ColorLook(
        "pastel_storybook",
        "Soft matte lifted blacks with warm storybook harmony and gentle paper grain",
        (
            "curves=all='0/0.04 0.25/0.27 0.5/0.52 0.75/0.77 1/0.96',"
            "colorbalance=rm=0.03:gm=0.01:bm=-0.02:rh=0.03:gh=0.02:bh=-0.02,"
            "eq=saturation=1.04,vignette=PI/6:mode=forward,noise=alls=3:allf=t+u"
        ),
    ),
    "luxury_dark": ColorLook(
        "luxury_dark",
        "Deep obsidian shadows with warm gold midtones and studio vignette",
        (
            "curves=all='0/0.0 0.2/0.15 0.55/0.54 0.85/0.86 1/0.98',"
            "colorbalance=rs=-0.01:gs=-0.01:bs=0.01:rm=0.04:gm=0.02:bm=-0.04:rh=0.07:gh=0.04:bh=-0.05,"
            "eq=contrast=1.09:saturation=1.05,unsharp=3:3:0.35:3:3:0.0,"
            "vignette=PI/4.2:mode=forward,noise=alls=2:allf=t+u"
        ),
    ),
}


@dataclass(frozen=True)
class EncodingPreset:
    name: str
    description: str
    video_codec: str
    audio_codec: str
    pix_fmt: str
    video_args: tuple[str, ...]
    audio_bitrate: Optional[str]
    audio_sample_rate: int
    container_ext: str
    tag_bt709: bool = True


ENCODING_PRESETS: Dict[str, EncodingPreset] = {
    "draft": EncodingPreset(
        name="draft",
        description="Fast low-size preview render",
        video_codec="libx264",
        audio_codec="aac",
        pix_fmt="yuv420p",
        video_args=("-preset", "veryfast", "-crf", "26", "-profile:v", "main"),
        audio_bitrate="128k",
        audio_sample_rate=44100,
        container_ext=".mp4",
        tag_bt709=True,
    ),
    "social_hq": EncodingPreset(
        name="social_hq",
        description="Agency-grade social master (Reels / TikTok / Shorts / YouTube)",
        video_codec="libx264",
        audio_codec="aac",
        pix_fmt="yuv420p",
        video_args=(
            "-preset", "medium", "-crf", "18",
            "-profile:v", "high", "-level", "4.2",
            "-bf", "2", "-refs", "4",
            "-maxrate", "20M", "-bufsize", "40M",
        ),
        audio_bitrate="192k",
        audio_sample_rate=48000,
        container_ext=".mp4",
        tag_bt709=True,
    ),
    "broadcast": EncodingPreset(
        name="broadcast",
        description="High-bitrate streaming and client master delivery",
        video_codec="libx264",
        audio_codec="aac",
        pix_fmt="yuv420p",
        video_args=(
            "-preset", "slow", "-crf", "15",
            "-profile:v", "high", "-level", "4.2",
            "-bf", "3", "-refs", "4",
            "-maxrate", "35M", "-bufsize", "70M",
        ),
        audio_bitrate="320k",
        audio_sample_rate=48000,
        container_ext=".mp4",
        tag_bt709=True,
    ),
    "master_prores": EncodingPreset(
        name="master_prores",
        description="Archival ProRes 422 HQ mezzanine for Premiere / DaVinci Resolve",
        video_codec="prores_ks",
        audio_codec="pcm_s16le",
        pix_fmt="yuv422p10le",
        video_args=("-profile:v", "3", "-vendor", "apl0"),
        audio_bitrate=None,
        audio_sample_rate=48000,
        container_ext=".mov",
        tag_bt709=True,
    ),
}


def get_color_look(name: str) -> ColorLook:
    key = (name or "none").strip().lower()
    if key not in COLOR_LOOKS:
        raise ValidationError(
            "Unsupported color look %r. Available: %s" % (name, ", ".join(sorted(COLOR_LOOKS)))
        )
    return COLOR_LOOKS[key]


def get_encoding_preset(name: str) -> EncodingPreset:
    key = (name or "social_hq").strip().lower()
    if key not in ENCODING_PRESETS:
        raise ValidationError(
            "Unsupported encoding preset %r. Available: %s" % (name, ", ".join(sorted(ENCODING_PRESETS)))
        )
    return ENCODING_PRESETS[key]


def escape_ffmpeg_filter_path(path: str) -> str:
    """Escape a filesystem path (including Windows drive colons) for FFmpeg filter options."""
    abs_path = os.path.abspath(path).replace("\\", "/")
    return abs_path.replace(":", r"\:").replace("'", r"\'")


def build_grade_filter_chain(
    color_look: Optional[str] = None,
    lut_path: Optional[str] = None,
    polish: Optional[Mapping[str, float]] = None,
) -> List[str]:
    """Build ordered FFmpeg video finishing filter strings."""
    filters: List[str] = []
    if lut_path:
        if not os.path.isfile(lut_path):
            raise ValidationError("3D LUT file does not exist: %s" % lut_path)
        ext = os.path.splitext(lut_path)[1].lower()
        if ext not in (".cube", ".3dl", ".dat", ".m3d"):
            raise ValidationError("Unsupported LUT extension %r (expected .cube, .3dl, .dat, or .m3d)" % ext)
        filters.append("lut3d=file='%s'" % escape_ffmpeg_filter_path(lut_path))

    if color_look:
        look = get_color_look(color_look)
        if look.filter_chain:
            filters.append(look.filter_chain)

    if polish:
        allowed = {"contrast", "saturation", "brightness", "sharpen", "vignette", "grain"}
        unknown = set(polish) - allowed
        if unknown:
            raise ValidationError("Unsupported polish parameter(s): %s" % ", ".join(sorted(unknown)))
        eq_parts = []
        if "contrast" in polish:
            val = float(polish["contrast"])
            if not 0.5 <= val <= 2.0:
                raise ValidationError("polish.contrast must be in [0.5, 2.0]")
            eq_parts.append("contrast=%.3f" % val)
        if "saturation" in polish:
            val = float(polish["saturation"])
            if not 0.0 <= val <= 2.5:
                raise ValidationError("polish.saturation must be in [0.0, 2.5]")
            eq_parts.append("saturation=%.3f" % val)
        if "brightness" in polish:
            val = float(polish["brightness"])
            if not -0.5 <= val <= 0.5:
                raise ValidationError("polish.brightness must be in [-0.5, 0.5]")
            eq_parts.append("brightness=%.3f" % val)
        if eq_parts:
            filters.append("eq=" + ":".join(eq_parts))
        if "sharpen" in polish:
            amount = float(polish["sharpen"])
            if not 0.0 <= amount <= 2.5:
                raise ValidationError("polish.sharpen must be in [0.0, 2.5]")
            if amount > 0:
                filters.append("unsharp=3:3:%.2f:3:3:0.0" % amount)
        if "vignette" in polish:
            strength = float(polish["vignette"])
            if not 0.0 <= strength <= 1.0:
                raise ValidationError("polish.vignette must be in [0.0, 1.0]")
            if strength > 0:
                # Smaller angle -> stronger vignette; map [0..1] to [PI/2.4 .. PI/9]
                angle = (3.14159265 / 2.4) * (1.0 - 0.72 * strength)
                filters.append("vignette=%.4f:mode=forward" % angle)
        if "grain" in polish:
            grain = float(polish["grain"])
            if not 0.0 <= grain <= 25.0:
                raise ValidationError("polish.grain must be in [0.0, 25.0]")
            if grain > 0:
                filters.append("noise=alls=%.1f:allf=t+u" % grain)

    return filters


@functools.lru_cache(maxsize=8)
def detect_hardware_h264_encoder(executable: str) -> Optional[str]:
    """Probe real 1-frame encode support for GPU H.264 encoders; return None if unavailable."""
    for candidate in ("h264_nvenc", "h264_qsv", "h264_amf"):
        cmd = [
            executable, "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", "color=c=black:s=256x256:d=0.1:r=30",
            "-frames:v", "1", "-c:v", candidate, "-f", "null", "-",
        ]
        try:
            res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=8)
            if res.returncode == 0:
                return candidate
        except (OSError, subprocess.SubprocessError):
            continue
    return None


def resolve_encoder_args(
    executable: str,
    preset: EncodingPreset,
    fps: float,
    hwaccel: bool = False,
) -> Tuple[str, List[str]]:
    """Return (codec_name, cli_args) for FFmpeg video encoding with optional safe GPU probe."""
    gop = max(12, int(round(fps * 2)))
    if hwaccel and preset.video_codec == "libx264":
        gpu_enc = detect_hardware_h264_encoder(executable)
        if gpu_enc == "h264_nvenc":
            cq = "26" if preset.name == "draft" else ("19" if preset.name == "social_hq" else "16")
            args = ["-preset", "p5", "-rc", "vbr", "-cq", cq, "-b:v", "0", "-g", str(gop)]
            if preset.tag_bt709:
                args.extend(["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"])
            return gpu_enc, args
        if gpu_enc == "h264_qsv":
            q = "26" if preset.name == "draft" else ("19" if preset.name == "social_hq" else "16")
            args = ["-global_quality", q, "-g", str(gop)]
            if preset.tag_bt709:
                args.extend(["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"])
            return gpu_enc, args
        if gpu_enc == "h264_amf":
            q = "26" if preset.name == "draft" else ("19" if preset.name == "social_hq" else "16")
            args = ["-rc", "cqp", "-qp_i", q, "-qp_p", q, "-g", str(gop)]
            if preset.tag_bt709:
                args.extend(["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"])
            return gpu_enc, args

    args = list(preset.video_args)
    if preset.video_codec == "libx264":
        args.extend(["-g", str(gop)])
    if preset.tag_bt709:
        args.extend(["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"])
    return preset.video_codec, args
