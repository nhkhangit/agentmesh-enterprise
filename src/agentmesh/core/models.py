"""Core domain models for tenants, actors, MCP specs, audit records, and ROI tracking."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class TenantContext:
    tenant_id: str
    allowed_departments: frozenset[str] = field(
        default_factory=lambda: frozenset({"public", "engineering", "sales", "support"})
    )
    daily_budget_usd: float = 25.0


@dataclass(frozen=True)
class ActorContext:
    actor_id: str
    role: str
    tenant: TenantContext


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_schema: dict[str, Any]
    adapter_id: str
    is_write: bool = False


@dataclass(frozen=True)
class ResourceSpec:
    uri: str
    name: str
    description: str
    mime_type: str = "application/json"


@dataclass(frozen=True)
class PromptSpec:
    name: str
    description: str
    arguments: list[dict[str, Any]]
    template: str


@dataclass(frozen=True)
class AuditEvent:
    event_id: str
    tenant_id: str
    actor_id: str
    role: str
    action: str
    target: str
    outcome: str
    pii_redactions: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: str = ""


@dataclass(frozen=True)
class RoiEvent:
    tenant_id: str
    category: str
    value_usd: float
    llm_cost_usd: float
    hours_saved: float = 0.0
    notes: str = ""
