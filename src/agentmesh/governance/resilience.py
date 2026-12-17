"""Resilience and FinOps primitives: CircuitBreaker and per-tenant spend caps."""

from __future__ import annotations

import time
from collections import defaultdict
from collections.abc import Callable


class CircuitOpenError(RuntimeError):
    """Raised when a downstream enterprise system circuit breaker is open."""


class BudgetExceededError(RuntimeError):
    """Raised when a tenant exceeds its daily AI spend cap."""


class CircuitBreaker:
    """Three-state circuit breaker (CLOSED -> OPEN -> HALF_OPEN) for external adapters."""

    def __init__(
        self,
        failure_threshold: int = 3,
        recovery_timeout_sec: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.failure_threshold = max(1, failure_threshold)
        self.recovery_timeout_sec = recovery_timeout_sec
        self._clock = clock
        self._state = "CLOSED"
        self._failures = 0
        self._opened_at = 0.0

    @property
    def state(self) -> str:
        if self._state == "OPEN":
            if self._clock() - self._opened_at >= self.recovery_timeout_sec:
                self._state = "HALF_OPEN"
        return self._state

    def before_call(self) -> None:
        if self.state == "OPEN":
            raise CircuitOpenError("Downstream adapter circuit breaker is OPEN")

    def record_success(self) -> None:
        self._failures = 0
        self._state = "CLOSED"

    def record_failure(self) -> None:
        self._failures += 1
        if self._state == "HALF_OPEN" or self._failures >= self.failure_threshold:
            self._state = "OPEN"
            self._opened_at = self._clock()


class FinOpsBudgetTracker:
    """Tracks per-tenant token and USD spend against daily FinOps thresholds."""

    def __init__(self) -> None:
        self._spend_usd: dict[str, float] = defaultdict(float)
        self._tokens: dict[str, int] = defaultdict(int)

    def check_and_record(
        self,
        tenant_id: str,
        daily_budget_usd: float,
        estimated_cost_usd: float,
        tokens: int = 0,
    ) -> dict[str, float | int]:
        projected = self._spend_usd[tenant_id] + max(0.0, estimated_cost_usd)
        if projected > daily_budget_usd:
            raise BudgetExceededError(
                f"Tenant '{tenant_id}' projected spend ${projected:.4f} "
                f"exceeds daily cap ${daily_budget_usd:.2f}"
            )
        self._spend_usd[tenant_id] = projected
        self._tokens[tenant_id] += max(0, tokens)
        return {
            "spent_usd": round(self._spend_usd[tenant_id], 6),
            "remaining_usd": round(max(0.0, daily_budget_usd - self._spend_usd[tenant_id]), 6),
            "tokens_used": self._tokens[tenant_id],
        }

    def snapshot(self, tenant_id: str) -> dict[str, float | int]:
        return {
            "spent_usd": round(self._spend_usd[tenant_id], 6),
            "tokens_used": self._tokens[tenant_id],
        }
