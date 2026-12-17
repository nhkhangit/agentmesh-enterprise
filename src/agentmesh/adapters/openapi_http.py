"""Declarative OpenAPI/REST Enterprise Adapter protected by CircuitBreaker."""

from __future__ import annotations

import json
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from agentmesh.adapters.base import EnterpriseAdapter
from agentmesh.core.models import ActorContext, ResourceSpec, ToolSpec
from agentmesh.governance.resilience import CircuitBreaker

HttpTransport = Callable[[str, str, dict[str, Any]], dict[str, Any]]


@dataclass(frozen=True)
class EndpointBinding:
    tool_name: str
    method: str
    path: str
    description: str
    input_schema: dict[str, Any]
    is_write: bool = False


def default_urllib_transport(base_url: str) -> HttpTransport:
    """Standard-library HTTP transport for live REST/ERP endpoints."""

    def _call(method: str, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        url = base_url.rstrip("/") + "/" + path.lstrip("/")
        data = json.dumps(payload).encode("utf-8") if method.upper() != "GET" else None
        req = urllib.request.Request(
            url,
            data=data,
            method=method.upper(),
            headers={"Content-Type": "application/json", "Accept": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            return json.loads(resp.read().decode("utf-8"))

    return _call


class OpenApiHttpAdapter(EnterpriseAdapter):
    """Connects external REST/ERP APIs via declarative EndpointBinding + CircuitBreaker."""

    def __init__(
        self,
        adapter_id: str,
        base_url: str,
        bindings: list[EndpointBinding],
        transport: HttpTransport | None = None,
        circuit_breaker: CircuitBreaker | None = None,
    ) -> None:
        self.adapter_id = adapter_id
        self.domain = "external_openapi"
        self.base_url = base_url
        self._bindings = {b.tool_name: b for b in bindings}
        self._transport = transport or default_urllib_transport(base_url)
        self.circuit_breaker = circuit_breaker or CircuitBreaker(
            failure_threshold=2, recovery_timeout_sec=30.0
        )

    def list_tools(self) -> list[ToolSpec]:
        return [
            ToolSpec(
                name=b.tool_name,
                description=b.description,
                input_schema=b.input_schema,
                adapter_id=self.adapter_id,
                is_write=b.is_write,
            )
            for b in self._bindings.values()
        ]

    def list_resources(self) -> list[ResourceSpec]:
        return [
            ResourceSpec(
                uri=f"enterprise://openapi/{self.adapter_id}/spec",
                name=f"OpenAPI Bindings ({self.adapter_id})",
                description="Registered external REST endpoints and circuit breaker state.",
            )
        ]

    def read_resource(self, uri: str, actor: ActorContext) -> dict[str, Any]:
        return {
            "uri": uri,
            "base_url": self.base_url,
            "circuit_state": self.circuit_breaker.state,
            "endpoints": [
                {"tool_name": b.tool_name, "method": b.method, "path": b.path}
                for b in self._bindings.values()
            ],
        }

    def invoke_tool(
        self, tool_name: str, arguments: dict[str, Any], actor: ActorContext
    ) -> dict[str, Any]:
        binding = self._bindings.get(tool_name)
        if binding is None:
            raise ValueError(f"Unknown OpenAPI tool: {tool_name}")

        self.circuit_breaker.before_call()
        try:
            response = self._transport(binding.method, binding.path, arguments)
            self.circuit_breaker.record_success()
            return {"status": "ok", "endpoint": binding.path, "data": response}
        except Exception:
            self.circuit_breaker.record_failure()
            raise
