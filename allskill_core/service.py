"""Paid-generation orchestration with a local resumable record."""

from typing import Optional

from .errors import ProviderError
from .jobs import BudgetPolicy, TaskStore
from .types import ImageRequest, ProviderTask, TaskStatus, VideoRequest


class GenerationService:
    """Submits only explicit provider requests and persists each returned task."""

    def __init__(self, providers, task_store: TaskStore, budget_limit_usd: Optional[float] = None):
        self.providers = providers
        self.task_store = task_store
        self.budget = BudgetPolicy(budget_limit_usd)

    def _reserve(self, provider_name, estimate, project_id, media_type):
        return self.task_store.reserve_pending(
            provider_name, project_id, estimate, self.budget.limit_usd, {"media_type": media_type})

    def submit_video(self, provider_name: str, request: VideoRequest, project_id: Optional[str] = None) -> ProviderTask:
        request.validate()
        local_id = self._reserve(provider_name, request.estimated_cost_usd, project_id, "video")
        try:
            task = self.providers.video_provider(provider_name).generate(request)
            task.metadata.update(local_task_id=local_id, media_type="video")
            task.estimated_cost_usd = request.estimated_cost_usd
            self.task_store.save(task)
            return task
        except Exception as exc:
            self.task_store.save(ProviderTask(
                provider=provider_name, task_id=local_id, status=TaskStatus.FAILED,
                estimated_cost_usd=request.estimated_cost_usd, error=str(exc),
                metadata={"local_task_id": local_id, "media_type": "video"},
            ))
            raise

    def submit_image(self, provider_name: str, request: ImageRequest, project_id: Optional[str] = None) -> ProviderTask:
        request.validate()
        local_id = self._reserve(provider_name, request.estimated_cost_usd, project_id, "image")
        try:
            task = self.providers.image_provider(provider_name).generate_image(request)
            task.metadata.update(local_task_id=local_id, media_type="image")
            task.estimated_cost_usd = request.estimated_cost_usd
            self.task_store.save(task)
            return task
        except Exception as exc:
            self.task_store.save(ProviderTask(
                provider=provider_name, task_id=local_id, status=TaskStatus.FAILED,
                estimated_cost_usd=request.estimated_cost_usd, error=str(exc),
                metadata={"local_task_id": local_id, "media_type": "image"},
            ))
            raise

    def poll(self, local_task_id: str) -> ProviderTask:
        record = self.task_store.get(local_task_id)
        if not record:
            raise ProviderError("Unknown local task: %s" % local_task_id)
        if record["status"] in (TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED):
            return ProviderTask(
                provider=record["provider"], task_id=record["provider_task_id"], status=record["status"],
                output_uris=record["output_uris"], local_path=record["local_path"], error=record["error"],
                estimated_cost_usd=record["estimated_cost_usd"], actual_cost_usd=record["actual_cost_usd"],
                created_at=record["created_at"], updated_at=record["updated_at"],
                metadata=dict(record["metadata"], local_task_id=local_task_id),
            )
        provider = (self.providers.image_provider(record["provider"])
                    if record["metadata"].get("media_type") == "image"
                    else self.providers.video_provider(record["provider"]))
        task = provider.get_status(record["provider_task_id"])
        task.metadata["local_task_id"] = local_task_id
        task.estimated_cost_usd = record["estimated_cost_usd"]
        task.actual_cost_usd = task.actual_cost_usd if task.actual_cost_usd is not None else record["actual_cost_usd"]
        task.created_at = record["created_at"]
        self.task_store.save(task)
        return task

    def resume(self, project_id: Optional[str] = None):
        return [self.poll(item["id"]) for item in self.task_store.list_resumable(project_id)]
