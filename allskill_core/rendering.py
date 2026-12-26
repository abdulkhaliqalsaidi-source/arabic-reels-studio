"""Local FFmpeg timeline compositor for schema-v1 projects."""

from __future__ import annotations

import math
import os
import subprocess
import tempfile
from dataclasses import dataclass
from typing import Dict, Mapping, Optional

from .errors import ValidationError
from .quality import QualityReport, ffmpeg_path, inspect_video
from .text_layer import render_text_layer
from .timeline import CameraMove, Project, TrackKind, TransitionKind


_AUDIO_KINDS = {TrackKind.VOICE, TrackKind.MUSIC, TrackKind.SOUND_EFFECTS}
_IMAGE_KINDS = {TrackKind.BACKGROUND, TrackKind.CHARACTER, TrackKind.IMAGE,
                TrackKind.TEXT, TrackKind.LOGO, TrackKind.MOTION_GRAPHICS}
_SUPPORTED_TRANSITIONS = {
    TransitionKind.NONE,
    TransitionKind.FADE,
    TransitionKind.CROSS_DISSOLVE,
    TransitionKind.MATCH_CUT,
}
_SUPPORTED_CAMERA_MOVES = {
    CameraMove.STATIC,
    CameraMove.PUSH_IN,
    CameraMove.PULL_OUT,
    CameraMove.PAN_LEFT,
    CameraMove.PAN_RIGHT,
    CameraMove.TILT_UP,
    CameraMove.TILT_DOWN,
}
_SUPPORTED_KEYFRAME_PROPERTIES = {"x", "y", "scale", "opacity"}


@dataclass
class RenderResult:
    path: str
    quality: QualityReport
    command: list[str]


class TimelineRenderer:
    """Render local assets in a validated schema-v1 timeline through FFmpeg."""

    def __init__(self, executable: Optional[str] = None):
        self.executable = executable or ffmpeg_path()
        if not self.executable:
            raise ValidationError("FFmpeg is required for timeline rendering")

    def render(self, project: Project, asset_paths: Mapping[str, str], destination: str,
               background: str = "#000000", video_codec: str = "libx264",
               audio_codec: str = "aac", timeout_seconds: int = 600) -> RenderResult:
        with tempfile.TemporaryDirectory(prefix="allskill-timeline-") as temporary_assets:
            return self._render(
                project, asset_paths, destination, temporary_assets,
                background, video_codec, audio_codec, timeout_seconds,
            )

    def _render(self, project: Project, asset_paths: Mapping[str, str], destination: str,
                temporary_assets: str, background: str, video_codec: str,
                audio_codec: str, timeout_seconds: int) -> RenderResult:
        project.require_valid()
        if not project.tracks:
            raise ValidationError("The project has no tracks to render")
        if not background.startswith("#") or len(background) not in (4, 7):
            raise ValidationError("background must be a #RGB or #RRGGBB color")
        width, height = project.width, project.height
        layers = []
        for track_index, track in enumerate(project.tracks):
            if not track.enabled:
                continue
            for clip_index, clip in enumerate(track.clips):
                text_content = clip.metadata.get("text") if isinstance(clip.metadata, dict) else None
                is_native_text = track.kind == TrackKind.TEXT and isinstance(text_content, str)
                if is_native_text:
                    path = os.path.join(temporary_assets, "text-%d-%d.png" % (track_index, clip_index))
                    layer_width = int(clip.width or width)
                    layer_height = int(clip.height or height)
                    render_text_layer(text_content, layer_width, layer_height, clip.metadata).save(path)
                else:
                    if clip.asset_id not in asset_paths:
                        raise ValidationError("No local path was supplied for asset_id %s" % clip.asset_id)
                    path = os.path.abspath(os.fspath(asset_paths[clip.asset_id]))
                    if not os.path.isfile(path):
                        raise ValidationError("Timeline asset does not exist: %s" % path)
                if clip.transition_in not in _SUPPORTED_TRANSITIONS or clip.transition_out not in _SUPPORTED_TRANSITIONS:
                    raise ValidationError(
                        "Timeline renderer supports none, fade, cross_dissolve, and match_cut transitions"
                    )
                unsupported_keyframes = set(clip.keyframes) - _SUPPORTED_KEYFRAME_PROPERTIES
                if unsupported_keyframes:
                    raise ValidationError(
                        "Timeline renderer does not implement keyframes for: %s"
                        % ", ".join(sorted(unsupported_keyframes))
                    )
                if clip.camera_move not in _SUPPORTED_CAMERA_MOVES:
                    raise ValidationError(
                        "Timeline renderer does not implement camera move: %s"
                        % getattr(clip.camera_move, "value", clip.camera_move)
                    )
                for value in clip.keyframes.get("scale", []):
                    if isinstance(value.value, bool) or not isinstance(value.value, (int, float)) or not 0.05 <= value.value <= 8:
                        raise ValidationError("Scale keyframes must be numeric and between 0.05 and 8")
                for value in clip.keyframes.get("opacity", []):
                    if isinstance(value.value, bool) or not isinstance(value.value, (int, float)) or not 0 <= value.value <= 1:
                        raise ValidationError("Opacity keyframes must be numeric and between 0 and 1")
                for property_name in ("x", "y"):
                    for value in clip.keyframes.get(property_name, []):
                        if isinstance(value.value, bool) or not isinstance(value.value, (int, float)):
                            raise ValidationError("%s keyframes must be numeric" % property_name)
                layers.append((track_index, track, clip, path))
        if not layers:
            raise ValidationError("The project has no enabled clips to render")

        duration = project.duration
        if duration <= 0 or not math.isfinite(duration):
            raise ValidationError("Project duration must be finite and greater than zero")
        inputs: list[str] = []
        clip_input = {}
        for layer_id, (_track_index, track, clip, path) in enumerate(layers):
            if track.kind in _IMAGE_KINDS:
                inputs.extend(["-loop", "1", "-framerate", str(project.fps), "-i", path])
            elif track.kind == TrackKind.VIDEO or clip.metadata.get("media_type") == "video":
                inputs.extend(["-i", path])
            elif track.kind in _AUDIO_KINDS or clip.metadata.get("media_type") == "audio":
                inputs.extend(["-i", path])
            else:
                raise ValidationError("Track %s needs an image, video, or audio media_type" % track.name)
            # Number of preceding FFmpeg inputs, independent of optional input flags.
            clip_input[layer_id] = sum(1 for item in layers[:layer_id]
                                       if item[1].kind in _IMAGE_KINDS or item[1].kind == TrackKind.VIDEO
                                       or item[1].kind in _AUDIO_KINDS
                                       or item[2].metadata.get("media_type") in ("video", "audio"))

        filters = ["color=c=%s:s=%dx%d:r=%s:d=%.6f,format=rgba[base0]" %
                   (background, width, height, project.fps, duration)]
        visual_layers = [(index, track, clip, path) for index, track, clip, path in layers
                         if track.kind not in _AUDIO_KINDS and clip.metadata.get("media_type") != "audio"]
        visual_layers.sort(key=lambda item: (item[2].z_index, item[0]))
        current = "base0"
        for visual_index, layer in enumerate(visual_layers):
            layer_id = layers.index(layer)
            track, clip = layer[1], layer[2]
            source = clip_input[layer_id]
            out = "vclip%d" % visual_index
            w = int(clip.width or width)
            h = int(clip.height or height)
            if w <= 0 or h <= 0:
                raise ValidationError("Clip dimensions must be positive")
            start, end = clip.start, clip.end
            normalized = "vnorm%d" % visual_index
            zoomed = "vzoom%d" % visual_index
            motion_scale, motion_x, motion_y = self._camera_expressions(
                clip.camera_move, start, clip.duration, w, h
            )
            scale_expr = "(%s)*(%s)" % (
                motion_scale, self._keyframe_expression(clip, "scale", 1.0, time_var="t")
            )
            filters.append(
                "[%d:v:0]trim=start=%.6f:duration=%.6f,setpts=PTS-STARTPTS+%.6f/TB,"
                "scale=%d:%d:force_original_aspect_ratio=decrease,"
                "pad=%d:%d:(ow-iw)/2:(oh-ih)/2:color=black@0,format=rgba[%s]"
                % (source, clip.source_in, clip.duration, start, w, h, w, h, normalized)
            )
            if clip.camera_move != CameraMove.STATIC or clip.keyframes.get("scale"):
                filters.append(
                    "[%s]scale=w='max(2,trunc(%d*(%s)/2)*2)':"
                    "h='max(2,trunc(%d*(%s)/2)*2)':eval=frame[%s]"
                    % (normalized, w, scale_expr, h, scale_expr, zoomed)
                )
            else:
                zoomed = normalized
            opacity_frames = clip.keyframes.get("opacity")
            if opacity_frames:
                alpha = self._keyframe_expression(clip, "opacity", clip.opacity, time_var="T")
                filters.append(
                    "[%s]format=rgba,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='alpha(X,Y)*(%s)'[%s]"
                    % (zoomed, alpha, out)
                )
            elif clip.opacity != 1.0:
                filters.append("[%s]colorchannelmixer=aa=%.6f[%s]" % (zoomed, clip.opacity, out))
            else:
                filters.append("[%s]null[%s]" % (zoomed, out))
            if clip.transition_in in (TransitionKind.FADE, TransitionKind.CROSS_DISSOLVE) or \
                    clip.transition_out in (TransitionKind.FADE, TransitionKind.CROSS_DISSOLVE):
                faded = "vfade%d" % visual_index
                filters.append("[%s]%s[%s]" %
                               (out, self._fade_filters(clip, start, end), faded))
                out = faded
            composed = "vout%d" % visual_index
            enable = "between(t\\,%.6f\\,%.6f)" % (start, end)
            position_x = self._keyframe_expression(clip, "x", clip.x, time_var="t")
            position_y = self._keyframe_expression(clip, "y", clip.y, time_var="t")
            x_expr = "(%s)+(%s)+(%d-(%d*(%s)))/2" % (position_x, motion_x, w, w, scale_expr)
            y_expr = "(%s)+(%s)+(%d-(%d*(%s)))/2" % (position_y, motion_y, h, h, scale_expr)
            filters.append(
                "[%s][%s]overlay=x='%s':y='%s':eval=frame:enable='%s':eof_action=pass:shortest=0[%s]"
                % (current, out, x_expr, y_expr, enable, composed)
            )
            current = composed
        filters.append("[%s]format=yuv420p[vfinal]" % current)

        audio_layers = [(index, track, clip, path) for index, track, clip, path in layers
                        if track.kind in _AUDIO_KINDS or clip.metadata.get("media_type") == "audio"]
        audio_labels = []
        for audio_index, layer in enumerate(audio_layers):
            layer_id = layers.index(layer)
            track, clip = layer[1], layer[2]
            source = clip_input[layer_id]
            label = "aclip%d" % audio_index
            gain = track.gain_db + clip.gain_db
            filters.append("[%d:a:0]atrim=start=%.6f:duration=%.6f,asetpts=PTS-STARTPTS,"
                           "volume=%.6fdB,adelay=%d:all=1,apad,atrim=duration=%.6f[%s]" %
                           (source, clip.source_in, clip.duration, gain, int(round(clip.start * 1000)), duration, label))
            audio_labels.append("[%s]" % label)
        if audio_labels:
            filters.append("%samix=inputs=%d:duration=longest:dropout_transition=0,alimiter=limit=0.95[afinal]" %
                           ("".join(audio_labels), len(audio_labels)))

        destination = os.path.abspath(destination)
        os.makedirs(os.path.dirname(destination), exist_ok=True)
        command = [self.executable, "-hide_banner", "-loglevel", "error", "-y", *inputs,
                   "-filter_complex", ";".join(filters), "-map", "[vfinal]"]
        if audio_labels:
            command.extend(["-map", "[afinal]", "-c:a", audio_codec, "-b:a", "192k"])
        command.extend(["-c:v", video_codec, "-pix_fmt", "yuv420p", "-r", str(project.fps),
                        "-t", "%.6f" % duration, "-movflags", "+faststart", destination])
        result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, timeout=timeout_seconds)
        if result.returncode:
            raise RuntimeError("FFmpeg timeline render failed: %s" % (result.stderr[-4000:] or result.stdout[-4000:]))
        report = inspect_video(destination, executable=self.executable)
        return RenderResult(destination, report, command)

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
                            width: int, height: int) -> tuple[str, str, str]:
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
        raise ValidationError("Timeline renderer does not implement camera move: %s" % move)

    @staticmethod
    def _fade_filters(clip, start: float, end: float) -> str:
        pieces = []
        fade_duration = min(0.5, clip.duration / 2.0)
        if clip.transition_in in (TransitionKind.FADE, TransitionKind.CROSS_DISSOLVE):
            pieces.append("fade=t=in:st=%.6f:d=%.6f:alpha=1" % (start, fade_duration))
        if clip.transition_out in (TransitionKind.FADE, TransitionKind.CROSS_DISSOLVE):
            pieces.append("fade=t=out:st=%.6f:d=%.6f:alpha=1" % (end - fade_duration, fade_duration))
        return ",".join(pieces) if pieces else "null"
