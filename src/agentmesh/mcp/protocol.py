"""MCP JSON-RPC 2.0 protocol handler supporting tools, resources, and prompts."""

from __future__ import annotations

import json
from typing import Any

from agentmesh.adapters.base import AdapterRegistry, ResourceNotFoundError, ToolNotFoundError
from agentmesh.core.models import ActorContext, PromptSpec, TenantContext
from agentmesh.governance.rbac import AccessDeniedError
from agentmesh.governance.resilience import BudgetExceededError, CircuitOpenError

DEFAULT_PROMPTS: dict[str, PromptSpec] = {
    "consult_solution": PromptSpec(
        name="consult_solution",
        description="Consulting & upsell prompt grounded on CRM tier + SLA docs.",
        arguments=[{"name": "company", "required": True}],
        template=(
            "Review account health for {company}, match Enterprise SLA capabilities, "
            "and qualify expansion value if fit."
        ),
    ),
    "research_account": PromptSpec(
        name="research_account",
        description="Internal research synthesis across authorized knowledge docs.",
        arguments=[{"name": "topic", "required": True}],
        template="Synthesize enterprise documentation regarding '{topic}' with exact citations.",
    ),
    "resolve_customer_ticket": PromptSpec(
        name="resolve_customer_ticket",
        description="Customer care resolution workflow using order lookup and SLA playbook.",
        arguments=[{"name": "order_id", "required": True}],
        template=(
            "Check status for order {order_id}, apply SLA playbook, and open ticket if delayed."
        ),
    ),
}


class McpServer:
    """Transport-agnostic MCP server (2025-03-26) backed by AdapterRegistry."""

    PROTOCOL_VERSION = "2025-03-26"

    def __init__(
        self,
        registry: AdapterRegistry,
        prompts: dict[str, PromptSpec] | None = None,
    ) -> None:
        self.registry = registry
        self._prompts = prompts or DEFAULT_PROMPTS

    def handle_request(
        self,
        payload: dict[str, Any],
        actor: ActorContext | None = None,
    ) -> dict[str, Any]:
        req_id = payload.get("id")
        if payload.get("jsonrpc") != "2.0" or req_id is None:
            return self._err(req_id, -32600, "Invalid MCP JSON-RPC 2.0 request (non-null id)")

        method = payload.get("method")
        params = payload.get("params") or {}
        effective_actor = actor or ActorContext(
            actor_id="mcp-client",
            role="admin",
            tenant=TenantContext(tenant_id="default"),
        )

        if method == "initialize":
            return self._ok(
                req_id,
                {
                    "protocolVersion": self.PROTOCOL_VERSION,
                    "serverInfo": {"name": "agentmesh-enterprise-mcp", "version": "1.0.0"},
                    "capabilities": {
                        "tools": {"listChanged": False},
                        "resources": {"subscribe": False},
                        "prompts": {"listChanged": False},
                    },
                },
            )

        if method == "tools/list":
            tools = [
                {
                    "name": t.name,
                    "description": t.description,
                    "inputSchema": t.input_schema,
                }
                for t in self.registry.list_tools()
            ]
            return self._ok(req_id, {"tools": tools})

        if method == "tools/call":
            return self._handle_tool_call(req_id, params, effective_actor)

        if method == "resources/list":
            resources = [
                {
                    "uri": r.uri,
                    "name": r.name,
                    "description": r.description,
                    "mimeType": r.mime_type,
                }
                for r in self.registry.list_resources()
            ]
            return self._ok(req_id, {"resources": resources})

        if method == "resources/read":
            uri = params.get("uri")
            if not isinstance(uri, str) or not uri:
                return self._err(req_id, -32602, "resources/read requires 'uri'")
            try:
                data = self.registry.read_resource(uri, effective_actor)
                return self._ok(
                    req_id,
                    {
                        "contents": [
                            {
                                "uri": uri,
                                "mimeType": "application/json",
                                "text": json.dumps(data, ensure_ascii=False),
                            }
                        ]
                    },
                )
            except ResourceNotFoundError as exc:
                return self._err(req_id, -32602, str(exc))

        if method == "prompts/list":
            prompts = [
                {
                    "name": p.name,
                    "description": p.description,
                    "arguments": p.arguments,
                }
                for p in self._prompts.values()
            ]
            return self._ok(req_id, {"prompts": prompts})

        if method == "prompts/get":
            name = params.get("name")
            args = params.get("arguments") or {}
            spec = self._prompts.get(str(name))
            if spec is None:
                return self._err(req_id, -32602, f"Unknown prompt: {name}")
            rendered = spec.template.format(**args) if isinstance(args, dict) else spec.template
            return self._ok(
                req_id,
                {
                    "description": spec.description,
                    "messages": [{"role": "user", "content": {"type": "text", "text": rendered}}],
                },
            )

        return self._err(req_id, -32601, f"Method not found: {method}")

    def _handle_tool_call(
        self, req_id: Any, params: dict[str, Any], actor: ActorContext
    ) -> dict[str, Any]:
        name = params.get("name")
        arguments = params.get("arguments") or {}
        if not isinstance(name, str) or not isinstance(arguments, dict):
            return self._err(req_id, -32602, "Invalid params for tools/call")

        try:
            output = self.registry.invoke_tool(name, arguments, actor)
            return self._ok(
                req_id,
                {
                    "content": [{"type": "text", "text": json.dumps(output, ensure_ascii=False)}],
                    "isError": False,
                },
            )
        except ToolNotFoundError as exc:
            return self._err(req_id, -32602, str(exc))
        except (
            AccessDeniedError,
            BudgetExceededError,
            CircuitOpenError,
            TimeoutError,
            OSError,
            ValueError,
        ) as exc:
            return self._ok(
                req_id,
                {
                    "content": [{"type": "text", "text": str(exc)}],
                    "isError": True,
                },
            )

    @staticmethod
    def _ok(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    @staticmethod
    def _err(req_id: Any, code: int, message: str) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}
