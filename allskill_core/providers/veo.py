"""Google Cloud Vertex AI Veo adapter using the documented long-running REST API."""

import base64
import json
import os
import tempfile
from pathlib import Path
from typing import Optional
from urllib.parse import quote

from ..errors import ProviderConfigurationError, ProviderError, ProviderNotSupportedError, ValidationError
from ..types import ProviderTask, TaskStatus, VideoRequest, utc_now
from .base import VideoProvider
from .http import UrlLibTransport


class GoogleVeoProvider(VideoProvider):
    """Vertex AI Veo. Uses Application Default Credentials and never auto-submits."""

    name = "google-veo"
    scope = "https://www.googleapis.com/auth/cloud-platform"

    def __init__(self, project: Optional[str] = None, location: Optional[str] = None,
                 model: Optional[str] = None, credentials=None, transport=None, token_provider=None):
        self.project = project or os.environ.get("GOOGLE_CLOUD_PROJECT")
        self.location = location or os.environ.get("GOOGLE_CLOUD_LOCATION", "us-central1")
        self.model = model or os.environ.get("GOOGLE_VEO_MODEL", "veo-3.1-fast-generate-001")
        self.credentials = credentials
        self.transport = transport or UrlLibTransport()
        self.token_provider = token_provider

    def _token(self):
        if self.token_provider:
            token = self.token_provider()
        else:
            if not self.project:
                raise ProviderConfigurationError("Set GOOGLE_CLOUD_PROJECT before using Veo")
            try:
                import google.auth
                from google.auth.transport.requests import Request
            except ImportError as exc:
                raise ProviderConfigurationError("Install google-auth and configure Application Default Credentials") from exc
            if self.credentials is None:
                self.credentials, _ = google.auth.default(scopes=[self.scope])
            if not self.credentials.valid:
                self.credentials.refresh(Request())
            token = self.credentials.token
        if not token:
            raise ProviderConfigurationError("Google Cloud credentials did not provide an access token")
        return token

    def _endpoint(self, action):
        if not self.project:
            raise ProviderConfigurationError("Set GOOGLE_CLOUD_PROJECT before using Veo")
        host = "aiplatform.googleapis.com" if self.location == "global" else self.location + "-aiplatform.googleapis.com"
        return ("https://%s/v1/projects/%s/locations/%s/publishers/google/models/%s:%s" %
                (host, quote(self.project, safe=""), quote(self.location, safe=""), quote(self.model, safe=""), action))

    def _request(self, url, payload):
        body = self.transport.request("POST", url, headers={
            "Authorization": "Bearer " + self._token(),
            "Content-Type": "application/json; charset=utf-8",
        }, body=payload, timeout=60)
        try:
            return json.loads(body.decode("utf-8"))
        except (AttributeError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ProviderError("Google Veo returned invalid JSON") from exc

    @staticmethod
    def _image_object(uri: str) -> dict:
        if uri.startswith("data:image/"):
            header, _, encoded = uri.partition(",")
            mime_type = header.split(";", 1)[0].split(":", 1)[1] or "image/png"
            return {"bytesBase64Encoded": encoded, "mimeType": mime_type}
        if uri.startswith("gs://"):
            lower = uri.lower()
            mime_type = "image/jpeg" if lower.endswith((".jpg", ".jpeg")) else "image/png"
            return {"gcsUri": uri, "mimeType": mime_type}
        raise ValidationError("Veo image conditioning requires a data:image/* or gs:// URI")

    def generate(self, request: VideoRequest) -> ProviderTask:
        request.validate()
        if request.model != self.model:
            raise ValidationError("Request model must match the configured Veo model %r" % self.model)
        if request.reference_images and request.last_frame_uri:
            raise ValidationError("Veo 3.1 does not combine referenceImages with lastFrame in one request")
        if len(request.reference_images) > 3:
            raise ValidationError("Veo 3.1 supports at most 3 referenceImages per request")
        if request.reference_images and request.duration_seconds != 8:
            raise ValidationError("Veo 3.1 reference-to-video requires duration_seconds=8")
        if request.duration_seconds not in (4, 6, 8):
            raise ValidationError("Veo 3.1 accepts 4, 6, or 8 second clips")
        if request.aspect_ratio not in ("16:9", "9:16"):
            raise ValidationError("Veo 3.1 supports 16:9 and 9:16 output")
        instance = {"prompt": request.prompt}
        if request.image_uri:
            instance["image"] = self._image_object(request.image_uri)
        if request.last_frame_uri:
            instance["lastFrame"] = self._image_object(request.last_frame_uri)
        if request.reference_images:
            instance["referenceImages"] = [
                {
                    "image": self._image_object(item["uri"]),
                    "referenceType": item.get("reference_type", "asset"),
                }
                for item in request.reference_images
            ]
        parameters = {
            "durationSeconds": request.duration_seconds,
            "aspectRatio": request.aspect_ratio,
            "sampleCount": 1,
        }
        if request.negative_prompt:
            parameters["negativePrompt"] = request.negative_prompt
        if request.seed is not None:
            parameters["seed"] = request.seed
        response = self._request(self._endpoint("predictLongRunning"), {
            "instances": [instance],
            "parameters": parameters,
        })
        operation_name = response.get("name")
        if not operation_name:
            raise ProviderError("Google Veo returned no operation name")
        return ProviderTask(
            provider=self.name, task_id=operation_name, status=TaskStatus.SUBMITTED,
            estimated_cost_usd=request.estimated_cost_usd, updated_at=utc_now(),
            metadata={"model": request.model, "location": self.location},
        )

    def get_status(self, task_id: str) -> ProviderTask:
        if not task_id:
            raise ValidationError("task_id cannot be empty")
        response = self._request(self._endpoint("fetchPredictOperation"), {"operationName": task_id})
        if not response.get("done", False):
            return ProviderTask(self.name, task_id, TaskStatus.PROCESSING, updated_at=utc_now(),
                                metadata={"operation_name": task_id})
        if response.get("error"):
            error = response["error"]
            return ProviderTask(self.name, task_id, TaskStatus.FAILED, error=str(error), updated_at=utc_now(),
                                metadata={"operation_name": task_id})
        outputs = []
        for video in (response.get("response", {}).get("videos") or
                      response.get("response", {}).get("generatedVideos") or []):
            uri = video.get("gcsUri") or video.get("uri")
            encoded = video.get("bytesBase64Encoded") or video.get("videoBytes")
            if uri:
                outputs.append(uri)
            elif encoded:
                if isinstance(encoded, dict):
                    encoded = encoded.get("data")
                outputs.append("data:video/mp4;base64," + str(encoded))
        if not outputs:
            return ProviderTask(self.name, task_id, TaskStatus.FAILED,
                                error="Veo operation completed without a video output", updated_at=utc_now())
        return ProviderTask(self.name, task_id, TaskStatus.COMPLETED, output_uris=outputs, updated_at=utc_now(),
                            metadata={"operation_name": task_id})

    def cancel(self, task_id: str) -> ProviderTask:
        raise ProviderNotSupportedError("The Vertex AI Veo predictLongRunning endpoint does not expose task cancellation")

    def download(self, task: ProviderTask, destination: str, output_index: int = 0) -> str:
        if task.status != TaskStatus.COMPLETED:
            raise ProviderError("Cannot download Veo output before task completion")
        if not 0 <= output_index < len(task.output_uris):
            raise ValidationError("Veo task has no output at index %d" % output_index)
        uri = task.output_uris[output_index]
        if uri.startswith("data:video/mp4;base64,"):
            payload = base64.b64decode(uri.split(",", 1)[1], validate=True)
        elif uri.startswith("gs://"):
            bucket_and_key = uri[5:].split("/", 1)
            if len(bucket_and_key) != 2 or not all(bucket_and_key):
                raise ValidationError("Invalid Google Cloud Storage URI")
            bucket, key = bucket_and_key
            url = "https://storage.googleapis.com/storage/v1/b/%s/o/%s?alt=media" % (quote(bucket, safe=""), quote(key, safe=""))
            payload = self.transport.request("GET", url,
                headers={"Authorization": "Bearer " + self._token()}, timeout=120)
        elif uri.startswith("https://"):
            payload = self.transport.request("GET", uri, headers={}, timeout=120)
        else:
            raise ValidationError("Veo output must be a GCS URI, HTTPS URI, or inline MP4")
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
