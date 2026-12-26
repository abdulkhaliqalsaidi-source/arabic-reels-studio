"""Adapters for bringing existing skill renders into the shared timeline."""

from __future__ import annotations

import math
import os
from typing import Any, Dict, Tuple

from .errors import ValidationError
from .rendering import RenderResult, TimelineRenderer
from .timeline import Clip, Project, Track, TrackKind


def rendered_skill_project(
    skill: str,
    name: str,
    rendered_video: str,
    duration: float,
    width: int,
    height: int,
    fps: float = 30,
) -> Tuple[Project, Dict[str, str]]:
    """Create a shared-timeline project that preserves a skill render's mixed audio.

    The local video file is referenced by both the video and sound-effects tracks:
    the video track supplies frames and the audio track carries the original mix.
    """
    if not isinstance(skill, str) or not skill.strip():
        raise ValidationError("skill name cannot be empty")
    if not isinstance(rendered_video, (str, os.PathLike)):
        raise ValidationError("rendered_video must be a local file path")
    path = os.path.abspath(os.fspath(rendered_video))
    if not os.path.isfile(path):
        raise ValidationError("Rendered skill video does not exist: %s" % path)
    if not isinstance(duration, (int, float)) or isinstance(duration, bool) or \
            not math.isfinite(duration) or duration <= 0:
        raise ValidationError("duration must be a finite number greater than zero")
    if isinstance(width, bool) or not isinstance(width, int) or width <= 0 or \
            isinstance(height, bool) or not isinstance(height, int) or height <= 0:
        raise ValidationError("width and height must be positive integers")
    if isinstance(fps, bool) or not isinstance(fps, (int, float)) or not math.isfinite(fps) or fps <= 0:
        raise ValidationError("fps must be a finite number greater than zero")

    asset_id = "%s-rendered" % skill.strip().lower().replace(" ", "-")
    project_name = name if isinstance(name, str) and name.strip() else "%s render" % skill
    project = Project(
        name=project_name,
        width=width,
        height=height,
        fps=float(fps),
        tracks=[
            Track(TrackKind.VIDEO, "%s visuals" % skill, [Clip(
                asset_id, 0, float(duration), metadata={"media_type": "video", "skill": skill},
            )], id="%s-video-track" % asset_id),
            Track(TrackKind.SOUND_EFFECTS, "%s original mix" % skill, [Clip(
                asset_id, 0, float(duration), metadata={"media_type": "audio", "skill": skill},
            )], id="%s-audio-track" % asset_id),
        ],
        metadata={"skill": skill, "adapter": "rendered-skill-video", "audio_preserved": True},
    )
    project.require_valid()
    return project, {asset_id: path}


def export_rendered_skill(
    skill: str,
    name: str,
    rendered_video: str,
    destination: str,
    duration: float,
    width: int,
    height: int,
    fps: float = 30,
) -> RenderResult:
    """Import an existing skill MP4 into allskill_core and export a shared MP4."""
    project, assets = rendered_skill_project(
        skill, name, rendered_video, duration, width, height, fps,
    )
    return TimelineRenderer().render(project, assets, destination)
