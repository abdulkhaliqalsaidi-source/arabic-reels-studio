"""Provider-neutral generation request and task records."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
import math
from typing import Any, Dict, List, Optional

from .errors import ValidationError


class TaskStatus(str, Enum):
    PENDING = "pending"
    SUBMITTED = "submitted"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


TERMINAL_STATUSES = {TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class VideoRequest:
    prompt: str
    model: str
    duration_seconds: int = 5
    aspect_ratio: str = "9:16"
    image_uri: Optional[str] = None
    negative_prompt: Optional[str] = None
    seed: Optional[int] = None
    estimated_cost_usd: Optional[float] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def validate(self) -> None:
        if not self.prompt.strip():
            raise ValidationError("Video prompt cannot be empty")
        if not self.model.strip():
            raise ValidationError("A provider model must be selected explicitly")
        if self.duration_seconds <= 0:
            raise ValidationError("duration_seconds must be greater than zero")
        _validate_ratio(self.aspect_ratio)
        if self.seed is not None and not 0 <= self.seed <= 4294967295:
            raise ValidationError("seed must be an unsigned 32-bit integer")
        if self.estimated_cost_usd is not None and (
                not math.isfinite(self.estimated_cost_usd) or self.estimated_cost_usd < 0):
            raise ValidationError("estimated_cost_usd cannot be negative")


@dataclass(frozen=True)
class ImageRequest:
    prompt: str
    model: str
    aspect_ratio: str = "1:1"
    seed: Optional[int] = None
    estimated_cost_usd: Optional[float] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def validate(self) -> None:
        if not self.prompt.strip():
            raise ValidationError("Image prompt cannot be empty")
        if not self.model.strip():
            raise ValidationError("A provider model must be selected explicitly")
        _validate_ratio(self.aspect_ratio)
        if self.seed is not None and not 0 <= self.seed <= 4294967295:
            raise ValidationError("seed must be an unsigned 32-bit integer")
        if self.estimated_cost_usd is not None and (
                not math.isfinite(self.estimated_cost_usd) or self.estimated_cost_usd < 0):
            raise ValidationError("estimated_cost_usd cannot be negative")


def _validate_ratio(value: str) -> None:
    if value == "auto":
        return
    try:
        width, height = (int(part) for part in value.split(":", 1))
    except (ValueError, AttributeError) as exc:
        raise ValidationError("aspect_ratio must use width:height or auto") from exc
    if width <= 0 or height <= 0:
        raise ValidationError("aspect_ratio width and height must be positive")


@dataclass
class ProviderTask:
    provider: str
    task_id: str
    status: TaskStatus
    output_uris: List[str] = field(default_factory=list)
    local_path: Optional[str] = None
    error: Optional[str] = None
    estimated_cost_usd: Optional[float] = None
    actual_cost_usd: Optional[float] = None
    created_at: str = field(default_factory=utc_now)
    updated_at: str = field(default_factory=utc_now)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        result = asdict(self)
        result["status"] = self.status.value
        return result

    @classmethod
    def from_dict(cls, value: Dict[str, Any]) -> "ProviderTask":
        data = dict(value)
        data["status"] = TaskStatus(data["status"])
        return cls(**data)
