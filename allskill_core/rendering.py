"""Local FFmpeg timeline compositor for schema-v1 projects.

Implements all declared CameraMove and TransitionKind values, logo anchoring,
fit_mode (contain/cover), rotation/crop keyframes, native Arabic/Latin text layers,
and strict validation rejecting unknown effects or invalid keyframes.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import subprocess
import tempfile
from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Tuple

from PIL import Image, ImageDraw, ImageFilter

from .color_grading import (
    build_grade_filter_chain,
    get_encoding_preset,
    resolve_encoder_args,
)
from .errors import ValidationError
from .export_profiles import anchor_position
from .quality import QualityReport, ffmpeg_path, inspect_video
from .text_layer import render_text_layer
from .timeline import CameraMove, Project, TrackKind, TransitionKind


_AUDIO_KINDS = {TrackKind.VOICE, TrackKind.MUSIC, TrackKind.SOUND_EFFECTS}
_IMAGE_KINDS = {TrackKind.BACKGROUND, TrackKind.CHARACTER, TrackKind.IMAGE,
                TrackKind.TEXT, TrackKind.LOGO, TrackKind.MOTION_GRAPHICS}
_SUPPORTED_TRANSITIONS = set(TransitionKind)
_SUPPORTED_CAMERA_MOVES = set(CameraMove)
_SUPPORTED_KEYFRAME_PROPERTIES = {
    "x", "y", "scale", "opacity", "rotation",
    "crop_x", "crop_y", "crop_w", "crop_h",
}
_SUPPORTED_EFFECTS = {"none", "blur", "grayscale", "warm", "cool"}
_SUPPORTED_FIT_MODES = {"contain", "cover"}


@dataclass
class RenderResult:
    path: str
    quality: QualityReport
    command: list[str]


def _make_light_sweep_image(path: str, width: int, height: int) -> None:
    """Create a diagonal soft specular sweep band PNG for LIGHT_SWEEP transitions."""
    band_w = max(32, int(width * 0.45))
    canvas = Image.new("RGBA", (band_w, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    for x in range(band_w):
        dist = abs(x - band_w / 2.0) / max(1.0, band_w / 2.0)
        alpha = int(max(0.0, (1.0 - dist) ** 2) * 190)
        draw.line([(x, 0), (x, height)], fill=(255, 250, 232, alpha))
    canvas = canvas.rotate(-18, resample=Image.BICUBIC, expand=True)
    if canvas.height < height:
        padded = Image.new("RGBA", (canvas.width, height), (0, 0, 0, 0))
        padded.paste(canvas, (0, (height - canvas.height) // 2))
        canvas = padded
    canvas = canvas.filter(ImageFilter.GaussianBlur(radius=4))
    canvas.save(path)


class TimelineRenderer:
    """Render local assets in a validated schema-v1 timeline through FFmpeg."""

    def __init__(self, executable: Optional[str] = None):
        self.executable = executable or ffmpeg_path()
        if not self.executable:
            raise ValidationError("FFmpeg is required for timeline rendering")

    def render(self, project: Project, asset_paths: Mapping[str, str], destination: str,
               background: str = "#000000", video_codec: str = "libx264",
               audio_codec: str = "aac", timeout_seconds: int = 600,
               loudness_target_lufs: Optional[float] = None,
               preset: Optional[str] = None,
               color_look: Optional[str] = None,
               lut_path: Optional[str] = None,
               polish: Optional[Mapping[str, float]] = None,
               hwaccel: bool = False,
               two_pass_loudnorm: bool = True,
               progress_bar: Optional[Mapping[str, Any]] = None,
               voice_polish: bool = False,
               cache_dir: Optional[str] = None) -> RenderResult:
        with tempfile.TemporaryDirectory(prefix="allskill-timeline-") as temporary_assets:
            return self._render(
                project, asset_paths, destination, temporary_assets,
                background, video_codec, audio_codec, timeout_seconds,
                loudness_target_lufs=loudness_target_lufs,
                preset=preset,
                color_look=color_look,
                lut_path=lut_path,
                polish=polish,
                hwaccel=hwaccel,
                two_pass_loudnorm=two_pass_loudnorm,
                progress_bar=progress_bar,
                voice_polish=voice_polish,
                cache_dir=cache_dir,
            )

    def _validate_clip(self, track_kind: TrackKind, clip) -> None:
        if clip.transition_in not in _SUPPORTED_TRANSITIONS or clip.transition_out not in _SUPPORTED_TRANSITIONS:
            raise ValidationError("Unsupported transition on clip %s" % clip.id)
        if clip.camera_move not in _SUPPORTED_CAMERA_MOVES:
            raise ValidationError(
                "Timeline renderer does not implement camera move: %s"
                % getattr(clip.camera_move, "value", clip.camera_move)
            )
        unsupported_keyframes = set(clip.keyframes) - _SUPPORTED_KEYFRAME_PROPERTIES
        if unsupported_keyframes:
            raise ValidationError(
                "Timeline renderer does not implement keyframes for: %s"
                % ", ".join(sorted(unsupported_keyframes))
            )
        meta = clip.metadata if isinstance(clip.metadata, dict) else {}
        effect = meta.get("effect")
        if effect is not None and str(effect).lower() not in _SUPPORTED_EFFECTS:
            raise ValidationError("Timeline renderer does not implement effect: %s" % effect)
        fit_mode = meta.get("fit_mode", "contain")
        if str(fit_mode).lower() not in _SUPPORTED_FIT_MODES:
            raise ValidationError("Unsupported fit_mode %r (expected contain or cover)" % fit_mode)
        for value in clip.keyframes.get("scale", []):
            if isinstance(value.value, bool) or not isinstance(value.value, (int, float)) or not 0.05 <= value.value <= 8:
                raise ValidationError("Scale keyframes must be numeric and between 0.05 and 8")
        for value in clip.keyframes.get("opacity", []):
            if isinstance(value.value, bool) or not isinstance(value.value, (int, float)) or not 0 <= value.value <= 1:
                raise ValidationError("Opacity keyframes must be numeric and between 0 and 1")
        for value in clip.keyframes.get("rotation", []):
            if isinstance(value.value, bool) or not isinstance(value.value, (int, float)) or not -3600 <= value.value <= 3600:
                raise ValidationError("Rotation keyframes must be numeric degrees within [-3600, 3600]")
        for property_name in ("x", "y"):
            for value in clip.keyframes.get(property_name, []):
                if isinstance(value.value, bool) or not isinstance(value.value, (int, float)):
                    raise ValidationError("%s keyframes must be numeric" % property_name)
        for property_name in ("crop_x", "crop_y"):
            for value in clip.keyframes.get(property_name, []):
                if isinstance(value.value, bool) or not isinstance(value.value, (int, float)) or not 0.0 <= value.value < 1.0:
                    raise ValidationError("%s keyframes must be normalized floats in [0, 1)" % property_name)
        for property_name in ("crop_w", "crop_h"):
            for value in clip.keyframes.get(property_name, []):
                if isinstance(value.value, bool) or not isinstance(value.value, (int, float)) or not 0.05 <= value.value <= 1.0:
                    raise ValidationError("%s keyframes must be normalized floats in [0.05, 1.0]" % property_name)
        static_rot = meta.get("rotation")
        if static_rot is not None and (isinstance(static_rot, bool) or not isinstance(static_rot, (int, float))):
            raise ValidationError("metadata.rotation must be numeric degrees")

    def _render(self, project: Project, asset_paths: Mapping[str, str], destination: str,
                temporary_assets: str, background: str, video_codec: str,
                audio_codec: str, timeout_seconds: int,
                loudness_target_lufs: Optional[float] = None,
                preset: Optional[str] = None,
                color_look: Optional[str] = None,
                lut_path: Optional[str] = None,
                polish: Optional[Mapping[str, float]] = None,
                hwaccel: bool = False,
                two_pass_loudnorm: bool = True,
                progress_bar: Optional[Mapping[str, Any]] = None,
                voice_polish: bool = False,
                cache_dir: Optional[str] = None) -> RenderResult:
        project.require_valid()
        if not project.tracks:
            raise ValidationError("The project has no tracks to render")
        if not background.startswith("#") or len(background) not in (4, 7):
            raise ValidationError("background must be a #RGB or #RRGGBB color")
        enc_preset = get_encoding_preset(preset) if preset else None
        grade_filters = build_grade_filter_chain(color_look=color_look, lut_path=lut_path, polish=polish)
        width, height = project.width, project.height
        layers = []
        input_count = 0
        if cache_dir:
            os.makedirs(cache_dir, exist_ok=True)

        for track_index, track in enumerate(project.tracks):
            if not track.enabled:
                continue
            for clip_index, clip in enumerate(track.clips):
                self._validate_clip(track.kind, clip)
                text_content = clip.metadata.get("text") if isinstance(clip.metadata, dict) else None
                is_native_text = track.kind == TrackKind.TEXT and isinstance(text_content, str)
                if is_native_text:
                    layer_width = int(round(clip.width or width))
                    layer_height = int(round(clip.height or height))
                    if cache_dir:
                        sig_payload = json.dumps(
                            {"t": text_content, "w": layer_width, "h": layer_height, "m": clip.metadata},
                            sort_keys=True, ensure_ascii=False,
                        ).encode("utf-8")
                        digest = hashlib.sha256(sig_payload).hexdigest()[:20]
                        path = os.path.join(cache_dir, "text-%s.png" % digest)
                        if not os.path.isfile(path):
                            render_text_layer(text_content, layer_width, layer_height, clip.metadata).save(path)
                    else:
                        path = os.path.join(temporary_assets, "text-%d-%d.png" % (track_index, clip_index))
                        render_text_layer(text_content, layer_width, layer_height, clip.metadata).save(path)
                else:
                    if clip.asset_id not in asset_paths:
                        raise ValidationError("No local path was supplied for asset_id %s" % clip.asset_id)
                    path = os.path.abspath(os.fspath(asset_paths[clip.asset_id]))
                    if not os.path.isfile(path):
                        raise ValidationError("Timeline asset does not exist: %s" % path)
                layers.append((track_index, track, clip, path))
        if not layers:
            raise ValidationError("The project has no enabled clips to render")

        duration = project.duration
        if duration <= 0 or not math.isfinite(duration):
            raise ValidationError("Project duration must be finite and greater than zero")

        inputs: list[str] = []
        clip_input: Dict[int, int] = {}
        for layer_id, (_track_index, track, clip, path) in enumerate(layers):
            if track.kind in _IMAGE_KINDS:
                bounded_dur = max(0.5, float(clip.source_in + clip.duration + 0.25))
                inputs.extend(["-loop", "1", "-framerate", str(project.fps), "-t", "%.6f" % bounded_dur, "-i", path])
            elif track.kind == TrackKind.VIDEO or clip.metadata.get("media_type") == "video":
                inputs.extend(["-i", path])
            elif track.kind in _AUDIO_KINDS or clip.metadata.get("media_type") == "audio":
                inputs.extend(["-i", path])
            else:
                raise ValidationError("Track %s needs an image, video, or audio media_type" % track.name)
            clip_input[layer_id] = input_count
            input_count += 1

        filters = ["color=c=%s:s=%dx%d:r=%s:d=%.6f,format=rgba[base0]" %
                   (background, width, height, project.fps, duration)]
        visual_layers = [(index, track, clip, path) for index, track, clip, path in layers
                         if track.kind not in _AUDIO_KINDS and clip.metadata.get("media_type") != "audio"]
        visual_layers.sort(key=lambda item: (item[2].z_index, item[0]))
        current = "base0"

        for visual_index, layer in enumerate(visual_layers):
            layer_id = layers.index(layer)
            track, clip = layer[1], layer[2]
            meta = clip.metadata if isinstance(clip.metadata, dict) else {}
            source = clip_input[layer_id]
            w = int(round(clip.width or width))
            h = int(round(clip.height or height))
            if w <= 0 or h <= 0:
                raise ValidationError("Clip dimensions must be positive")
            w_even = max(2, (w // 2) * 2) if w > 1 else w
            h_even = max(2, (h // 2) * 2) if h > 1 else h
            start, end = clip.start, clip.end
            fit_mode = str(meta.get("fit_mode", "contain")).lower()
            normalized = "vnorm%d" % visual_index
            if fit_mode == "cover":
                scale_chain = (
                    "scale=%d:%d:force_original_aspect_ratio=increase,"
                    "crop=%d:%d:(iw-ow)/2:(ih-oh)/2"
                    % (w_even, h_even, w_even, h_even)
                )
            else:
                scale_chain = (
                    "scale=%d:%d:force_original_aspect_ratio=decrease,"
                    "pad=%d:%d:(ow-iw)/2:(oh-ih)/2:color=black@0"
                    % (w_even, h_even, w_even, h_even)
                )
            filters.append(
                "[%d:v:0]trim=start=%.6f:duration=%.6f,setpts=PTS-STARTPTS+%.6f/TB,%s,format=rgba[%s]"
                % (source, clip.source_in, clip.duration, start, scale_chain, normalized)
            )
            stage = normalized

            # Crop (static metadata.crop or normalized crop_* keyframes).
            has_crop_kf = any(k in clip.keyframes for k in ("crop_x", "crop_y", "crop_w", "crop_h"))
            static_crop = meta.get("crop") if isinstance(meta.get("crop"), dict) else None
            if has_crop_kf or static_crop:
                cropped = "vcrop%d" % visual_index
                cx_expr = self._keyframe_expression(
                    clip, "crop_x", float((static_crop or {}).get("x", 0.0)), "t"
                )
                cy_expr = self._keyframe_expression(
                    clip, "crop_y", float((static_crop or {}).get("y", 0.0)), "t"
                )
                cw_expr = self._keyframe_expression(
                    clip, "crop_w", float((static_crop or {}).get("w", 1.0)), "t"
                )
                ch_expr = self._keyframe_expression(
                    clip, "crop_h", float((static_crop or {}).get("h", 1.0)), "t"
                )
                filters.append(
                    "[%s]crop=w='max(2,min(iw,trunc(iw*(%s)/2)*2))':"
                    "h='max(2,min(ih,trunc(ih*(%s)/2)*2))':"
                    "x='max(0,min(iw-ow,iw*(%s)))':"
                    "y='max(0,min(ih-oh,ih*(%s)))',scale=%d:%d,format=rgba[%s]"
                    % (stage, cw_expr, ch_expr, cx_expr, cy_expr, w_even, h_even, cropped)
                )
                stage = cropped

            # Optional explicit visual effect.
            effect = str(meta.get("effect", "none")).lower()
            if effect == "blur":
                eff_out = "veff%d" % visual_index
                sigma = max(0.5, min(40.0, float(meta.get("effect_strength", 6.0))))
                filters.append("[%s]gblur=sigma=%.2f[%s]" % (stage, sigma, eff_out))
                stage = eff_out
            elif effect == "grayscale":
                eff_out = "veff%d" % visual_index
                filters.append("[%s]format=rgba,hue=s=0[%s]" % (stage, eff_out))
                stage = eff_out
            elif effect == "warm":
                eff_out = "veff%d" % visual_index
                filters.append("[%s]colorbalance=rs=0.08:gs=0.02:bs=-0.08[%s]" % (stage, eff_out))
                stage = eff_out
            elif effect == "cool":
                eff_out = "veff%d" % visual_index
                filters.append("[%s]colorbalance=rs=-0.08:gs=0.0:bs=0.08[%s]" % (stage, eff_out))
                stage = eff_out

            # Camera move expression + transition scale/position modifiers.
            # Apply constant-size filters (focus blend, motion blur, rotation, mask, light sweep,
            # opacity) BEFORE dynamic scale=eval=frame so filters like FFmpeg blend cannot freeze
            # frame dimensions at frame 0 and introduce black right/bottom strips on zoom.
            depth = float(meta.get("depth", 1.0))
            depth = max(0.1, min(3.0, depth))
            motion_scale, motion_x, motion_y = self._camera_expressions(
                clip.camera_move, start, clip.duration, w_even, h_even, depth=depth
            )
            trans_scale, trans_x, trans_y = self._transition_motion_expressions(
                clip, start, end, w_even, h_even, depth=depth
            )
            scale_expr = "(%s)*(%s)*(%s)" % (
                motion_scale,
                trans_scale,
                self._keyframe_expression(clip, "scale", 1.0, time_var="t"),
            )
            needs_scale = (
                clip.camera_move != CameraMove.STATIC
                or bool(clip.keyframes.get("scale"))
                or clip.transition_in in (TransitionKind.SEAMLESS_ZOOM, TransitionKind.PARALLAX)
                or clip.transition_out in (TransitionKind.SEAMLESS_ZOOM, TransitionKind.PARALLAX)
            )

            # Rack focus camera move OR Focus transition (sharp <-> blurred blend).
            if clip.camera_move == CameraMove.RACK_FOCUS or \
                    clip.transition_in == TransitionKind.FOCUS or \
                    clip.transition_out == TransitionKind.FOCUS:
                focused = "vfoc%d" % visual_index
                blur_sigma = max(2.0, min(28.0, float(meta.get("focus_blur", 9.0))))
                blur_weight = self._focus_blur_weight(clip, start, end)
                s_a = "vfoca%d" % visual_index
                s_b = "vfocb%d" % visual_index
                s_bb = "vfocbb%d" % visual_index
                filters.append("[%s]split=2[%s][%s]" % (stage, s_a, s_b))
                filters.append("[%s]gblur=sigma=%.2f[%s]" % (s_b, blur_sigma, s_bb))
                filters.append(
                    "[%s][%s]blend=all_expr='A*(1-(%s))+B*(%s)'[%s]"
                    % (s_a, s_bb, blur_weight, blur_weight, focused)
                )
                stage = focused

            # Directional motion blur for WHIP_PAN, WHIP, or MOTION_BLUR transitions.
            blur_window = self._motion_blur_window(clip, start, end)
            if blur_window is not None:
                mblur = "vmblur%d" % visual_index
                enable_expr, size_x = blur_window
                filters.append(
                    "[%s]avgblur=sizeX=%d:sizeY=1:enable='%s'[%s]"
                    % (stage, size_x, enable_expr, mblur)
                )
                stage = mblur

            # Rotation (static metadata.rotation or rotation keyframes).
            rot_frames = clip.keyframes.get("rotation")
            static_rot = meta.get("rotation")
            if rot_frames or (static_rot is not None and float(static_rot) != 0.0):
                rotated = "vrot%d" % visual_index
                rot_deg = (
                    self._keyframe_expression(clip, "rotation", float(static_rot or 0.0), time_var="t")
                    if rot_frames else "%.6f" % float(static_rot)
                )
                filters.append(
                    "[%s]format=rgba,rotate=a='(%s)*PI/180':c=black@0:ow=iw:oh=ih[%s]"
                    % (stage, rot_deg, rotated)
                )
                stage = rotated

            # Mask reveal directional wipe transition.
            if clip.transition_in == TransitionKind.MASK_REVEAL or clip.transition_out == TransitionKind.MASK_REVEAL:
                masked = "vmask%d" % visual_index
                trans_d = min(0.5, clip.duration / 2.0)
                rtl = str(meta.get("mask_direction", "right_to_left")).lower() != "left_to_right"
                pin = "min(1\\,max(0\\,(T-%.6f)/%.6f))" % (start, trans_d) if clip.transition_in == TransitionKind.MASK_REVEAL else "1"
                pout = "min(1\\,max(0\\,(%.6f-T)/%.6f))" % (end, trans_d) if clip.transition_out == TransitionKind.MASK_REVEAL else "1"
                p_expr = "min(%s\\,%s)" % (pin, pout)
                alpha_cond = ("gte(X\\,W*(1-(%s)))" % p_expr) if rtl else ("lte(X\\,W*(%s))" % p_expr)
                filters.append(
                    "[%s]format=rgba,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='if(%s\\,alpha(X,Y)\\,0)'[%s]"
                    % (stage, alpha_cond, masked)
                )
                stage = masked

            # Light sweep specular overlay transition (trim sweep strictly to its active window).
            if clip.transition_in == TransitionKind.LIGHT_SWEEP or clip.transition_out == TransitionKind.LIGHT_SWEEP:
                sweep_path = os.path.join(temporary_assets, "sweep-%d.png" % visual_index)
                _make_light_sweep_image(sweep_path, w_even, h_even)
                trans_d = min(0.55, clip.duration / 2.0)
                sweep_windows = []
                if clip.transition_in == TransitionKind.LIGHT_SWEEP:
                    sweep_windows.append((start, trans_d))
                if clip.transition_out == TransitionKind.LIGHT_SWEEP:
                    sweep_windows.append((end - trans_d, trans_d))
                for sw_idx, (sw_start, sw_dur) in enumerate(sweep_windows):
                    inputs.extend([
                        "-loop", "1", "-framerate", str(project.fps),
                        "-t", "%.6f" % max(0.2, sw_dur + 0.05), "-i", sweep_path,
                    ])
                    sweep_idx = input_count
                    input_count += 1
                    sweep_out = "vsweep%d_%d" % (visual_index, sw_idx)
                    sweep_prep = "vswp%d_%d" % (visual_index, sw_idx)
                    filters.append(
                        "[%d:v:0]trim=duration=%.6f,setpts=PTS-STARTPTS+%.6f/TB,format=rgba[%s]"
                        % (sweep_idx, sw_dur, sw_start, sweep_prep)
                    )
                    sw_enable = "between(t\\,%.6f\\,%.6f)" % (sw_start, sw_start + sw_dur)
                    sw_x = "(-w+(W+w)*min(1\\,max(0\\,(t-%.6f)/%.6f)))" % (sw_start, sw_dur)
                    filters.append(
                        "[%s][%s]overlay=x='%s':y=0:eval=frame:enable='%s':eof_action=pass:repeatlast=0:shortest=0[%s]"
                        % (stage, sweep_prep, sw_x, sw_enable, sweep_out)
                    )
                    stage = sweep_out

            # Opacity (static or keyframed).
            out = "vclip%d" % visual_index
            opacity_frames = clip.keyframes.get("opacity")
            if opacity_frames:
                alpha = self._keyframe_expression(clip, "opacity", clip.opacity, time_var="T")
                filters.append(
                    "[%s]format=rgba,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='alpha(X,Y)*(%s)'[%s]"
                    % (stage, alpha, out)
                )
            elif clip.opacity != 1.0:
                filters.append("[%s]colorchannelmixer=aa=%.6f[%s]" % (stage, clip.opacity, out))
            else:
                filters.append("[%s]null[%s]" % (stage, out))

            # Dynamic zoom / scale keyframes run after constant-size filters to avoid frozen frame bounds.
            if needs_scale:
                zoomed = "vzoom%d" % visual_index
                filters.append(
                    "[%s]scale=w='max(2,trunc(%d*(%s)/2)*2)':"
                    "h='max(2,trunc(%d*(%s)/2)*2)':eval=frame[%s]"
                    % (out, w_even, scale_expr, h_even, scale_expr, zoomed)
                )
                out = zoomed

            # Alpha fades for fade-style transitions.
            fade_kinds = {
                TransitionKind.FADE,
                TransitionKind.CROSS_DISSOLVE,
                TransitionKind.MOTION_BLUR,
                TransitionKind.PARALLAX,
                TransitionKind.SEAMLESS_ZOOM,
                TransitionKind.LIGHT_SWEEP,
            }
            if clip.transition_in in fade_kinds or clip.transition_out in fade_kinds:
                faded = "vfade%d" % visual_index
                filters.append("[%s]%s[%s]" % (out, self._fade_filters(clip, start, end, fade_kinds), faded))
                out = faded

            # Logo anchor support when track is LOGO and metadata.anchor is specified with default (0, 0).
            base_x, base_y = clip.x, clip.y
            if track.kind == TrackKind.LOGO and meta.get("anchor") and clip.x == 0 and clip.y == 0:
                margin = float(meta.get("margin", 40.0))
                base_x, base_y = anchor_position(str(meta["anchor"]), width, height, w_even, h_even, margin, margin)

            composed = "vout%d" % visual_index
            enable = "between(t\\,%.6f\\,%.6f)" % (start, end)
            position_x = self._keyframe_expression(clip, "x", base_x, time_var="t")
            position_y = self._keyframe_expression(clip, "y", base_y, time_var="t")
            x_expr = "(%s)+(%s)+(%s)+(%d-(%d*(%s)))/2" % (
                position_x, motion_x, trans_x, w_even, w_even, scale_expr
            )
            y_expr = "(%s)+(%s)+(%s)+(%d-(%d*(%s)))/2" % (
                position_y, motion_y, trans_y, h_even, h_even, scale_expr
            )
            filters.append(
                "[%s][%s]overlay=x='%s':y='%s':eval=frame:enable='%s':eof_action=pass:shortest=0[%s]"
                % (current, out, x_expr, y_expr, enable, composed)
            )
            current = composed

        # Optional broadcast animated progress bar across full video duration.
        if progress_bar and bool(progress_bar.get("enabled", True)):
            def _ff_color(val: str) -> str:
                s = str(val).strip()
                if s.startswith("#") and len(s) == 9:
                    rgb = s[1:7]
                    alpha = int(s[7:9], 16) / 255.0
                    return "0x%s@%.3f" % (rgb, alpha)
                if s.startswith("#") and len(s) == 7:
                    return "0x" + s[1:]
                return s
            pb_h = max(2, min(40, int(progress_bar.get("height", max(4, round(min(width, height) * 0.006))))))
            pb_pos = str(progress_bar.get("position", "bottom")).lower()
            pb_y = 0 if pb_pos == "top" else (height - pb_h)
            pb_color = _ff_color(str(progress_bar.get("color", "#F4C430")))
            pb_bg = _ff_color(str(progress_bar.get("bg_color", "#FFFFFF28")))
            filters.append(
                "color=c=%s:s=%dx%d:r=%s:d=%.6f,format=rgba[pbbg]"
                % (pb_bg, width, pb_h, project.fps, duration)
            )
            filters.append(
                "color=c=%s:s=%dx%d:r=%s:d=%.6f,format=rgba[pbfg]"
                % (pb_color, width, pb_h, project.fps, duration)
            )
            filters.append("[%s][pbbg]overlay=x=0:y=%d:eof_action=pass[vpbbg]" % (current, pb_y))
            filters.append(
                "[vpbbg][pbfg]overlay=x='-w+W*min(1\\,max(0\\,t/%.6f))':y=%d:eval=frame:eof_action=pass[vpbar]"
                % (duration, pb_y)
            )
            current = "vpbar"

        # Optional broadcast color grading / LUT / polish chain + explicit triple bt709 metadata.
        final_pix_fmt = enc_preset.pix_fmt if enc_preset else "yuv420p"
        bt709_tag = (
            ",setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709"
            if (enc_preset and enc_preset.tag_bt709) else ""
        )
        if grade_filters:
            pre_fmt = "rgb24" if lut_path else "yuv420p"
            filters.append(
                "[%s]format=%s,%s,format=%s%s[vfinal]"
                % (current, pre_fmt, ",".join(grade_filters), final_pix_fmt, bt709_tag)
            )
        else:
            filters.append("[%s]format=%s%s[vfinal]" % (current, final_pix_fmt, bt709_tag))

        audio_layers = [(index, track, clip, path) for index, track, clip, path in layers
                        if track.kind in _AUDIO_KINDS or clip.metadata.get("media_type") == "audio"]
        audio_labels = []
        audio_pre_filters: List[str] = []
        for audio_index, layer in enumerate(audio_layers):
            layer_id = layers.index(layer)
            track, clip = layer[1], layer[2]
            source = clip_input[layer_id]
            label = "aclip%d" % audio_index
            gain = track.gain_db + clip.gain_db
            voice_chain = ""
            if voice_polish and track.kind == TrackKind.VOICE:
                voice_chain = (
                    "highpass=f=80,"
                    "equalizer=f=220:t=q:w=1.2:g=-1.5,"
                    "equalizer=f=3200:t=q:w=1.0:g=2.5,"
                    "acompressor=threshold=-20dB:ratio=3:attack=8:release=120,"
                )
            line = (
                "[%d:a:0]atrim=start=%.6f:duration=%.6f,asetpts=PTS-STARTPTS,"
                "%svolume=%.6fdB,adelay=%d:all=1,apad,atrim=duration=%.6f[%s]"
                % (source, clip.source_in, clip.duration, voice_chain, gain,
                   int(round(clip.start * 1000)), duration, label)
            )
            filters.append(line)
            audio_pre_filters.append(line)
            audio_labels.append("[%s]" % label)
        graph_path = os.path.join(temporary_assets, "loudnorm-graph.txt") if audio_pre_filters else None
        if audio_labels:
            tail = "alimiter=limit=0.95"
            if loudness_target_lufs is not None:
                measured = (
                    self._measure_loudnorm(
                        inputs, audio_pre_filters, audio_labels,
                        loudness_target_lufs, timeout_seconds, graph_path=graph_path,
                    )
                    if two_pass_loudnorm else None
                )
                if measured:
                    tail = (
                        "loudnorm=I=%.2f:TP=-1.0:LRA=11.0:"
                        "measured_I=%.2f:measured_TP=%.2f:measured_LRA=%.2f:"
                        "measured_thresh=%.2f:offset=%.2f:linear=true,%s"
                        % (
                            float(loudness_target_lufs),
                            measured["input_i"],
                            measured["input_tp"],
                            measured["input_lra"],
                            measured["input_thresh"],
                            measured["target_offset"],
                            tail,
                        )
                    )
                else:
                    tail = "loudnorm=I=%.2f:TP=-1.0:LRA=11.0,%s" % (float(loudness_target_lufs), tail)
            stereo_tail = (
                "aformat=channel_layouts=stereo,"
                if (enc_preset and enc_preset.name != "draft") else ""
            )
            filters.append(
                "%samix=inputs=%d:duration=longest:dropout_transition=0,%s%s[afinal]"
                % ("".join(audio_labels), len(audio_labels), stereo_tail, tail)
            )

        destination = os.path.abspath(destination)
        os.makedirs(os.path.dirname(destination), exist_ok=True)
        if enc_preset:
            chosen_vcodec, v_args = resolve_encoder_args(self.executable, enc_preset, project.fps, hwaccel=hwaccel)
            chosen_acodec = enc_preset.audio_codec
            a_args = ["-ar", str(enc_preset.audio_sample_rate)]
            if enc_preset.audio_bitrate:
                a_args.extend(["-b:a", enc_preset.audio_bitrate])
        else:
            chosen_vcodec, v_args = video_codec, []
            chosen_acodec, a_args = audio_codec, ["-b:a", "192k"]

        filtergraph_path = os.path.join(temporary_assets, "filtergraph.txt")
        with open(filtergraph_path, "w", encoding="utf-8") as fg_fh:
            fg_fh.write(";\n".join(filters))
        fc_flag = self._filter_complex_file_flag()
        command = [self.executable, "-hide_banner", "-loglevel", "error", "-y", *inputs,
                   fc_flag, filtergraph_path, "-map", "[vfinal]"]
        if audio_labels:
            command.extend(["-map", "[afinal]", "-c:a", chosen_acodec, *a_args])
        command.extend(["-c:v", chosen_vcodec, *v_args, "-pix_fmt", final_pix_fmt, "-r", str(project.fps),
                        "-t", "%.6f" % duration])
        if destination.lower().endswith((".mp4", ".mov", ".m4v")):
            command.extend(["-movflags", "+faststart"])
        command.append(destination)
        result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, timeout=timeout_seconds)
        if result.returncode:
            raise RuntimeError("FFmpeg timeline render failed: %s" % (result.stderr[-4000:] or result.stdout[-4000:]))
        report = inspect_video(
            destination,
            executable=self.executable,
            expected_width=width,
            expected_height=height,
            expected_fps=project.fps,
            expected_duration=duration,
        )
        return RenderResult(destination, report, command)

    def _filter_complex_file_flag(self) -> str:
        """Select -/filter_complex (FFmpeg 7+/9+) or -filter_complex_script (legacy FFmpeg)."""
        cached = getattr(self, "_cached_fc_flag", None)
        if cached:
            return cached
        flag = "-/filter_complex"
        try:
            with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as tf:
                tf.write("color=c=black:s=16x16:d=0.1[v]")
                tf_path = tf.name
            try:
                probe = subprocess.run(
                    [self.executable, "-hide_banner", "-loglevel", "error", "-/filter_complex", tf_path,
                     "-map", "[v]", "-frames:v", "1", "-f", "null", "-"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=8,
                )
                flag = "-/filter_complex" if probe.returncode == 0 else "-filter_complex_script"
            finally:
                try:
                    os.remove(tf_path)
                except OSError:
                    pass
        except (OSError, subprocess.SubprocessError):
            flag = "-/filter_complex"
        self._cached_fc_flag = flag
        return flag

    def _measure_loudnorm(
        self,
        inputs: List[str],
        audio_pre_filters: List[str],
        audio_labels: List[str],
        target_lufs: float,
        timeout_seconds: int,
        graph_path: Optional[str] = None,
    ) -> Optional[Dict[str, float]]:
        """Run EBU R128 pass 1 measurement; return None on silence or non-finite values."""
        graph = audio_pre_filters + [
            "%samix=inputs=%d:duration=longest:dropout_transition=0,"
            "loudnorm=I=%.2f:TP=-1.0:LRA=11.0:print_format=json[ameas]"
            % ("".join(audio_labels), len(audio_labels), float(target_lufs))
        ]
        fc_args: List[str]
        if graph_path:
            with open(graph_path, "w", encoding="utf-8") as gh:
                gh.write(";\n".join(graph))
            fc_args = [self._filter_complex_file_flag(), graph_path]
        else:
            fc_args = ["-filter_complex", ";".join(graph)]
        cmd = [
            self.executable, "-hide_banner", "-loglevel", "info",
            *inputs, *fc_args,
            "-map", "[ameas]", "-vn", "-f", "null", "-",
        ]
        try:
            res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                 text=True, timeout=min(180, timeout_seconds))
        except (OSError, subprocess.SubprocessError):
            return None
        match = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", res.stderr or "", re.DOTALL)
        if not match:
            return None
        try:
            raw = json.loads(match.group(0))
            parsed = {
                "input_i": float(raw["input_i"]),
                "input_tp": float(raw["input_tp"]),
                "input_lra": float(raw["input_lra"]),
                "input_thresh": float(raw["input_thresh"]),
                "target_offset": float(raw["target_offset"]),
            }
        except (KeyError, TypeError, ValueError):
            return None
        if not all(math.isfinite(v) for v in parsed.values()):
            return None
        return parsed

    @staticmethod
    def _keyframe_expression(clip, property_name: str, default: float, time_var: str) -> str:
        frames = clip.keyframes.get(property_name, [])
        if not frames:
            return "%.9f" % float(default)

        def number(value):
            return "%.9f" % float(value)

        first = frames[0]
        expression = number(frames[-1].value)
        for left, right in reversed(list(zip(frames, frames[1:]))):
            if left.interpolation == "hold":
                segment = number(left.value)
            else:
                start_time = clip.start + left.at
                duration = right.at - left.at
                progress = "((%s-%.9f)/%.9f)" % (time_var, start_time, duration)
                if left.interpolation == "ease_in_out":
                    progress = "((%s)*(%s)*(3-2*(%s)))" % (progress, progress, progress)
                elif left.interpolation == "ease_in_cubic":
                    progress = "pow(%s\\,3)" % progress
                elif left.interpolation == "ease_out_cubic":
                    progress = "(1-pow(1-(%s)\\,3))" % progress
                elif left.interpolation == "ease_out_expo":
                    progress = "if(gte(%s\\,1)\\,1\\,1-pow(2\\,-10*(%s)))" % (progress, progress)
                elif left.interpolation == "ease_out_back":
                    progress = "(1+2.70158*pow((%s)-1\\,3)+1.70158*pow((%s)-1\\,2))" % (progress, progress)
                elif left.interpolation == "spring":
                    progress = "(1-exp(-6*(%s))*cos(12*(%s)))" % (progress, progress)
                segment = "(%s+(%s-%s)*(%s))" % (
                    number(left.value), number(right.value), number(left.value), progress
                )
            expression = "if(lt(%s\\,%.9f)\\,%s\\,%s)" % (
                time_var, clip.start + right.at, segment, expression
            )
        expression = "if(lt(%s\\,%.9f)\\,%s\\,%s)" % (
            time_var, clip.start + first.at, number(first.value), expression
        )
        return expression

    @staticmethod
    def _camera_expressions(move: CameraMove, start: float, duration: float,
                            width: int, height: int, depth: float = 1.0) -> Tuple[str, str, str]:
        if move == CameraMove.STATIC:
            return "1", "0", "0"
        progress = "min(1\\,max(0\\,(t-%.9f)/%.9f))" % (start, duration)
        eased = "((%s)*(%s)*(3-2*(%s)))" % (progress, progress, progress)
        if move == CameraMove.PUSH_IN:
            return "(1+0.12*(%s))" % eased, "0", "0"
        if move == CameraMove.PULL_OUT:
            return "(1.12-0.12*(%s))" % eased, "0", "0"
        if move in (CameraMove.PAN_LEFT, CameraMove.PAN_RIGHT):
            direction = 1 if move == CameraMove.PAN_LEFT else -1
            return "1.12", "(%d*%.9f*(%s))" % (direction, width * 0.06, eased), "0"
        if move in (CameraMove.TILT_UP, CameraMove.TILT_DOWN):
            direction = 1 if move == CameraMove.TILT_UP else -1
            return "1.12", "0", "(%d*%.9f*(%s))" % (direction, height * 0.06, eased)
        if move == CameraMove.ORBIT:
            angle = "(2*PI*(%s))" % eased
            return (
                "(1.16+0.04*sin(PI*(%s)))" % eased,
                "(%.9f*sin(%s))" % (width * 0.055, angle),
                "(%.9f*cos(%s)-%.9f)" % (height * 0.035, angle, height * 0.035),
            )
        if move == CameraMove.PARALLAX:
            shift = width * 0.05 * depth
            scale_base = 1.08 + 0.06 * min(1.5, depth)
            return "%.6f" % scale_base, "(%.9f*(2*(%s)-1))" % (shift, eased), "0"
        if move == CameraMove.WHIP_PAN:
            whip_dur = max(0.08, min(0.32, duration * 0.35))
            wp = "min(1\\,max(0\\,(t-%.9f)/%.9f))" % (start, whip_dur)
            fast = "(1-pow(1-(%s)\\,3))" % wp
            return "1.22", "(%.9f*(1-(%s)))" % (width * 0.14, fast), "0"
        if move == CameraMove.RACK_FOCUS:
            return "(1+0.05*(%s))" % eased, "0", "0"
        if move == CameraMove.TRACKING:
            return (
                "(1.08+0.08*(%s))" % eased,
                "(%.9f*(1-2*(%s)))" % (width * 0.05, eased),
                "(%.9f*sin(2*PI*(%s)))" % (height * 0.012, eased),
            )
        if move == CameraMove.DOLLY_ZOOM:
            # Single-layer 2D approximation: strong zoom ramp with subtle vertical anchor compensation.
            return "(1+0.28*(%s))" % eased, "0", "(-%.9f*(%s))" % (height * 0.02, eased)
        raise ValidationError("Timeline renderer does not implement camera move: %s" % move)

    @staticmethod
    def _transition_motion_expressions(clip, start: float, end: float,
                                       width: int, height: int, depth: float = 1.0) -> Tuple[str, str, str]:
        td = min(0.45, clip.duration / 2.0)
        scales = []
        xs = []
        ys = []
        if clip.transition_in == TransitionKind.SEAMLESS_ZOOM:
            p = "min(1\\,max(0\\,(t-%.6f)/%.6f))" % (start, td)
            scales.append("(1+0.35*pow(1-(%s)\\,2))" % p)
        if clip.transition_out == TransitionKind.SEAMLESS_ZOOM:
            p = "min(1\\,max(0\\,(%.6f-t)/%.6f))" % (end, td)
            scales.append("(1+0.35*pow(1-(%s)\\,2))" % p)
        if clip.transition_in == TransitionKind.WHIP:
            p = "min(1\\,max(0\\,(t-%.6f)/%.6f))" % (start, td)
            xs.append("(%.6f*pow(1-(%s)\\,3))" % (width * 0.35, p))
        if clip.transition_out == TransitionKind.WHIP:
            p = "min(1\\,max(0\\,(%.6f-t)/%.6f))" % (end, td)
            xs.append("(-%.6f*pow(1-(%s)\\,3))" % (width * 0.35, p))
        if clip.transition_in == TransitionKind.PARALLAX:
            p = "min(1\\,max(0\\,(t-%.6f)/%.6f))" % (start, td)
            xs.append("(%.6f*(1-(%s)))" % (width * 0.12 * depth, p))
        if clip.transition_out == TransitionKind.PARALLAX:
            p = "min(1\\,max(0\\,(%.6f-t)/%.6f))" % (end, td)
            xs.append("(-%.6f*(1-(%s)))" % (width * 0.12 * depth, p))
        scale_expr = "*".join(scales) if scales else "1"
        x_expr = "+".join(xs) if xs else "0"
        y_expr = "+".join(ys) if ys else "0"
        return scale_expr, x_expr, y_expr

    @staticmethod
    def _focus_blur_weight(clip, start: float, end: float) -> str:
        td = min(0.5, clip.duration / 2.0)
        parts = []
        if clip.camera_move == CameraMove.RACK_FOCUS:
            p = "min(1\\,max(0\\,(T-%.6f)/%.6f))" % (start, min(0.9, clip.duration * 0.65))
            parts.append("(1-(%s))" % p)
        if clip.transition_in == TransitionKind.FOCUS:
            p = "min(1\\,max(0\\,(T-%.6f)/%.6f))" % (start, td)
            parts.append("(1-(%s))" % p)
        if clip.transition_out == TransitionKind.FOCUS:
            p = "min(1\\,max(0\\,(%.6f-T)/%.6f))" % (end, td)
            parts.append("(1-(%s))" % p)
        return "min(1\\,max(0\\,%s))" % "+".join(parts) if parts else "0"

    @staticmethod
    def _motion_blur_window(clip, start: float, end: float) -> Optional[Tuple[str, int]]:
        windows = []
        size_x = 12
        if clip.camera_move == CameraMove.WHIP_PAN:
            wd = max(0.08, min(0.28, clip.duration * 0.3))
            windows.append("between(t\\,%.6f\\,%.6f)" % (start, start + wd))
            size_x = 18
        td = max(0.06, min(0.32, clip.duration / 2.0))
        if clip.transition_in in (TransitionKind.WHIP, TransitionKind.MOTION_BLUR):
            windows.append("between(t\\,%.6f\\,%.6f)" % (start, start + td))
        if clip.transition_out in (TransitionKind.WHIP, TransitionKind.MOTION_BLUR):
            windows.append("between(t\\,%.6f\\,%.6f)" % (end - td, end))
        if not windows:
            return None
        return "+".join(windows), size_x

    @staticmethod
    def _fade_filters(clip, start: float, end: float, fade_kinds) -> str:
        pieces = []
        fade_duration = min(0.5, clip.duration / 2.0)
        if clip.transition_in in fade_kinds:
            pieces.append("fade=t=in:st=%.6f:d=%.6f:alpha=1" % (start, fade_duration))
        if clip.transition_out in fade_kinds:
            pieces.append("fade=t=out:st=%.6f:d=%.6f:alpha=1" % (end - fade_duration, fade_duration))
        return ",".join(pieces) if pieces else "null"
