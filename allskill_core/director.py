"""Typed production brief and rule-based storyboard/shot planning foundation.

This module makes no claim that local shot planning is an LLM response. A model-backed
director can provide a validated plan later; the deterministic planner is useful offline.
"""

from dataclasses import dataclass, field
from dataclasses import asdict
from typing import Dict, List, Optional
from uuid import uuid4

from .errors import ValidationError
from .timeline import CameraMove


@dataclass(frozen=True)
class ProductionBrief:
    idea: str
    skill: str
    audience: str
    goal: str
    style: str
    duration_seconds: float
    aspect_ratio: str = "9:16"
    language: str = "ar"
    constraints: List[str] = field(default_factory=list)

    def validate(self):
        missing = [key for key, value in (("idea", self.idea), ("skill", self.skill),
                   ("audience", self.audience), ("goal", self.goal), ("style", self.style)) if not value.strip()]
        if missing:
            raise ValidationError("Production brief is missing: " + ", ".join(missing))
        if self.duration_seconds <= 0:
            raise ValidationError("Production duration must be positive")


@dataclass
class ShotPlan:
    id: str
    index: int
    duration_seconds: float
    shot_type: str
    camera_move: CameraMove
    visual_action: str
    narration: str
    prompt: str
    transition_in: str = "none"
    transition_out: str = "none"
    metadata: Dict[str, str] = field(default_factory=dict)


@dataclass
class Storyboard:
    brief: ProductionBrief
    shots: List[ShotPlan]
    visual_bible: Dict[str, object] = field(default_factory=dict)

    @property
    def duration_seconds(self):
        return sum(shot.duration_seconds for shot in self.shots)

    def validate(self):
        errors = []
        if not self.shots:
            errors.append("storyboard has no shots")
        if any(shot.duration_seconds <= 0 for shot in self.shots):
            errors.append("all shots need positive durations")
        if abs(self.duration_seconds - self.brief.duration_seconds) > 0.05:
            errors.append("shot durations do not add up to the production duration")
        if any(not shot.prompt.strip() for shot in self.shots):
            errors.append("all shots need provider-ready prompts")
        return errors

    def to_dict(self):
        return {
            "brief": asdict(self.brief),
            "duration_seconds": self.duration_seconds,
            "visual_bible": self.visual_bible,
            "shots": [{
                "id": shot.id, "index": shot.index, "duration_seconds": shot.duration_seconds,
                "shot_type": shot.shot_type, "camera_move": shot.camera_move.value,
                "visual_action": shot.visual_action, "narration": shot.narration,
                "prompt": shot.prompt, "transition_in": shot.transition_in,
                "transition_out": shot.transition_out, "metadata": shot.metadata,
            } for shot in self.shots],
        }


class ShotPlanner:
    """Creates a predictable offline storyboard while preserving user-provided script lines."""

    CAMERA_SEQUENCE = (CameraMove.PUSH_IN, CameraMove.PAN_LEFT, CameraMove.TRACKING,
                       CameraMove.PULL_OUT, CameraMove.STATIC)
    SHOT_SEQUENCE = ("wide", "medium", "close_up", "tracking", "hero")

    def plan(self, brief: ProductionBrief, script: Optional[List[str]] = None,
             visual_bible: Optional[Dict[str, object]] = None) -> Storyboard:
        brief.validate()
        lines = [line.strip() for line in (script or []) if line and line.strip()]
        if not lines:
            lines = [brief.idea.strip()]
        count = max(1, min(len(lines), int(round(brief.duration_seconds / 4.0))))
        lines = lines[:count]
        base = brief.duration_seconds / count
        palette = ", ".join((visual_bible or {}).get("palette", []))
        shots = []
        for index, line in enumerate(lines):
            shot_type = self.SHOT_SEQUENCE[min(index, len(self.SHOT_SEQUENCE) - 1)]
            camera = self.CAMERA_SEQUENCE[min(index, len(self.CAMERA_SEQUENCE) - 1)]
            continuity = (" Maintain visual continuity: " + palette + ".") if palette else ""
            prompt = ("Original %s %s shot for %s. Audience: %s. Goal: %s. "
                      "Visual action: %s. Camera movement: %s. Style: %s. Aspect ratio: %s.%s "
                      "Keep all logos, exact prices, and Arabic lettering for deterministic post-compositing." %
                      (brief.language, shot_type, brief.skill, brief.audience, brief.goal, line,
                       camera.value.replace("_", " "), brief.style, brief.aspect_ratio, continuity))
            shots.append(ShotPlan(
                id=str(uuid4()), index=index, duration_seconds=base, shot_type=shot_type,
                camera_move=camera, visual_action=line, narration=line, prompt=prompt,
                transition_in="fade" if index == 0 else "cross_dissolve",
                transition_out="fade" if index == count - 1 else "none",
            ))
        storyboard = Storyboard(brief=brief, shots=shots, visual_bible=dict(visual_bible or {}))
        errors = storyboard.validate()
        if errors:
            raise ValidationError("Invalid storyboard: " + "; ".join(errors))
        return storyboard
