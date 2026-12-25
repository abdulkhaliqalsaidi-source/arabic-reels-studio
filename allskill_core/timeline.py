"""Versioned multi-track timeline data model and keyframe evaluator."""

from dataclasses import dataclass, field
from enum import Enum
import math
from typing import Any, Dict, List, Optional, Tuple
from uuid import uuid4

from .errors import ValidationError

SCHEMA_VERSION = "1.0"


class TrackKind(str, Enum):
    VIDEO = "video"
    BACKGROUND = "background"
    CHARACTER = "character"
    IMAGE = "image"
    TEXT = "text"
    LOGO = "logo"
    MOTION_GRAPHICS = "motion_graphics"
    EFFECTS = "effects"
    VOICE = "voice"
    MUSIC = "music"
    SOUND_EFFECTS = "sound_effects"


class CameraMove(str, Enum):
    STATIC = "static"
    PUSH_IN = "slow_push_in"
    PULL_OUT = "pull_out"
    PAN_LEFT = "pan_left"
    PAN_RIGHT = "pan_right"
    TILT_UP = "tilt_up"
    TILT_DOWN = "tilt_down"
    ORBIT = "orbit"
    PARALLAX = "parallax"
    WHIP_PAN = "whip_pan"
    RACK_FOCUS = "rack_focus"
    TRACKING = "tracking_shot"
    DOLLY_ZOOM = "dolly_zoom"


class TransitionKind(str, Enum):
    NONE = "none"
    FADE = "fade"
    CROSS_DISSOLVE = "cross_dissolve"
    MATCH_CUT = "match_cut"
    WHIP = "whip_transition"
    LIGHT_SWEEP = "light_sweep"
    MASK_REVEAL = "mask_reveal"
    PARALLAX = "parallax_transition"
    MOTION_BLUR = "motion_blur"
    FOCUS = "focus_transition"
    SEAMLESS_ZOOM = "seamless_zoom"


@dataclass
class Keyframe:
    at: float
    value: Any
    interpolation: str = "linear"


@dataclass
class Clip:
    asset_id: str
    start: float
    duration: float
    id: str = field(default_factory=lambda: str(uuid4()))
    source_in: float = 0.0
    x: float = 0.0
    y: float = 0.0
    width: Optional[float] = None
    height: Optional[float] = None
    opacity: float = 1.0
    z_index: int = 0
    transition_in: TransitionKind = TransitionKind.NONE
    transition_out: TransitionKind = TransitionKind.NONE
    camera_move: CameraMove = CameraMove.STATIC
    gain_db: float = 0.0
    keyframes: Dict[str, List[Keyframe]] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def end(self) -> float:
        return self.start + self.duration

    def validate(self) -> List[str]:
        errors = []
        text = self.metadata.get("text") if isinstance(self.metadata, dict) else None
        native_text = isinstance(text, str) and bool(text.strip())
        if not isinstance(self.asset_id, str) or (not self.asset_id.strip() and not native_text):
            errors.append("clip asset_id cannot be empty")
        numeric_values = {"start": self.start, "duration": self.duration, "source_in": self.source_in,
                          "x": self.x, "y": self.y, "opacity": self.opacity, "gain_db": self.gain_db}
        numeric_values.update({key: value for key, value in (("width", self.width), ("height", self.height))
                               if value is not None})
        for key, value in numeric_values.items():
            if not isinstance(value, (int, float)) or not math.isfinite(value):
                errors.append("clip %s must be a finite number" % key)
        if isinstance(self.start, (int, float)) and self.start < 0:
            errors.append("clip start cannot be negative")
        if isinstance(self.source_in, (int, float)) and self.source_in < 0:
            errors.append("clip source_in cannot be negative")
        if isinstance(self.duration, (int, float)) and self.duration <= 0:
            errors.append("clip duration must be greater than zero")
        for key, value in (("width", self.width), ("height", self.height)):
            if value is not None and isinstance(value, (int, float)) and value <= 0:
                errors.append("clip %s must be greater than zero" % key)
        if isinstance(self.opacity, (int, float)) and not 0 <= self.opacity <= 1:
            errors.append("clip opacity must be between 0 and 1")
        for prop, frames in self.keyframes.items():
            previous = -1.0
            for frame in frames:
                if not isinstance(frame.at, (int, float)) or not math.isfinite(frame.at):
                    errors.append("keyframe %s time must be a finite number" % prop)
                else:
                    if frame.at < 0 or frame.at > self.duration:
                        errors.append("keyframe %s time must be within the clip" % prop)
                    if frame.at <= previous:
                        errors.append("keyframes for %s must be strictly ordered" % prop)
                    previous = frame.at
                if isinstance(frame.value, (int, float)) and not math.isfinite(frame.value):
                    errors.append("keyframe %s value must be finite" % prop)
                if frame.interpolation not in (
                    "linear", "hold", "ease_in_out",
                    "ease_in_cubic", "ease_out_cubic", "ease_out_expo",
                    "ease_out_back", "spring",
                ):
                    errors.append("unsupported keyframe interpolation: %s" % frame.interpolation)
        return errors


@dataclass
class Track:
    kind: TrackKind
    name: str
    clips: List[Clip] = field(default_factory=list)
    id: str = field(default_factory=lambda: str(uuid4()))
    enabled: bool = True
    gain_db: float = 0.0
    metadata: Dict[str, Any] = field(default_factory=dict)

    def validate(self) -> List[str]:
        errors = []
        if not self.name.strip():
            errors.append("track name cannot be empty")
        if not isinstance(self.gain_db, (int, float)) or not math.isfinite(self.gain_db):
            errors.append("track gain_db must be a finite number")
        seen = set()
        for clip in self.clips:
            if clip.id in seen:
                errors.append("duplicate clip id in track %s: %s" % (self.name, clip.id))
            seen.add(clip.id)
            errors.extend("%s: %s" % (clip.id, item) for item in clip.validate())
        return errors


@dataclass
class Project:
    name: str
    width: int
    height: int
    fps: float
    tracks: List[Track] = field(default_factory=list)
    id: str = field(default_factory=lambda: str(uuid4()))
    schema_version: str = SCHEMA_VERSION
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def duration(self) -> float:
        return max((clip.end for track in self.tracks for clip in track.clips), default=0.0)

    def validate(self) -> List[str]:
        errors = []
        if not self.name.strip():
            errors.append("project name cannot be empty")
        if self.width <= 0 or self.height <= 0:
            errors.append("project dimensions must be positive")
        if not isinstance(self.fps, (int, float)) or not math.isfinite(self.fps) or self.fps <= 0:
            errors.append("project fps must be positive")
        if self.schema_version != SCHEMA_VERSION:
            errors.append("unsupported project schema version: %s" % self.schema_version)
        track_ids = [track.id for track in self.tracks]
        if len(track_ids) != len(set(track_ids)):
            errors.append("track ids must be unique")
        for track in self.tracks:
            errors.extend("%s: %s" % (track.name, item) for item in track.validate())
        return errors

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "id": self.id,
            "name": self.name,
            "width": self.width,
            "height": self.height,
            "fps": self.fps,
            "metadata": self.metadata,
            "tracks": [track_to_dict(track) for track in self.tracks],
        }

    def require_valid(self) -> "Project":
        errors = self.validate()
        if errors:
            raise ValidationError("Invalid project: " + "; ".join(errors))
        return self


def track_to_dict(track: Track) -> Dict[str, Any]:
    return {
        "id": track.id, "kind": track.kind.value, "name": track.name,
        "enabled": track.enabled, "gain_db": track.gain_db, "metadata": track.metadata,
        "clips": [{
            "id": clip.id, "asset_id": clip.asset_id, "start": clip.start,
            "duration": clip.duration, "source_in": clip.source_in,
            "x": clip.x, "y": clip.y, "width": clip.width, "height": clip.height,
            "opacity": clip.opacity, "z_index": clip.z_index,
            "transition_in": clip.transition_in.value, "transition_out": clip.transition_out.value,
            "camera_move": clip.camera_move.value, "gain_db": clip.gain_db,
            "keyframes": {key: [{"at": frame.at, "value": frame.value, "interpolation": frame.interpolation}
                                for frame in frames] for key, frames in clip.keyframes.items()},
            "metadata": clip.metadata,
        } for clip in track.clips],
    }


def project_from_dict(data: Dict[str, Any]) -> Project:
    """Load schema v1 and migrate the early `scenes` draft shape to v1 tracks."""
    version = str(data.get("schema_version", "0"))
    if version not in ("0", SCHEMA_VERSION):
        raise ValidationError("Unsupported project schema version: %s" % version)
    tracks = []
    raw_tracks = data.get("tracks")
    if raw_tracks is None and version == "0":
        # Early drafts stored one visual asset per scene; convert without altering source JSON.
        raw_tracks = [{"kind": "video", "name": "Video", "clips": [
            {"id": scene.get("id", str(i)), "asset_id": scene.get("asset_id", scene.get("source", "")),
             "start": scene.get("start", 0.0), "duration": scene.get("duration", 0.0),
             "metadata": {k: v for k, v in scene.items() if k not in {"id", "asset_id", "source", "start", "duration"}}}
            for i, scene in enumerate(data.get("scenes", []))
        ]}]
    for raw_track in raw_tracks or []:
        clips = []
        for raw_clip in raw_track.get("clips", []):
            keyframes = {key: [Keyframe(**frame) for frame in values]
                         for key, values in raw_clip.get("keyframes", {}).items()}
            clips.append(Clip(
                id=raw_clip.get("id", str(uuid4())), asset_id=raw_clip.get("asset_id", ""),
                start=float(raw_clip.get("start", 0)), duration=float(raw_clip.get("duration", 0)),
                source_in=float(raw_clip.get("source_in", 0)), x=float(raw_clip.get("x", 0)),
                y=float(raw_clip.get("y", 0)), width=raw_clip.get("width"), height=raw_clip.get("height"),
                opacity=float(raw_clip.get("opacity", 1)), z_index=int(raw_clip.get("z_index", 0)),
                transition_in=TransitionKind(raw_clip.get("transition_in", "none")),
                transition_out=TransitionKind(raw_clip.get("transition_out", "none")),
                camera_move=CameraMove(raw_clip.get("camera_move", "static")),
                gain_db=float(raw_clip.get("gain_db", 0)), keyframes=keyframes,
                metadata=dict(raw_clip.get("metadata", {})),
            ))
        tracks.append(Track(
            kind=TrackKind(raw_track.get("kind", "video")), name=raw_track.get("name", "Track"),
            id=raw_track.get("id", str(uuid4())), enabled=bool(raw_track.get("enabled", True)),
            gain_db=float(raw_track.get("gain_db", 0)), clips=clips,
            metadata=dict(raw_track.get("metadata", {})),
        ))
    project = Project(
        id=data.get("id", str(uuid4())), name=str(data.get("name", "Untitled project")),
        width=int(data.get("width", 1080)), height=int(data.get("height", 1920)),
        fps=float(data.get("fps", 30)), tracks=tracks,
        schema_version=SCHEMA_VERSION, metadata=dict(data.get("metadata", {})),
    )
    return project.require_valid()


def evaluate_keyframes(frames: List[Keyframe], at: float, default: Any) -> Any:
    """Evaluate a numeric keyframe property; nonnumeric properties use hold behavior."""
    if not frames:
        return default
    if at <= frames[0].at:
        return frames[0].value
    if at >= frames[-1].at:
        return frames[-1].value
    for left, right in zip(frames, frames[1:]):
        if left.at <= at <= right.at:
            if left.interpolation == "hold" or not all(isinstance(v, (int, float)) for v in (left.value, right.value)):
                return left.value
            progress = (at - left.at) / (right.at - left.at)
            if left.interpolation == "ease_in_out":
                progress = progress * progress * (3 - 2 * progress)
            return left.value + (right.value - left.value) * progress
    return default
