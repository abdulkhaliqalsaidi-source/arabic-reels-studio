"""Provider registry and explicit environment configuration."""

from typing import Dict, Optional

from ..config import CoreConfig
from ..errors import ProviderConfigurationError
from .gemini import GoogleGeminiDirector
from .kling import KlingProvider
from .reliability import HealthTracker
from .runway import RunwayProvider
from .veo import GoogleVeoProvider


class ProviderManager:
    def __init__(self, video: Optional[Dict[str, object]] = None, image: Optional[Dict[str, object]] = None,
                 text: Optional[Dict[str, object]] = None, health: Optional[HealthTracker] = None):
        self.video = dict(video or {})
        self.image = dict(image or {})
        self.text = dict(text or {})
        self.health = health or HealthTracker()

    @classmethod
    def from_env(cls, config: Optional[CoreConfig] = None):
        config = config or CoreConfig.from_env()
        video = {}
        image = {}
        text = {}
        if config.runway_api_key:
            runway = RunwayProvider(api_key=config.runway_api_key)
            video["runway"] = runway
            image["runway"] = runway
        if config.google_cloud_project:
            video["google-veo"] = GoogleVeoProvider(
                project=config.google_cloud_project, location=config.google_cloud_location,
                model=config.google_veo_model,
            )
        if config.kling_api_key:
            video["kling"] = KlingProvider(
                api_key=config.kling_api_key,
                base_url=config.kling_base_url,
                default_model=config.kling_video_model,
            )
        if config.google_cloud_project and config.google_gemini_model:
            text["google-gemini"] = GoogleGeminiDirector(
                project=config.google_cloud_project, location=config.google_cloud_location,
                model=config.google_gemini_model,
            )
        return cls(video=video, image=image, text=text)

    def video_provider(self, name: str):
        try:
            return self.video[name]
        except KeyError as exc:
            raise ProviderConfigurationError("Video provider %r is not configured" % name) from exc

    def image_provider(self, name: str):
        try:
            return self.image[name]
        except KeyError as exc:
            raise ProviderConfigurationError("Image provider %r is not configured" % name) from exc

    def text_provider(self, name: str):
        try:
            return self.text[name]
        except KeyError as exc:
            raise ProviderConfigurationError("Text provider %r is not configured" % name) from exc

    def status(self):
        return {
            "video": sorted(self.video),
            "image": sorted(self.image),
            "text": sorted(self.text),
            "health": self.health.summary(),
        }
