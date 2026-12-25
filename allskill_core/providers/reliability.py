"""Retry policy, provider health tracking, and deterministic request fingerprinting."""

from __future__ import annotations

import hashlib
import json
import random
import re
import time
from dataclasses import asdict, dataclass
from typing import Any, Callable, Dict, Optional, Tuple

from ..errors import BudgetError, ProviderError, ValidationError

_HTTP_STATUS_RE = re.compile(r"Provider HTTP\s+(\d{3})\b")


def request_fingerprint(provider: str, operation: str, payload: Dict[str, Any]) -> str:
    """Compute a stable SHA-256 fingerprint for cache and duplicate-job protection."""
    canonical = json.dumps(
        {"provider": provider, "operation": operation, "payload": payload},
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 3
    base_delay_seconds: float = 0.5
    max_delay_seconds: float = 8.0
    jitter: float = 0.1
    retryable_statuses: Tuple[int, ...] = (429, 500, 502, 503, 504)

    def should_retry(self, exc: Exception, attempt: int) -> bool:
        if attempt >= self.max_attempts:
            return False
        if isinstance(exc, (ValidationError, BudgetError)):
            return False
        message = str(exc)
        match = _HTTP_STATUS_RE.search(message)
        if match:
            code = int(match.group(1))
            return code in self.retryable_statuses
        return isinstance(exc, (TimeoutError, ConnectionError, ProviderError)) and (
            "HTTP 4" not in message or "HTTP 429" in message
        )

    def delay_for(self, attempt: int) -> float:
        exp = min(self.max_delay_seconds, self.base_delay_seconds * (2 ** max(0, attempt - 1)))
        if self.jitter <= 0:
            return exp
        return max(0.0, exp + random.uniform(-exp * self.jitter, exp * self.jitter))


class RetryTransport:
    """Wrap any HTTP transport with bounded retries and exponential backoff."""

    def __init__(self, inner, policy: Optional[RetryPolicy] = None,
                 sleep_fn: Callable[[float], None] = time.sleep):
        self.inner = inner
        self.policy = policy or RetryPolicy()
        self.sleep_fn = sleep_fn
        self.attempts = 0

    def request(self, method, url, headers=None, body=None, timeout=60):
        last_exc: Optional[Exception] = None
        for attempt in range(1, max(1, self.policy.max_attempts) + 1):
            self.attempts += 1
            try:
                return self.inner.request(method, url, headers=headers, body=body, timeout=timeout)
            except Exception as exc:
                last_exc = exc
                if not self.policy.should_retry(exc, attempt):
                    raise
                delay = self.policy.delay_for(attempt)
                if delay > 0:
                    self.sleep_fn(delay)
        raise last_exc if last_exc is not None else ProviderError("Transport failed with no response")


@dataclass
class ProviderHealth:
    provider: str
    status: str = "healthy"  # healthy | degraded | open
    total_calls: int = 0
    total_failures: int = 0
    consecutive_failures: int = 0
    last_latency_ms: Optional[float] = None
    last_error: Optional[str] = None
    circuit_open_until: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class HealthTracker:
    """In-memory circuit breaker and health reporter for configured providers."""

    def __init__(self, failure_threshold: int = 3, cooldown_seconds: float = 60.0,
                 clock: Callable[[], float] = time.monotonic):
        self.failure_threshold = max(1, failure_threshold)
        self.cooldown_seconds = max(1.0, cooldown_seconds)
        self.clock = clock
        self._records: Dict[str, ProviderHealth] = {}

    def get(self, provider: str) -> ProviderHealth:
        if provider not in self._records:
            self._records[provider] = ProviderHealth(provider=provider)
        record = self._records[provider]
        if record.status == "open" and self.clock() >= record.circuit_open_until:
            record.status = "degraded"
        return record

    def is_available(self, provider: str) -> bool:
        return self.get(provider).status != "open"

    def record_success(self, provider: str, latency_ms: Optional[float] = None) -> ProviderHealth:
        record = self.get(provider)
        record.total_calls += 1
        record.consecutive_failures = 0
        record.last_error = None
        record.status = "healthy"
        record.circuit_open_until = 0.0
        if latency_ms is not None:
            record.last_latency_ms = round(float(latency_ms), 2)
        return record

    def record_failure(self, provider: str, error: str, latency_ms: Optional[float] = None) -> ProviderHealth:
        record = self.get(provider)
        record.total_calls += 1
        record.total_failures += 1
        record.consecutive_failures += 1
        record.last_error = str(error)[:500]
        if latency_ms is not None:
            record.last_latency_ms = round(float(latency_ms), 2)
        if record.consecutive_failures >= self.failure_threshold:
            record.status = "open"
            record.circuit_open_until = self.clock() + self.cooldown_seconds
        else:
            record.status = "degraded"
        return record

    def summary(self) -> Dict[str, Dict[str, Any]]:
        return {name: self.get(name).to_dict() for name in sorted(self._records)}
