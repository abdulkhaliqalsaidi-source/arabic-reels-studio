"""Kling AI Open Platform REST adapter (documented async text2video/image2video API).

Requires KLING_API_KEY and explicit opt-in before live calls. Constructing this class
does not authenticate or issue any network requests.

Reference endpoints verified against Kling AI Open Platform documentation:
  - Base URL: https://api-singapore.klingai.com (or configured regional base URL)
  - Auth: Authorization: Bearer <KLING_API_KEY>
  - Text-to-Video: POST /v1/videos/text2video, GET /v1/videos/text2video/{task_id}
  - Image-to-Video: POST /v1/videos/image2video, GET /v1/videos/image2video/{task_id}
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Optional
from urllib.parse import quote, urlparse

from ..errors import ProviderConfigurationError, ProviderError, ProviderNotSupportedError, ValidationError
from ..types import ProviderTask, TaskStatus, VideoRequest, utc_now
from .base import VideoProvider
from .http import UrlLibTransport

_STATUS_MAP = {
    "submitted": TaskStatus.SUBMITTED,
    "pending": TaskStatus.PENDING,
    "queued": TaskStatus.PENDING,
    "processing": TaskStatus.PROCESSING,
    "running": TaskStatus.PROCESSING,
    "succeed": TaskStatus.COMPLETED,
    "succeeded": TaskStatus.COMPLETED,
    "completed": TaskStatus.COMPLETED,
    "failed": TaskStatus.FAILED,
    "canceled": TaskStatus.CANCELLED,
    "cancelled": TaskStatus.CANCELLED,
}


class KlingProvider(VideoProvider):
    """Kling AI asynchronous REST video provider.

    Encodes the task kind in the task_id prefix (``text2video:<id>`` or ``image2video:<id>``)
    so ``get_status`` polls the matching Kling feature endpoint reliably.
    """

    name = "kling"

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: str = "https://api-singapore.klingai.com",
        default_model: Optional[str] = None,
        transport=None,
        timeout: int = 60,
    ):
        self.api_key = api_key or os.environ.get("KLING_API_KEY")
        self.base_url = (base_url or os.environ.get("KLING_API_BASE_URL") or "https://api-singapore.klingai.com").rstrip("/")
        self.default_model = default_model or os.environ.get("KLING_VIDEO_MODEL") or "kling-v2-6"
        self.transport = transport or UrlLibTransport()
        self.timeout = timeout

    def _request(self, method: str, path: str, payload=None):
        if not self.api_key:
            raise ProviderConfigurationError("Set KLING_API_KEY before using Kling")
        headers = {
            "Accept": "application/json",
            "Authorization": "Bearer " + self.api_key,
            "User-Agent": "allSkillCore/0.2",
        }
        if payload is not None:
            headers["Content-Type"] = "application/json"
        raw = self.transport.request(method, self.base_url + path, headers=headers, body=payload, timeout=self.timeout)
        if not raw:
            return {}
        try:
            data = json.loads(raw.decode("utf-8"))
        except (AttributeError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ProviderError("Kling returned invalid JSON") from exc
        if isinstance(data, dict) and data.get("code") not in (None, 0):
            raise ProviderError("Kling API error %s: %s" % (data.get("code"), data.get("message", "unknown error")))
        return data

    @staticmethod
    def _split_task_id(task_id: str):
        if ":" in task_id:
            kind, raw_id = task_id.split(":", 1)
            if kind in ("text2video", "image2video") and raw_id:
                return kind, raw_id
        return "text2video", task_id

    def _parse_task(self, response: dict, kind: str, request: Optional[VideoRequest] = None) -> ProviderTask:
        data = response.get("data") if isinstance(response.get("data"), dict) else response
        raw_id = str(data.get("task_id") or data.get("id") or "")
        if not raw_id:
            raise ProviderError("Kling response contained no task id")
        raw_status = str(data.get("task_status") or data.get("status") or "submitted").lower()
        status = _STATUS_MAP.get(raw_status)
        if status is None:
            raise ProviderError("Unknown Kling task status: %s" % raw_status)
        task_result = data.get("task_result") or {}
        videos = task_result.get("videos") or []
        uris = [str(v.get("url")) for v in videos if isinstance(v, dict) and v.get("url")]
        error = str(data.get("task_status_msg") or data.get("message") or "") or None
        return ProviderTask(
            provider=self.name,
            task_id="%s:%s" % (kind, raw_id),
            status=status,
            output_uris=uris,
            error=error if status == TaskStatus.FAILED else None,
            estimated_cost_usd=getattr(request, "estimated_cost_usd", None),
            updated_at=utc_now(),
            metadata={
                "provider_status": raw_status,
                "kling_mode": kind,
                "request_id": response.get("request_id"),
                "raw_task_id": raw_id,
            },
        )

    def generate(self, request: VideoRequest) -> ProviderTask:
        request.validate()
        model_name = request.model or self.default_model
        if request.image_uri:
            if not request.image_uri.startswith(("https://", "data:image/")):
                raise ValidationError("Kling image2video requires an HTTPS URL or image data URI")
            kind = "image2video"
            endpoint = "/v1/videos/image2video"
            payload = {
                "model_name": model_name,
                "prompt": request.prompt,
                "image": request.image_uri,
                "duration": str(request.duration_seconds),
            }
            if request.last_frame_uri:
                if not request.last_frame_uri.startswith(("https://", "data:image/")):
                    raise ValidationError("Kling image_tail requires an HTTPS URL or image data URI")
                payload["image_tail"] = request.last_frame_uri
        else:
            kind = "text2video"
            endpoint = "/v1/videos/text2video"
            payload = {
                "model_name": model_name,
                "prompt": request.prompt,
                "aspect_ratio": request.aspect_ratio,
                "duration": str(request.duration_seconds),
            }
        if request.negative_prompt:
            payload["negative_prompt"] = request.negative_prompt
        if request.metadata.get("callback_url"):
            payload["callback_url"] = str(request.metadata["callback_url"])
        if request.metadata.get("external_task_id"):
            payload["external_task_id"] = str(request.metadata["external_task_id"])
        return self._parse_task(self._request("POST", endpoint, payload), kind, request)

    def get_status(self, task_id: str) -> ProviderTask:
        if not task_id:
            raise ValidationError("task_id cannot be empty")
        kind, raw_id = self._split_task_id(task_id)
        endpoint = "/v1/videos/%s/%s" % (kind, quote(raw_id, safe=""))
        return self._parse_task(self._request("GET", endpoint), kind)

    def cancel(self, task_id: str) -> ProviderTask:
        raise ProviderNotSupportedError("Kling Open Platform REST API does not expose a generic task cancel endpoint")

    def download(self, task: ProviderTask, destination: str, output_index: int = 0) -> str:
        if task.status != TaskStatus.COMPLETED:
            raise ProviderError("Cannot download Kling output before task completion")
        if not 0 <= output_index < len(task.output_uris):
            raise ValidationError("Kling task has no output at index %d" % output_index)
        uri = task.output_uris[output_index]
        parsed = urlparse(uri)
        if parsed.scheme != "https":
            raise ValidationError("Kling output URL must use HTTPS")
        payload = self.transport.request("GET", uri, headers={"User-Agent": "allSkillCore/0.2"}, timeout=self.timeout)
        target = Path(destination)
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_path = tempfile.mkstemp(prefix=target.name + ".", suffix=".part", dir=str(target.parent))
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(payload)
            os.replace(temp_path, str(target))
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)
        task.local_path = str(target.resolve())
        return task.local_path
