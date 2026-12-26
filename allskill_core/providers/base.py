"""Interfaces for provider task submission, tracking, cancellation, and download."""

from abc import ABC, abstractmethod
from typing import Optional

from ..types import ImageRequest, ProviderTask, VideoRequest


class VideoProvider(ABC):
    name = "video-provider"

    @abstractmethod
    def generate(self, request: VideoRequest) -> ProviderTask:
        """Submit a video generation task and return its actual provider task id."""

    @abstractmethod
    def get_status(self, task_id: str) -> ProviderTask:
        """Read the provider's current task status."""

    @abstractmethod
    def download(self, task: ProviderTask, destination: str, output_index: int = 0) -> str:
        """Download a completed output to a local path."""

    @abstractmethod
    def cancel(self, task_id: str) -> ProviderTask:
        """Cancel a running task when the provider supports cancellation."""


class ImageProvider(ABC):
    name = "image-provider"

    @abstractmethod
    def generate_image(self, request: ImageRequest) -> ProviderTask:
        """Submit an image generation task."""

    @abstractmethod
    def get_status(self, task_id: str) -> ProviderTask:
        """Read the provider's current task status."""

    @abstractmethod
    def download(self, task: ProviderTask, destination: str, output_index: int = 0) -> str:
        """Download a completed output to a local path."""

    @abstractmethod
    def cancel(self, task_id: str) -> ProviderTask:
        """Cancel a running task when the provider supports cancellation."""
