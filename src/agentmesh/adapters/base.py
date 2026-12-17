"""Pluggable Enterprise Adapter SDK and governance-enforced AdapterRegistry."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from agentmesh.core.models import ActorContext, ResourceSpec, ToolSpec
from agentmesh.governance.audit import AuditStore
from agentmesh.governance.pii import PiiGuardrail
from agentmesh.governance.rbac import PolicyEngine
from agentmesh.governance.resilience import FinOpsBudgetTracker


class ToolNotFoundError(LookupError):
    """Raised when an unknown MCP tool is invoked."""


class ResourceNotFoundError(LookupError):
    """Raised when an unknown MCP resource URI is requested."""


class EnterpriseAdapter(ABC):
    """Contract implemented by any CRM, ERP, Knowledge Base, or REST connector."""

    adapter_id: str
    domain: str

    @abstractmethod
    def list_tools(self) -> list[ToolSpec]:
        """Return MCP tool specifications exposed by this adapter."""

    @abstractmethod
    def invoke_tool(
        self, tool_name: str, arguments: dict[str, Any], actor: ActorContext
    ) -> dict[str, Any]:
        """Execute a tool for the given actor and return JSON-serializable output."""

    @abstractmethod
    def list_resources(self) -> list[ResourceSpec]:
        """Return read-only MCP resources exposed by this adapter."""

    @abstractmethod
    def read_resource(self, uri: str, actor: ActorContext) -> dict[str, Any]:
        """Read a resource URI for the given actor."""


class AdapterRegistry:
    """Central registry enforcing RBAC, FinOps budgets, PII redaction, and audit logging."""

    def __init__(
        self,
        policy: PolicyEngine,
        pii: PiiGuardrail,
        finops: FinOpsBudgetTracker,
        audit: AuditStore,
    ) -> None:
        self.policy = policy
        self.pii = pii
        self.finops = finops
        self.audit = audit
        self._adapters: dict[str, EnterpriseAdapter] = {}
        self._tool_map: dict[str, tuple[ToolSpec, EnterpriseAdapter]] = {}
        self._resource_map: dict[str, tuple[ResourceSpec, EnterpriseAdapter]] = {}

    def register(self, adapter: EnterpriseAdapter) -> None:
        self._adapters[adapter.adapter_id] = adapter
        for tool in adapter.list_tools():
            self._tool_map[tool.name] = (tool, adapter)
        for res in adapter.list_resources():
            self._resource_map[res.uri] = (res, adapter)

    def list_tools(self) -> list[ToolSpec]:
        return [self._tool_map[name][0] for name in sorted(self._tool_map)]

    def list_resources(self) -> list[ResourceSpec]:
        return [self._resource_map[uri][0] for uri in sorted(self._resource_map)]

    def invoke_tool(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        actor: ActorContext,
        estimated_cost_usd: float = 0.002,
        estimated_tokens: int = 120,
    ) -> dict[str, Any]:
        pair = self._tool_map.get(tool_name)
        if pair is None:
            raise ToolNotFoundError(f"Unknown enterprise tool: {tool_name}")
        _, adapter = pair

        try:
            self.policy.authorize_tool(actor, tool_name)
            self.finops.check_and_record(
                tenant_id=actor.tenant.tenant_id,
                daily_budget_usd=actor.tenant.daily_budget_usd,
                estimated_cost_usd=estimated_cost_usd,
                tokens=estimated_tokens,
            )
            clean_args, arg_redactions = self.pii.redact_obj(arguments)
            raw_result = adapter.invoke_tool(tool_name, clean_args, actor)
            clean_result, out_redactions = self.pii.redact_obj(raw_result)
            total_redactions = arg_redactions + out_redactions
            self.audit.record(
                tenant_id=actor.tenant.tenant_id,
                actor_id=actor.actor_id,
                role=actor.role,
                action="tools/call",
                target=tool_name,
                outcome="OK",
                pii_redactions=total_redactions,
                metadata={"adapter_id": adapter.adapter_id},
            )
            return dict(clean_result)
        except Exception as exc:
            self.audit.record(
                tenant_id=actor.tenant.tenant_id,
                actor_id=actor.actor_id,
                role=actor.role,
                action="tools/call",
                target=tool_name,
                outcome=f"DENIED_OR_ERROR:{type(exc).__name__}",
                metadata={"adapter_id": adapter.adapter_id, "detail": str(exc)},
            )
            raise

    def read_resource(self, uri: str, actor: ActorContext) -> dict[str, Any]:
        pair = self._resource_map.get(uri)
        if pair is None:
            raise ResourceNotFoundError(f"Unknown resource URI: {uri}")
        _, adapter = pair
        raw = adapter.read_resource(uri, actor)
        clean, redactions = self.pii.redact_obj(raw)
        self.audit.record(
            tenant_id=actor.tenant.tenant_id,
            actor_id=actor.actor_id,
            role=actor.role,
            action="resources/read",
            target=uri,
            outcome="OK",
            pii_redactions=redactions,
            metadata={"adapter_id": adapter.adapter_id},
        )
        return dict(clean)
