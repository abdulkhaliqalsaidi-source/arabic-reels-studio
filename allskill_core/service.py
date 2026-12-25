"""Paid-generation orchestration with local resumable records, cache, retries, health, and budget gates."""

from __future__ import annotations

import time
from typing import Callable, Dict, Optional, Sequence

from .director import ProductionBrief, Storyboard
from .errors import BudgetError, ProviderError, ValidationError
from .jobs import BudgetPolicy, TaskStore
from .providers.reliability import request_fingerprint
from .types import ImageRequest, ProviderTask, TaskStatus, VideoRequest


class GenerationService:
    """Submits only explicit provider requests and persists each returned task."""

    def __init__(self, providers, task_store: TaskStore, budget_limit_usd: Optional[float] = None):
        self.providers = providers
        self.task_store = task_store
        self.budget = BudgetPolicy(budget_limit_usd)

    def _reserve(self, provider_name, estimate, project_id, media_type, request_hash=None):
        return self.task_store.reserve_pending(
            provider_name, project_id, estimate, self.budget.limit_usd,
            {"media_type": media_type}, request_hash=request_hash,
        )

    def _record_health(self, provider_name: str, success: bool, latency_ms: float, error: Optional[str] = None) -> None:
        health = getattr(self.providers, "health", None)
        if health is None:
            return
        if success:
            health.record_success(provider_name, latency_ms=latency_ms)
        else:
            health.record_failure(provider_name, error or "provider error", latency_ms=latency_ms)

    def _task_from_record(self, record: Dict[str, object], cache_hit: bool = False) -> ProviderTask:
        metadata = dict(record["metadata"])
        metadata["local_task_id"] = record["id"]
        if cache_hit:
            metadata["cache_hit"] = True
        return ProviderTask(
            provider=record["provider"], task_id=record["provider_task_id"], status=record["status"],
            output_uris=record["output_uris"], local_path=record["local_path"], error=record["error"],
            estimated_cost_usd=record["estimated_cost_usd"], actual_cost_usd=record["actual_cost_usd"],
            currency=record.get("currency", "USD"), reconciled_at=record.get("reconciled_at"),
            request_hash=record.get("request_hash"), created_at=record["created_at"],
            updated_at=record["updated_at"], metadata=metadata,
        )

    def _video_fingerprint(self, provider_name: str, request: VideoRequest) -> str:
        return request_fingerprint(provider_name, "video", {
            "prompt": request.prompt,
            "model": request.model,
            "duration_seconds": request.duration_seconds,
            "aspect_ratio": request.aspect_ratio,
            "image_uri": request.image_uri,
            "last_frame_uri": request.last_frame_uri,
            "reference_images": request.reference_images,
            "negative_prompt": request.negative_prompt,
            "seed": request.seed,
        })

    def _image_fingerprint(self, provider_name: str, request: ImageRequest) -> str:
        return request_fingerprint(provider_name, "image", {
            "prompt": request.prompt,
            "model": request.model,
            "aspect_ratio": request.aspect_ratio,
            "reference_images": request.reference_images,
            "seed": request.seed,
        })

    def submit_video(
        self,
        provider_name: str,
        request: VideoRequest,
        project_id: Optional[str] = None,
        use_cache: bool = True,
        force: bool = False,
        fallback_providers: Sequence[str] = (),
    ) -> ProviderTask:
        request.validate()
        candidates = [provider_name] + [p for p in fallback_providers if p != provider_name]
        last_exc: Optional[Exception] = None
        for idx, candidate in enumerate(candidates):
            req_hash = self._video_fingerprint(candidate, request)
            if use_cache and not force:
                existing = self.task_store.find_by_request_hash(req_hash, project_id=project_id)
                if existing is not None:
                    return self._task_from_record(existing, cache_hit=True)
            health = getattr(self.providers, "health", None)
            if health is not None and not health.is_available(candidate) and idx + 1 < len(candidates):
                last_exc = ProviderError("Provider %s circuit breaker is open" % candidate)
                continue
            local_id = self._reserve(candidate, request.estimated_cost_usd, project_id, "video", request_hash=req_hash)
            t0 = time.monotonic()
            try:
                task = self.providers.video_provider(candidate).generate(request)
                latency_ms = (time.monotonic() - t0) * 1000.0
                self._record_health(candidate, True, latency_ms)
                task.metadata.update(
                    local_task_id=local_id, media_type="video",
                    fallback_used=(candidate != provider_name),
                )
                task.estimated_cost_usd = request.estimated_cost_usd
                task.request_hash = req_hash
                self.task_store.save(task)
                return task
            except Exception as exc:
                latency_ms = (time.monotonic() - t0) * 1000.0
                self._record_health(candidate, False, latency_ms, str(exc))
                self.task_store.save(ProviderTask(
                    provider=candidate, task_id=local_id, status=TaskStatus.FAILED,
                    estimated_cost_usd=request.estimated_cost_usd, request_hash=req_hash, error=str(exc),
                    metadata={"local_task_id": local_id, "media_type": "video"},
                ))
                last_exc = exc
                if isinstance(exc, (BudgetError, ValidationError)) or idx + 1 >= len(candidates):
                    raise
        raise last_exc if last_exc is not None else ProviderError("No video provider available")

    def submit_image(
        self,
        provider_name: str,
        request: ImageRequest,
        project_id: Optional[str] = None,
        use_cache: bool = True,
        force: bool = False,
        fallback_providers: Sequence[str] = (),
    ) -> ProviderTask:
        request.validate()
        candidates = [provider_name] + [p for p in fallback_providers if p != provider_name]
        last_exc: Optional[Exception] = None
        for idx, candidate in enumerate(candidates):
            req_hash = self._image_fingerprint(candidate, request)
            if use_cache and not force:
                existing = self.task_store.find_by_request_hash(req_hash, project_id=project_id)
                if existing is not None:
                    return self._task_from_record(existing, cache_hit=True)
            health = getattr(self.providers, "health", None)
            if health is not None and not health.is_available(candidate) and idx + 1 < len(candidates):
                last_exc = ProviderError("Provider %s circuit breaker is open" % candidate)
                continue
            local_id = self._reserve(candidate, request.estimated_cost_usd, project_id, "image", request_hash=req_hash)
            t0 = time.monotonic()
            try:
                task = self.providers.image_provider(candidate).generate_image(request)
                latency_ms = (time.monotonic() - t0) * 1000.0
                self._record_health(candidate, True, latency_ms)
                task.metadata.update(
                    local_task_id=local_id, media_type="image",
                    fallback_used=(candidate != provider_name),
                )
                task.estimated_cost_usd = request.estimated_cost_usd
                task.request_hash = req_hash
                self.task_store.save(task)
                return task
            except Exception as exc:
                latency_ms = (time.monotonic() - t0) * 1000.0
                self._record_health(candidate, False, latency_ms, str(exc))
                self.task_store.save(ProviderTask(
                    provider=candidate, task_id=local_id, status=TaskStatus.FAILED,
                    estimated_cost_usd=request.estimated_cost_usd, request_hash=req_hash, error=str(exc),
                    metadata={"local_task_id": local_id, "media_type": "image"},
                ))
                last_exc = exc
                if isinstance(exc, (BudgetError, ValidationError)) or idx + 1 >= len(candidates):
                    raise
        raise last_exc if last_exc is not None else ProviderError("No image provider available")

    def submit_storyboard(
        self,
        director,
        brief: ProductionBrief,
        script=None,
        visual_bible=None,
        project_id: Optional[str] = None,
        estimated_cost_usd: Optional[float] = None,
        actual_cost_calculator: Optional[Callable[[Dict[str, object]], Optional[float]]] = None,
        provider_name: str = "google-gemini",
    ) -> tuple[Storyboard, str]:
        """Run an LLM director (e.g. Gemini) strictly under the project budget gate."""
        brief.validate()
        req_hash = request_fingerprint(provider_name, "storyboard", {
            "idea": brief.idea,
            "skill": brief.skill,
            "audience": brief.audience,
            "goal": brief.goal,
            "style": brief.style,
            "duration_seconds": brief.duration_seconds,
            "aspect_ratio": brief.aspect_ratio,
            "language": brief.language,
            "script": list(script or []),
            "visual_bible": dict(visual_bible or {}),
            "model": getattr(director, "model", None),
        })
        local_id = self._reserve(provider_name, estimated_cost_usd, project_id, "storyboard", request_hash=req_hash)
        t0 = time.monotonic()
        try:
            storyboard = director.create_storyboard(brief, script, visual_bible)
            latency_ms = (time.monotonic() - t0) * 1000.0
            self._record_health(provider_name, True, latency_ms)
            usage = dict(getattr(director, "last_usage", {}) or {})
            actual_cost = actual_cost_calculator(usage) if (actual_cost_calculator and usage) else None
            self.task_store.save(ProviderTask(
                provider=provider_name, task_id=local_id, status=TaskStatus.COMPLETED,
                estimated_cost_usd=estimated_cost_usd, actual_cost_usd=actual_cost,
                request_hash=req_hash,
                metadata={"local_task_id": local_id, "media_type": "storyboard", "usage": usage,
                          "shot_count": len(storyboard.shots)},
            ))
            return storyboard, local_id
        except Exception as exc:
            latency_ms = (time.monotonic() - t0) * 1000.0
            self._record_health(provider_name, False, latency_ms, str(exc))
            self.task_store.save(ProviderTask(
                provider=provider_name, task_id=local_id, status=TaskStatus.FAILED,
                estimated_cost_usd=estimated_cost_usd, request_hash=req_hash, error=str(exc),
                metadata={"local_task_id": local_id, "media_type": "storyboard"},
            ))
            raise

    def reconcile_cost(self, local_task_id: str, actual_cost_usd: float, currency: str = "USD"):
        return self.task_store.reconcile_cost(local_task_id, actual_cost_usd, currency=currency)

    def cost_summary(self, project_id: Optional[str] = None):
        return self.task_store.cost_summary(project_id)

    def poll(self, local_task_id: str) -> ProviderTask:
        record = self.task_store.get(local_task_id)
        if not record:
            raise ProviderError("Unknown local task: %s" % local_task_id)
        if record["status"] in (TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED):
            return self._task_from_record(record)
        provider = (self.providers.image_provider(record["provider"])
                    if record["metadata"].get("media_type") == "image"
                    else self.providers.video_provider(record["provider"]))
        task = provider.get_status(record["provider_task_id"])
        task.metadata["local_task_id"] = local_task_id
        task.estimated_cost_usd = record["estimated_cost_usd"]
        task.actual_cost_usd = task.actual_cost_usd if task.actual_cost_usd is not None else record["actual_cost_usd"]
        task.request_hash = record.get("request_hash")
        task.created_at = record["created_at"]
        self.task_store.save(task)
        return task

    def resume(self, project_id: Optional[str] = None):
        return [self.poll(item["id"]) for item in self.task_store.list_resumable(project_id)]
