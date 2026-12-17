"""Role-Based Access Control (RBAC) policy engine for MCP tool invocations."""

from __future__ import annotations

from agentmesh.core.models import ActorContext


class AccessDeniedError(PermissionError):
    """Raised when an actor lacks RBAC permission to invoke an enterprise tool."""


DEFAULT_ROLE_POLICIES: dict[str, frozenset[str]] = {
    "customer_care": frozenset(
        {
            "crm_lookup_customer",
            "crm_check_order",
            "crm_create_ticket",
            "kb_search_research",
            "kb_get_document",
            "roi_record_impact",
        }
    ),
    "research": frozenset(
        {
            "kb_search_research",
            "kb_get_document",
            "crm_lookup_customer",
            "roi_record_impact",
        }
    ),
    "sales": frozenset(
        {
            "crm_lookup_customer",
            "crm_check_order",
            "crm_qualify_lead",
            "kb_search_research",
            "kb_get_document",
            "roi_record_impact",
        }
    ),
    "admin": frozenset({"*"}),
    "supervisor": frozenset({"*"}),
}


class PolicyEngine:
    """Evaluates per-role tool permissions and tenant isolation rules."""

    def __init__(self, policies: dict[str, frozenset[str]] | None = None) -> None:
        self._policies = policies or DEFAULT_ROLE_POLICIES

    def authorize_tool(self, actor: ActorContext, tool_name: str) -> None:
        if not actor.tenant.tenant_id.strip():
            raise AccessDeniedError("Tenant context is required")

        allowed = self._policies.get(actor.role)
        if allowed is None:
            raise AccessDeniedError(f"Unknown role '{actor.role}' cannot call '{tool_name}'")
        if "*" in allowed or tool_name in allowed:
            return
        raise AccessDeniedError(
            f"Role '{actor.role}' is not permitted to invoke tool '{tool_name}'"
        )
