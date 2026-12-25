"""Shared CLI argument registration and execution helper for broadcast finishing."""

from __future__ import annotations

import os
from typing import Any, Dict, Optional

from .color_grading import COLOR_LOOKS, ENCODING_PRESETS
from .motion_gfx import build_cut_sfx_track
from .rendering import RenderResult, TimelineRenderer
from .timeline import Project, TrackKind


def add_broadcast_args(parser: Any) -> None:
    """Register unified broadcast finishing flags on any skill argparse parser."""
    parser.add_argument(
        "--preset", choices=tuple(ENCODING_PRESETS), default=None,
        help="broadcast encoding preset (draft|social_hq|broadcast|master_prores)",
    )
    parser.add_argument(
        "--look", choices=tuple(COLOR_LOOKS), default=None,
        help="built-in cinema/commercial color grading look",
    )
    parser.add_argument("--lut", default=None, help="optional path to custom .cube 3D LUT file")
    parser.add_argument(
        "--loudness-target", type=float, default=None,
        help="EBU R128 loudness target in LUFS via two-pass loudnorm (e.g. -14)",
    )
    parser.add_argument(
        "--hwaccel", action="store_true",
        help="auto-probe GPU H.264 encoder (nvenc/qsv/amf) with safe libx264 fallback",
    )
    parser.add_argument(
        "--progress-bar", action="store_true",
        help="overlay a smooth animated bottom progress bar",
    )
    parser.add_argument(
        "--auto-sfx", action="store_true",
        help="synthesize stereo transition SFX aligned to scene cuts",
    )
    parser.add_argument(
        "--voice-polish", action="store_true",
        help="apply highpass + clarity EQ + compressor to voice track",
    )
    parser.add_argument(
        "--pro-style", action="store_true",
        help="upgrade native text layers to 2x supersampled glass cards and accent bars",
    )


def apply_pro_text_style(project: Project, accent_color: str = "#F4C430") -> None:
    """Upgrade native text clips in-place to polished supersampled glass_card / lower_third."""
    scale = min(project.width, project.height) / 1080.0
    for track in project.tracks:
        if track.kind != TrackKind.TEXT:
            continue
        for clip in track.clips:
            meta = clip.metadata if isinstance(clip.metadata, dict) else None
            if not meta or not isinstance(meta.get("text"), str) or meta.get("style"):
                continue
            role = str(meta.get("layout_role", "caption")).lower()
            if role == "cta":
                meta.update({
                    "style": "pill",
                    "background": "#231A0CE8",
                    "border_color": accent_color + "99",
                    "border_width": max(1, int(round(2 * scale))),
                    "shadow_blur": max(4, int(round(12 * scale))),
                    "shadow_color": "#000000AA",
                    "accent_color": accent_color,
                    "highlight_color": accent_color,
                })
            elif role == "headline":
                meta.update({
                    "style": "glass_card",
                    "background": "#121A2CE4",
                    "corner_radius": max(10, int(round(24 * scale))),
                    "border_color": "#FFFFFF36",
                    "border_width": max(1, int(round(2 * scale))),
                    "shadow_blur": max(4, int(round(12 * scale))),
                    "shadow_color": "#000000AA",
                    "accent_color": accent_color,
                    "highlight_color": accent_color,
                })
            else:
                meta.update({
                    "style": "lower_third",
                    "background": "#0C1220E2",
                    "corner_radius": max(8, int(round(20 * scale))),
                    "border_color": "#FFFFFF28",
                    "border_width": max(1, int(round(2 * scale))),
                    "shadow_blur": max(4, int(round(12 * scale))),
                    "shadow_color": "#000000AA",
                    "accent_bar": "right",
                    "accent_bar_width": max(4, int(round(8 * scale))),
                    "accent_color": accent_color,
                    "highlight_color": accent_color,
                })


def render_with_broadcast_args(
    project: Project,
    assets: Dict[str, str],
    out_path: str,
    args: Any,
    asset_dir: Optional[str] = None,
    accent_color: str = "#F4C430",
    sample_rate: int = 48000,
) -> RenderResult:
    """Apply optional broadcast flags from argparse Namespace and render via TimelineRenderer."""
    work_dir = asset_dir or (os.path.splitext(os.path.abspath(out_path))[0] + "-scene-assets")
    if getattr(args, "pro_style", False):
        apply_pro_text_style(project, accent_color=accent_color)
    if getattr(args, "auto_sfx", False):
        sfx_track, sfx_assets = build_cut_sfx_track(project, work_dir, sample_rate=sample_rate, stereo=True)
        if sfx_track:
            project.tracks.append(sfx_track)
            assets = dict(assets)
            assets.update(sfx_assets)
    progress_cfg = (
        {"enabled": True, "color": accent_color, "position": "bottom"}
        if getattr(args, "progress_bar", False) else None
    )
    has_voice = any(tr.enabled and tr.kind == TrackKind.VOICE and tr.clips for tr in project.tracks)
    voice_polish = bool(getattr(args, "voice_polish", False) or (getattr(args, "preset", None) and has_voice))
    cache_dir = os.path.join(work_dir, ".text-cache")
    return TimelineRenderer().render(
        project, assets, out_path,
        preset=getattr(args, "preset", None),
        color_look=getattr(args, "look", None),
        lut_path=getattr(args, "lut", None),
        loudness_target_lufs=getattr(args, "loudness_target", None),
        hwaccel=bool(getattr(args, "hwaccel", False)),
        progress_bar=progress_cfg,
        voice_polish=voice_polish,
        cache_dir=cache_dir,
    )
