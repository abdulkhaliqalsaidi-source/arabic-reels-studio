"""Provider-agnostic Coloring Illustration Generation Pipeline.

Integrates cleanly with `allskill_core` provider infrastructure (`ImageRequest`,
`ProviderManager`, `GenerationService`, `TaskStore`, `BudgetPolicy`, `RetryPolicy`)
while remaining strictly offline-first:

- Default provider is `local-lineart` ($0.00, offline parametric pure B&W line art).
- Paid providers (`runway`, `openai-image`, `vertex-imagen`, or custom registered
  providers) are NEVER invoked unless explicitly configured with
  `allow_paid_providers=True`, valid credentials, and sufficient budget.
- Never silently switches from an offline/free provider to a paid provider.
- Supports text-to-image, reference-image conditioning, image editing, retries,
  controlled fallback, content-hash caching, failure reporting, and cost estimates.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
import base64
from dataclasses import asdict, dataclass, field
import hashlib
import json
import os
from pathlib import Path
import time
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from PIL import Image, ImageDraw

from allskill_core.config import CoreConfig
from allskill_core.errors import (
    BudgetError,
    ProviderConfigurationError,
    ProviderError,
    ProviderNotSupportedError,
    ValidationError,
)
from allskill_core.jobs import BudgetPolicy, TaskStore
from allskill_core.providers.http import UrlLibTransport
from allskill_core.providers.manager import ProviderManager
from allskill_core.providers.reliability import RetryPolicy, RetryTransport
from allskill_core.service import GenerationService
from allskill_core.types import ImageRequest, TaskStatus

from .coloring_lineart import (
    render_character_reference,
    render_cover_illustration,
    render_scene_illustration,
)
from .models import CharacterProfile, ProviderConfig, StoryboardScene


@dataclass(frozen=True)
class ProviderCapabilities:
    name: str
    is_paid: bool
    supports_text_to_image: bool = True
    supports_reference_conditioning: bool = False
    supports_image_editing: bool = False
    max_resolution: Tuple[int, int] = (2048, 2048)
    estimated_cost_per_image_usd: float = 0.0
    notes: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class IllustrationGenerationRequest:
    kind: str  # character_reference | scene | cover | edit
    prompt: str
    negative_prompt: str
    output_path: str
    width: int = 1600
    height: int = 1200
    aspect_ratio: str = "4:3"
    model: str = "coloring-lineart-v1"
    seed: Optional[int] = None
    age_group: str = "6-8"
    illustration_style: str = "classic_coloring_book"
    reference_images: List[Dict[str, str]] = field(default_factory=list)
    source_image_path: Optional[str] = None
    character_profile: Optional[CharacterProfile] = None
    scene: Optional[StoryboardScene] = None
    characters: Dict[str, CharacterProfile] = field(default_factory=dict)
    environment: str = "meadow"
    force: bool = False


@dataclass
class GenerationOutcome:
    provider: str
    model: str
    output_path: str
    estimated_cost_usd: float = 0.0
    actual_cost_usd: Optional[float] = None
    cache_hit: bool = False
    used_reference_conditioning: bool = False
    fallback_used: bool = False
    attempts: int = 1
    warnings: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)


class ColoringImageProvider(ABC):
    """Abstract base interface for coloring-book image providers."""

    @property
    @abstractmethod
    def capabilities(self) -> ProviderCapabilities:
        """Declare supported capabilities and pricing honestly."""

    @abstractmethod
    def generate(self, request: IllustrationGenerationRequest) -> GenerationOutcome:
        """Generate or edit an illustration and write a PNG/image to `request.output_path`."""


class LocalLineArtProvider(ColoringImageProvider):
    """Offline parametric pure black-and-white children's coloring illustrator."""

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            name="local-lineart",
            is_paid=False,
            supports_text_to_image=True,
            supports_reference_conditioning=True,
            supports_image_editing=True,
            max_resolution=(3600, 3600),
            estimated_cost_per_image_usd=0.0,
            notes="Offline deterministic 2x-supersampled pure B&W parametric Character Bible line-art synthesizer.",
        )

    def generate(self, request: IllustrationGenerationRequest) -> GenerationOutcome:
        out = Path(request.output_path)
        if request.kind == "character_reference":
            if request.character_profile is None:
                raise ValidationError("character_reference requires character_profile")
            render_character_reference(
                request.character_profile,
                out,
                age_group=request.age_group,
                style=request.illustration_style,
                width=request.width,
                height=request.height,
            )
            return GenerationOutcome(
                provider=self.capabilities.name,
                model=request.model or "coloring-lineart-v1",
                output_path=str(out.resolve()),
                estimated_cost_usd=0.0,
                actual_cost_usd=0.0,
                used_reference_conditioning=True,
                metadata={"mode": "parametric_character_sheet"},
            )

        if request.kind == "cover":
            render_cover_illustration(
                request.characters,
                request.environment,
                out,
                age_group=request.age_group,
                style=request.illustration_style,
                width=request.width,
                height=request.height,
            )
            return GenerationOutcome(
                provider=self.capabilities.name,
                model=request.model or "coloring-lineart-v1",
                output_path=str(out.resolve()),
                estimated_cost_usd=0.0,
                actual_cost_usd=0.0,
                used_reference_conditioning=bool(request.reference_images),
                metadata={"mode": "parametric_cover"},
            )

        if request.scene is None:
            raise ValidationError("scene/edit request requires storyboard scene metadata for local-lineart")

        render_scene_illustration(
            request.scene,
            request.characters,
            out,
            age_group=request.age_group,
            width=request.width,
            height=request.height,
        )
        return GenerationOutcome(
            provider=self.capabilities.name,
            model=request.model or "coloring-lineart-v1",
            output_path=str(out.resolve()),
            estimated_cost_usd=0.0,
            actual_cost_usd=0.0,
            used_reference_conditioning=bool(request.reference_images),
            metadata={"mode": "parametric_scene_lineart"},
        )


class MockImageProvider(ColoringImageProvider):
    """Deterministic test provider supporting failure injection, paid simulation, and call auditing."""

    def __init__(
        self,
        name: str = "mock",
        is_paid: bool = False,
        supports_reference: bool = True,
        estimated_cost_usd: float = 0.0,
        fail_times: int = 0,
        always_fail: bool = False,
        produce_defective_color: bool = False,
    ):
        self._caps = ProviderCapabilities(
            name=name,
            is_paid=is_paid,
            supports_text_to_image=True,
            supports_reference_conditioning=supports_reference,
            supports_image_editing=True,
            max_resolution=(2400, 2400),
            estimated_cost_per_image_usd=estimated_cost_usd,
            notes="Mock test provider for deterministic offline QA.",
        )
        self.fail_times = fail_times
        self.always_fail = always_fail
        self.produce_defective_color = produce_defective_color
        self.calls: List[IllustrationGenerationRequest] = []

    @property
    def capabilities(self) -> ProviderCapabilities:
        return self._caps

    def generate(self, request: IllustrationGenerationRequest) -> GenerationOutcome:
        self.calls.append(request)
        if self.always_fail or len(self.calls) <= self.fail_times:
            raise ProviderError(f"Mock provider {self._caps.name} simulated failure #{len(self.calls)}")

        out = Path(request.output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        if self.produce_defective_color:
            img = Image.new("RGB", (request.width, request.height), (255, 120, 180))
            ImageDraw.Draw(img).rectangle((40, 40, request.width - 40, request.height - 40), fill=(40, 160, 220))
            img.save(str(out), format="PNG", dpi=(300, 300))
        else:
            # Draw clean B&W geometric storybook line art directly.
            img = Image.new("RGB", (request.width, request.height), (255, 255, 255))
            d = ImageDraw.Draw(img)
            w, h = request.width, request.height
            d.rounded_rectangle((w * 0.08, h * 0.08, w * 0.92, h * 0.92), radius=32, fill=(255, 255, 255), outline=(0, 0, 0), width=6)
            d.ellipse((w * 0.34, h * 0.22, w * 0.66, h * 0.56), fill=(255, 255, 255), outline=(0, 0, 0), width=6)
            d.rectangle((w * 0.38, h * 0.56, w * 0.62, h * 0.84), fill=(255, 255, 255), outline=(0, 0, 0), width=6)
            img.save(str(out), format="PNG", dpi=(300, 300))

        return GenerationOutcome(
            provider=self._caps.name,
            model=request.model or "mock-v1",
            output_path=str(out.resolve()),
            estimated_cost_usd=self._caps.estimated_cost_per_image_usd,
            actual_cost_usd=self._caps.estimated_cost_per_image_usd,
            used_reference_conditioning=bool(request.reference_images) and self._caps.supports_reference_conditioning,
            metadata={"call_index": len(self.calls)},
        )


class AllSkillRunwayImageProvider(ColoringImageProvider):
    """Bridges the existing `allskill_core` RunwayProvider + GenerationService + TaskStore."""

    def __init__(
        self,
        config: Optional[CoreConfig] = None,
        providers: Optional[ProviderManager] = None,
        task_store: Optional[TaskStore] = None,
        project_id: Optional[str] = None,
        poll_interval_seconds: float = 2.0,
        max_polls: int = 45,
        sleep_fn: Callable[[float], None] = time.sleep,
    ):
        self.config = config or CoreConfig.from_env()
        self.providers = providers or ProviderManager.from_env(self.config)
        self.task_store = task_store or TaskStore(self.config.database_path)
        self.project_id = project_id
        self.poll_interval_seconds = poll_interval_seconds
        self.max_polls = max_polls
        self.sleep_fn = sleep_fn

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            name="runway",
            is_paid=True,
            supports_text_to_image=True,
            supports_reference_conditioning=True,
            supports_image_editing=False,
            max_resolution=(1920, 1920),
            estimated_cost_per_image_usd=0.08,
            notes="Uses existing allskill_core RunwayProvider (/text_to_image with referenceImages conditioning).",
        )

    def generate(self, request: IllustrationGenerationRequest) -> GenerationOutcome:
        if "runway" not in self.providers.image:
            raise ProviderConfigurationError("Runway image provider is not configured (set RUNWAYML_API_SECRET)")
        model = request.model or self.config.runway_image_model or "gen4_image"
        refs = [
            {"uri": item["uri"], **({"tag": item["tag"]} if item.get("tag") else {})}
            for item in (request.reference_images or [])
            if isinstance(item, dict) and str(item.get("uri", "")).startswith(("https://", "data:image/", "gs://"))
        ]
        img_req = ImageRequest(
            prompt=request.prompt,
            model=model,
            aspect_ratio=request.aspect_ratio,
            reference_images=refs,
            seed=request.seed,
            estimated_cost_usd=self.capabilities.estimated_cost_per_image_usd,
        )
        svc = GenerationService(self.providers, self.task_store, budget_limit_usd=self.config.project_budget_usd)
        task = svc.submit_image("runway", img_req, project_id=self.project_id, force=request.force)
        local_id = task.metadata.get("local_task_id")
        polls = 0
        while task.status not in (TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED) and polls < self.max_polls:
            self.sleep_fn(self.poll_interval_seconds)
            task = svc.poll(local_id)
            polls += 1
        if task.status != TaskStatus.COMPLETED:
            raise ProviderError(f"Runway image generation did not complete (status={task.status.value}, error={task.error})")
        downloaded = self.providers.image_provider("runway").download(task, request.output_path)
        return GenerationOutcome(
            provider="runway",
            model=model,
            output_path=downloaded,
            estimated_cost_usd=self.capabilities.estimated_cost_per_image_usd,
            actual_cost_usd=task.actual_cost_usd,
            cache_hit=bool(task.metadata.get("cache_hit")),
            used_reference_conditioning=bool(refs),
            metadata={"remote_task_id": task.task_id, "local_task_id": local_id},
        )


class OpenAICompatibleImageProvider(ColoringImageProvider):
    """Explicit opt-in adapter for OpenAI / OpenAI-compatible Images REST APIs."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        default_model: str = "gpt-image-1",
        transport=None,
        timeout: int = 120,
    ):
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY")
        self.base_url = (base_url or os.environ.get("OPENAI_IMAGE_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
        self.default_model = default_model
        self.transport = transport or RetryTransport(UrlLibTransport(), RetryPolicy(max_attempts=3))
        self.timeout = timeout

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            name="openai-image",
            is_paid=True,
            supports_text_to_image=True,
            supports_reference_conditioning=False,
            supports_image_editing=False,
            max_resolution=(1536, 1536),
            estimated_cost_per_image_usd=0.06,
            notes="Explicit opt-in OpenAI-compatible /images/generations REST provider (prompt-locked character fallback).",
        )

    def generate(self, request: IllustrationGenerationRequest) -> GenerationOutcome:
        if not self.api_key:
            raise ProviderConfigurationError("Set OPENAI_API_KEY before using the openai-image provider")
        model = request.model or self.default_model
        size = "1024x1024" if request.width == request.height else ("1536x1024" if request.width > request.height else "1024x1536")
        prompt = request.prompt
        if request.negative_prompt:
            prompt = f"{prompt}\nAvoid strictly: {request.negative_prompt}"
        payload = {
            "model": model,
            "prompt": prompt,
            "size": size,
            "n": 1,
            "response_format": "b64_json",
        }
        raw = self.transport.request(
            "POST",
            f"{self.base_url}/images/generations",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            body=payload,
            timeout=self.timeout,
        )
        try:
            data = json.loads(raw.decode("utf-8"))
            b64 = data["data"][0]["b64_json"]
            img_bytes = base64.b64decode(b64)
        except Exception as exc:
            raise ProviderError("openai-image provider returned an unexpected response payload") from exc

        out = Path(request.output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(img_bytes)
        warnings = []
        if request.reference_images:
            warnings.append(
                "openai-image /images/generations does not accept direct reference-image tensors; "
                "applied Character Bible verbatim text lock fallback — manual consistency review required."
            )
        return GenerationOutcome(
            provider=self.capabilities.name,
            model=model,
            output_path=str(out.resolve()),
            estimated_cost_usd=self.capabilities.estimated_cost_per_image_usd,
            used_reference_conditioning=False,
            warnings=warnings,
        )


class ColoringImagePipeline:
    """Orchestrates provider selection, strict offline/paid safety, retries, fallback, and caching."""

    def __init__(
        self,
        provider_config: Optional[ProviderConfig] = None,
        cache_dir: Optional[Path] = None,
        max_retries: int = 2,
        retry_delay_seconds: float = 0.0,
        sleep_fn: Callable[[float], None] = time.sleep,
    ):
        self.provider_config = provider_config or ProviderConfig()
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self.max_retries = max(1, int(max_retries))
        self.retry_delay_seconds = max(0.0, float(retry_delay_seconds))
        self.sleep_fn = sleep_fn
        self._budget = BudgetPolicy(self.provider_config.max_budget_usd)
        self._spent_usd: float = 0.0
        self._providers: Dict[str, ColoringImageProvider] = {}

        # Always register built-in offline providers and explicit opt-in adapters.
        self.register_provider(LocalLineArtProvider())
        self.register_provider(MockImageProvider())
        self.register_provider(AllSkillRunwayImageProvider())
        self.register_provider(OpenAICompatibleImageProvider())

    def register_provider(self, provider: ColoringImageProvider) -> None:
        self._providers[provider.capabilities.name] = provider

    def get_provider(self, name: str) -> ColoringImageProvider:
        if name not in self._providers:
            raise ProviderConfigurationError(f"Unknown coloring image provider: {name!r}")
        return self._providers[name]

    def list_providers(self) -> Dict[str, Dict[str, Any]]:
        return {name: prov.capabilities.to_dict() for name, prov in sorted(self._providers.items())}

    def estimate_batch_cost(self, image_count: int, provider_name: Optional[str] = None) -> Dict[str, Any]:
        pname = provider_name or self.provider_config.image_provider
        prov = self.get_provider(pname)
        unit = prov.capabilities.estimated_cost_per_image_usd
        total = round(unit * max(0, int(image_count)), 4)
        within_budget = True
        if self.provider_config.max_budget_usd is not None and prov.capabilities.is_paid:
            within_budget = (self._spent_usd + total) <= self.provider_config.max_budget_usd
        return {
            "provider": pname,
            "is_paid": prov.capabilities.is_paid,
            "image_count": int(image_count),
            "unit_cost_usd": unit,
            "estimated_total_usd": total,
            "budget_limit_usd": self.provider_config.max_budget_usd,
            "within_budget": within_budget,
        }

    def _cache_key(self, provider_name: str, request: IllustrationGenerationRequest) -> str:
        payload = {
            "provider": provider_name,
            "kind": request.kind,
            "prompt": request.prompt,
            "negative_prompt": request.negative_prompt,
            "width": request.width,
            "height": request.height,
            "model": request.model,
            "seed": request.seed,
            "age_group": request.age_group,
            "style": request.illustration_style,
            "refs": [r.get("tag") or r.get("uri", "")[:48] for r in (request.reference_images or [])],
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:24]

    def _enforce_paid_policy(self, primary_is_paid: bool, candidate: ColoringImageProvider) -> None:
        caps = candidate.capabilities
        if caps.is_paid and not self.provider_config.allow_paid_providers:
            raise ProviderConfigurationError(
                f"Provider {caps.name!r} is a paid provider, but allow_paid_providers is False. "
                "Enable paid providers explicitly and set a budget before running."
            )
        if not primary_is_paid and caps.is_paid:
            raise ProviderConfigurationError(
                f"Refusing to silently switch from offline/free provider to paid provider {caps.name!r}."
            )
        if caps.is_paid:
            self._budget.check(caps.estimated_cost_per_image_usd, self._spent_usd)

    def generate(self, request: IllustrationGenerationRequest) -> GenerationOutcome:
        primary_name = self.provider_config.image_provider
        primary = self.get_provider(primary_name)
        primary_is_paid = primary.capabilities.is_paid
        candidates = [primary_name] + [
            fb for fb in self.provider_config.fallback_providers if fb != primary_name
        ]

        last_error: Optional[Exception] = None
        for idx, pname in enumerate(candidates):
            provider = self.get_provider(pname)
            # Enforce offline/paid & budget policy strictly before touching any provider!
            self._enforce_paid_policy(primary_is_paid, provider)

            if self.cache_dir is not None and not request.force:
                key = self._cache_key(pname, request)
                cached_file = self.cache_dir / f"{key}.png"
                if cached_file.is_file() and cached_file.stat().st_size > 0:
                    target = Path(request.output_path)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(cached_file.read_bytes())
                    return GenerationOutcome(
                        provider=pname,
                        model=request.model,
                        output_path=str(target.resolve()),
                        estimated_cost_usd=0.0,
                        actual_cost_usd=0.0,
                        cache_hit=True,
                        used_reference_conditioning=provider.capabilities.supports_reference_conditioning
                        and bool(request.reference_images),
                        fallback_used=(idx > 0),
                        attempts=0,
                    )

            attempts = 0
            while attempts < self.max_retries:
                attempts += 1
                try:
                    outcome = provider.generate(request)
                    outcome.fallback_used = idx > 0
                    outcome.attempts = attempts
                    if provider.capabilities.is_paid:
                        self._spent_usd += float(
                            outcome.actual_cost_usd
                            if outcome.actual_cost_usd is not None
                            else provider.capabilities.estimated_cost_per_image_usd
                        )
                    if not provider.capabilities.supports_reference_conditioning and request.reference_images:
                        note = (
                            f"Provider {pname!r} does not support native reference-image conditioning; "
                            "Character Bible text-lock fallback used."
                        )
                        if note not in outcome.warnings:
                            outcome.warnings.append(note)
                    if self.cache_dir is not None and Path(outcome.output_path).is_file():
                        self.cache_dir.mkdir(parents=True, exist_ok=True)
                        key = self._cache_key(pname, request)
                        (self.cache_dir / f"{key}.png").write_bytes(Path(outcome.output_path).read_bytes())
                    return outcome
                except (BudgetError, ProviderConfigurationError, ProviderNotSupportedError, ValidationError):
                    raise
                except Exception as exc:
                    last_error = exc
                    if attempts < self.max_retries and self.retry_delay_seconds > 0:
                        self.sleep_fn(self.retry_delay_seconds * attempts)

        raise ProviderError(
            f"All configured image providers failed ({', '.join(candidates)}): {last_error}"
        ) from last_error
