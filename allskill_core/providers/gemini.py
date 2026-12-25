"""Optional Vertex AI Gemini director using structured JSON output."""

import json
import math
import os
from typing import Optional
from urllib.parse import quote
from uuid import uuid4

from ..director import ProductionBrief, ShotPlan, Storyboard
from ..errors import ProviderConfigurationError, ProviderError, ValidationError
from ..timeline import CameraMove, TransitionKind
from .http import UrlLibTransport


_RESPONSE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "shots": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "duration_seconds": {"type": "NUMBER"},
                    "shot_type": {"type": "STRING"},
                    "camera_move": {"type": "STRING"},
                    "visual_action": {"type": "STRING"},
                    "narration": {"type": "STRING"},
                    "prompt": {"type": "STRING"},
                    "transition_in": {"type": "STRING"},
                    "transition_out": {"type": "STRING"},
                },
                "required": ["duration_seconds", "shot_type", "camera_move", "visual_action",
                             "narration", "prompt", "transition_in", "transition_out"],
            },
        },
    },
    "required": ["shots"],
}


class GoogleGeminiDirector:
    """Generate a constrained storyboard through Vertex AI Gemini.

    Constructing this class does not authenticate or send a request. Calling
    ``create_storyboard`` is a network action and may incur model charges.
    """

    scope = "https://www.googleapis.com/auth/cloud-platform"

    def __init__(self, project: Optional[str] = None, location: Optional[str] = None,
                 model: Optional[str] = None, credentials=None, transport=None, token_provider=None,
                 timeout: int = 90):
        self.project = project or os.environ.get("GOOGLE_CLOUD_PROJECT")
        self.location = location or os.environ.get("GOOGLE_CLOUD_LOCATION", "us-central1")
        self.model = model or os.environ.get("GOOGLE_GEMINI_MODEL")
        self.credentials = credentials
        self.transport = transport or UrlLibTransport()
        self.token_provider = token_provider
        self.timeout = timeout
        self.last_usage: dict = {}

    def _token(self):
        if self.token_provider:
            token = self.token_provider()
        else:
            if not self.project:
                raise ProviderConfigurationError("Set GOOGLE_CLOUD_PROJECT before using the Gemini director")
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

    def _endpoint(self):
        if not self.project:
            raise ProviderConfigurationError("Set GOOGLE_CLOUD_PROJECT before using the Gemini director")
        if not self.model:
            raise ProviderConfigurationError("Set GOOGLE_GEMINI_MODEL or pass a model explicitly")
        host = "aiplatform.googleapis.com" if self.location == "global" else self.location + "-aiplatform.googleapis.com"
        return ("https://%s/v1/projects/%s/locations/%s/publishers/google/models/%s:generateContent" %
                (host, quote(self.project, safe=""), quote(self.location, safe=""), quote(self.model, safe="")))

    def create_storyboard(self, brief: ProductionBrief, script=None, visual_bible=None) -> Storyboard:
        brief.validate()
        lines = [str(line).strip() for line in (script or []) if str(line).strip()]
        bible = dict(visual_bible or {})
        prompt = (
            "Create an original production storyboard. Return only JSON matching the supplied schema.\n"
            "Do not imitate a named living creator or existing copyrighted character, scene, or visual work. "
            "Do not invent factual claims; preserve supplied factual text exactly in narration and visual action. "
            "Keep product names, numbers, prices, and all Arabic lettering out of generated footage prompts so "
            "they can be added deterministically in post. Use only shot types and camera/transition values from "
            "the supplied enum lists. Make all shot durations positive and make their sum equal the target.\n\n"
            "BRIEF:\n%s\n\nSCRIPT LINES:\n%s\n\nVISUAL BIBLE:\n%s\n\n"
            "Allowed camera_move values: %s\nAllowed transition values: %s" % (
                json.dumps({"idea": brief.idea, "skill": brief.skill, "audience": brief.audience,
                            "goal": brief.goal, "style": brief.style,
                            "duration_seconds": brief.duration_seconds, "aspect_ratio": brief.aspect_ratio,
                            "language": brief.language, "constraints": brief.constraints},
                           ensure_ascii=False, indent=2),
                json.dumps(lines, ensure_ascii=False), json.dumps(bible, ensure_ascii=False, indent=2),
                json.dumps([move.value for move in CameraMove]),
                json.dumps([move.value for move in TransitionKind]),
            ))
        body = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseSchema": _RESPONSE_SCHEMA,
                "temperature": 0.55,
                "maxOutputTokens": 4096,
            },
        }
        response = self.transport.request("POST", self._endpoint(), headers={
            "Authorization": "Bearer " + self._token(),
            "Content-Type": "application/json; charset=utf-8",
        }, body=body, timeout=self.timeout)
        try:
            data = json.loads(response.decode("utf-8"))
        except (AttributeError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ProviderError("Gemini director returned invalid JSON") from exc
        self.last_usage = dict(data.get("usageMetadata") or {})
        candidates = data.get("candidates") or []
        parts = (candidates[0].get("content", {}).get("parts", []) if candidates else [])
        generated_text = "".join(part.get("text", "") for part in parts)
        if not generated_text:
            reason = candidates[0].get("finishReason") if candidates else "no candidates"
            raise ProviderError("Gemini director returned no storyboard text (%s)" % reason)
        try:
            plan = json.loads(generated_text)
            raw_shots = plan["shots"]
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            raise ProviderError("Gemini director response did not contain a valid shots array") from exc
        if not isinstance(raw_shots, list) or not raw_shots:
            raise ValidationError("Gemini director returned an empty storyboard")

        shots = []
        try:
            for index, raw in enumerate(raw_shots):
                duration = float(raw["duration_seconds"])
                if not math.isfinite(duration) or duration <= 0:
                    raise ValidationError("Generated shot durations must be finite and positive")
                shots.append(ShotPlan(
                    id=str(uuid4()), index=index, duration_seconds=duration,
                    shot_type=str(raw["shot_type"]).strip(),
                    camera_move=CameraMove(raw["camera_move"]),
                    visual_action=str(raw["visual_action"]).strip(),
                    narration=str(raw["narration"]).strip(), prompt=str(raw["prompt"]).strip(),
                    transition_in=TransitionKind(raw["transition_in"]).value,
                    transition_out=TransitionKind(raw["transition_out"]).value,
                ))
        except (KeyError, TypeError, ValueError) as exc:
            raise ValidationError("Gemini director used an unknown enum or omitted a required shot field") from exc

        generated_duration = sum(shot.duration_seconds for shot in shots)
        tolerance = max(1.0, brief.duration_seconds * 0.05)
        if abs(generated_duration - brief.duration_seconds) > tolerance:
            raise ValidationError("Gemini storyboard duration %.3fs is outside %.3fs of the target" %
                                  (generated_duration, tolerance))
        # Correct harmless JSON rounding in the last shot so the local timeline stays exact.
        shots[-1].duration_seconds += brief.duration_seconds - generated_duration
        storyboard = Storyboard(brief, shots, bible)
        errors = storyboard.validate()
        if errors:
            raise ValidationError("Invalid Gemini storyboard: " + "; ".join(errors))
        return storyboard
