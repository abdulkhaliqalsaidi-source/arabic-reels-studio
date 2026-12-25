"""Runway Dev image/video adapter using the documented asynchronous task API."""

import base64
import json
import os
import tempfile
from pathlib import Path
from typing import Optional
from urllib.parse import quote, urlparse

from ..errors import ProviderConfigurationError, ProviderError, ProviderNotSupportedError, ValidationError
from ..types import ImageRequest, ProviderTask, TaskStatus, VideoRequest, utc_now
from .base import ImageProvider, VideoProvider
from .http import UrlLibTransport

_STATUS_MAP = {
    "PENDING": TaskStatus.PENDING,
    "THROTTLED": TaskStatus.PENDING,
    "RUNNING": TaskStatus.PROCESSING,
    "SUCCEEDED": TaskStatus.COMPLETED,
    "FAILED": TaskStatus.FAILED,
    "CANCELED": TaskStatus.CANCELLED,
    "CANCELLED": TaskStatus.CANCELLED,
}


class RunwayProvider(VideoProvider, ImageProvider):
    """Runway image and video generation; no calls are made until a method is invoked."""

    name = "runway"
    api_version = "2024-11-06"

    def __init__(self, api_key: Optional[str] = None, base_url: str = "https://api.dev.runwayml.com/v1",
                 transport=None, timeout: int = 60):
        self.api_key = api_key or os.environ.get("RUNWAYML_API_SECRET")
        self.base_url = base_url.rstrip("/")
        self.transport = transport or UrlLibTransport()
        self.timeout = timeout

    def _request(self, method, path, payload=None, authenticate=True):
        if authenticate and not self.api_key:
            raise ProviderConfigurationError("Set RUNWAYML_API_SECRET before using Runway")
        headers = {"Accept": "application/json", "User-Agent": "allSkillCore/0.1"}
        if payload is not None:
            headers["Content-Type"] = "application/json"
        if authenticate:
            headers["Authorization"] = "Bearer " + self.api_key
            headers["X-Runway-Version"] = self.api_version
        body = self.transport.request(method, self.base_url + path, headers=headers, body=payload, timeout=self.timeout)
        if not body:
            return {}
        try:
            return json.loads(body.decode("utf-8"))
        except (AttributeError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ProviderError("Runway returned invalid JSON") from exc

    def _task(self, data, request=None):
        status_name = str(data.get("status", "PENDING")).upper()
        status = _STATUS_MAP.get(status_name)
        if status is None:
            raise ProviderError("Unknown Runway task status: %s" % status_name)
        output = data.get("output") or []
        if isinstance(output, str):
            output = [output]
        failure = data.get("failure") or data.get("error")
        return ProviderTask(
            provider=self.name, task_id=str(data.get("id", "")), status=status,
            output_uris=[str(uri) for uri in output if uri],
            error=str(failure) if failure and status == TaskStatus.FAILED else None,
            estimated_cost_usd=getattr(request, "estimated_cost_usd", None),
            actual_cost_usd=data.get("costUsd"), updated_at=utc_now(),
            metadata={"provider_status": status_name},
        )

    def generate(self, request: VideoRequest) -> ProviderTask:
        request.validate()
        if request.last_frame_uri:
            raise ProviderNotSupportedError("Runway adapter does not map last_frame_uri on this endpoint")
        endpoint = "/image_to_video" if request.image_uri else "/text_to_video"
        if request.image_uri:
            if not request.image_uri.startswith(("https://", "data:image/")):
                raise ValidationError("Runway image-to-video requires an HTTPS or image data URI")
            payload = {"model": request.model, "promptImage": request.image_uri,
                       "promptText": request.prompt, "duration": request.duration_seconds}
        else:
            payload = {"model": request.model, "promptText": request.prompt,
                       "duration": request.duration_seconds, "ratio": request.aspect_ratio}
        if request.reference_images:
            payload["referenceImages"] = [
                {"uri": item["uri"], **({"tag": item["tag"]} if item.get("tag") else {})}
                for item in request.reference_images
            ]
        if request.negative_prompt:
            payload["negativePrompt"] = request.negative_prompt
        if request.seed is not None:
            payload["seed"] = request.seed
        task = self._task(self._request("POST", endpoint, payload), request)
        if not task.task_id:
            raise ProviderError("Runway accepted no task id")
        task.status = TaskStatus.SUBMITTED if task.status == TaskStatus.PENDING else task.status
        return task

    def generate_image(self, request: ImageRequest) -> ProviderTask:
        request.validate()
        payload = {"model": request.model, "promptText": request.prompt, "ratio": request.aspect_ratio}
        if request.reference_images:
            payload["referenceImages"] = [
                {"uri": item["uri"], **({"tag": item["tag"]} if item.get("tag") else {})}
                for item in request.reference_images
            ]
        if request.seed is not None:
            payload["seed"] = request.seed
        task = self._task(self._request("POST", "/text_to_image", payload), request)
        if not task.task_id:
            raise ProviderError("Runway accepted no task id")
        task.status = TaskStatus.SUBMITTED if task.status == TaskStatus.PENDING else task.status
        return task

    def get_status(self, task_id: str) -> ProviderTask:
        if not task_id:
            raise ValidationError("task_id cannot be empty")
        data = self._request("GET", "/tasks/" + quote(task_id, safe=""))
        if not data.get("id"):
            data["id"] = task_id
        return self._task(data)

    def cancel(self, task_id: str) -> ProviderTask:
        current = self.get_status(task_id)
        if current.status in (TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED):
            raise ProviderNotSupportedError("Runway DELETE removes terminal task records; completed tasks are not cancelled")
        data = self._request("DELETE", "/tasks/" + quote(task_id, safe=""))
        if not data:
            data = {"id": task_id, "status": "CANCELED"}
        return self._task(data)

    def download(self, task: ProviderTask, destination: str, output_index: int = 0) -> str:
        if task.status != TaskStatus.COMPLETED:
            raise ProviderError("Cannot download Runway output before task completion")
        if not 0 <= output_index < len(task.output_uris):
            raise ValidationError("Runway task has no output at index %d" % output_index)
        uri = task.output_uris[output_index]
        parsed = urlparse(uri)
        if parsed.scheme != "https":
            raise ValidationError("Runway output URL must use HTTPS")
        payload = self.transport.request("GET", uri, headers={"User-Agent": "allSkillCore/0.1"}, timeout=self.timeout)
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
