"""Environment-backed configuration with no implicit network operations."""

import os
import math
from dataclasses import dataclass
from typing import Optional


def _positive_float(raw: Optional[str]) -> Optional[float]:
    if raw is None or not raw.strip():
        return None
    value = float(raw)
    if not math.isfinite(value) or value < 0:
        raise ValueError("ALLSKILL_PROJECT_BUDGET_USD cannot be negative")
    return value


@dataclass(frozen=True)
class CoreConfig:
    data_dir: str = ".allskill"
    database_path: str = ".allskill/tasks.sqlite3"
    project_budget_usd: Optional[float] = None
    runway_api_key: Optional[str] = None
    runway_video_model: Optional[str] = None
    runway_image_model: Optional[str] = None
    google_cloud_project: Optional[str] = None
    google_cloud_location: str = "us-central1"
    google_gemini_model: Optional[str] = None
    google_veo_model: str = "veo-3.1-fast-generate-001"
    kling_api_key: Optional[str] = None
    kling_video_model: str = "kling-v2-6"
    kling_base_url: str = "https://api-singapore.klingai.com"

    @classmethod
    def from_env(cls) -> "CoreConfig":
        data_dir = os.environ.get("ALLSKILL_DATA_DIR", ".allskill")
        return cls(
            data_dir=data_dir,
            database_path=os.environ.get("ALLSKILL_TASK_DB", os.path.join(data_dir, "tasks.sqlite3")),
            project_budget_usd=_positive_float(os.environ.get("ALLSKILL_PROJECT_BUDGET_USD")),
            runway_api_key=os.environ.get("RUNWAYML_API_SECRET"),
            runway_video_model=os.environ.get("RUNWAY_VIDEO_MODEL"),
            runway_image_model=os.environ.get("RUNWAY_IMAGE_MODEL"),
            google_cloud_project=os.environ.get("GOOGLE_CLOUD_PROJECT"),
            google_cloud_location=os.environ.get("GOOGLE_CLOUD_LOCATION", "us-central1"),
            google_gemini_model=os.environ.get("GOOGLE_GEMINI_MODEL"),
            google_veo_model=os.environ.get("GOOGLE_VEO_MODEL", "veo-3.1-fast-generate-001"),
            kling_api_key=os.environ.get("KLING_API_KEY"),
            kling_video_model=os.environ.get("KLING_VIDEO_MODEL", "kling-v2-6"),
            kling_base_url=os.environ.get("KLING_API_BASE_URL", "https://api-singapore.klingai.com"),
        )
