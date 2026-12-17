"""A2A v1.0 JSON-RPC 2.0 server supporting discovery, message/send, stream, get, cancel."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Any

from agentmesh.a2a.agents import SupervisorOrchestratorAgent
from agentmesh.a2a.models import (
    A2AMessage,
    A2ATask,
    AgentCapabilities,
    AgentCard,
    AgentInterface,
    MessagePart,
)
from agentmesh.a2a.task_store import A2ATaskStore
from agentmesh.core.models import TenantContext


class A2AServer:
    """Handles A2A v1.0 AgentCard discovery and JSON-RPC 2.0 task lifecycle."""

    def __init__(
        self,
        supervisor: SupervisorOrchestratorAgent,
        task_store: A2ATaskStore,
        public_base_url: str = "http://127.0.0.1:8090",
    ) -> None:
        self.supervisor = supervisor
        self.task_store = task_store
        self.public_base_url = public_base_url.rstrip("/")

    def get_agent_card(self) -> dict[str, Any]:
        card = AgentCard(
            name="AgentMesh Enterprise Orchestrator",
            description=(
                "Unified A2A v1.0 multi-agent coordinator integrating Customer Care, "
                "Deep Research, Consulting/Sales, Voice AI, and Enterprise MCP Systems."
            ),
            version="1.0.0",
            supported_interfaces=[
                AgentInterface(
                    url=f"{self.public_base_url}/a2a/jsonrpc",
                    protocol_binding="JSONRPC",
                    protocol_version="1.0",
                )
            ],
            capabilities=AgentCapabilities(streaming=True, push_notifications=False),
            skills=self.supervisor.all_skills(),
        )
        return card.to_dict()

    def handle_request(
        self,
        payload: dict[str, Any],
        tenant: TenantContext | None = None,
    ) -> dict[str, Any]:
        req_id = payload.get("id")
        if payload.get("jsonrpc") != "2.0" or req_id is None:
            return self._err(req_id, -32600, "Invalid A2A JSON-RPC 2.0 request")

        method = payload.get("method")
        params = payload.get("params") or {}
        eff_tenant = tenant or TenantContext(tenant_id="default")

        if method == "message/send":
            return self._handle_message_send(req_id, params, eff_tenant)

        if method == "tasks/get":
            task_id = params.get("taskId")
            if not isinstance(task_id, str) or not task_id:
                return self._err(req_id, -32602, "tasks/get requires taskId")
            task = self.task_store.get(task_id)
            if task is None:
                return self._err(req_id, -32001, f"Task not found: {task_id}")
            return self._ok(req_id, task.to_dict())

        if method == "tasks/cancel":
            task_id = params.get("taskId")
            if not isinstance(task_id, str) or not task_id:
                return self._err(req_id, -32602, "tasks/cancel requires taskId")
            task = self.task_store.cancel(task_id)
            if task is None:
                return self._err(req_id, -32001, f"Task not found: {task_id}")
            return self._ok(req_id, task.to_dict())

        return self._err(req_id, -32601, f"Method not found: {method}")

    def stream_request(
        self,
        payload: dict[str, Any],
        tenant: TenantContext | None = None,
    ) -> Iterator[dict[str, Any]]:
        """Yields incremental SSE-compatible status & artifact events for message/stream."""
        req_id = payload.get("id")
        params = payload.get("params") or {}
        msg = params.get("message") or {}
        context_id = str(msg.get("contextId") or f"ctx-{uuid.uuid4().hex[:8]}")

        yield {
            "event": "status",
            "data": {"contextId": context_id, "state": "TASK_STATE_WORKING"},
        }
        send_resp = self.handle_request(
            {"jsonrpc": "2.0", "id": req_id, "method": "message/send", "params": params},
            tenant=tenant,
        )
        if "error" in send_resp:
            yield {"event": "error", "data": send_resp["error"]}
            return
        result = send_resp["result"]
        for hop in result.get("metadata", {}).get("delegationTrace", []):
            yield {"event": "delegation", "data": hop}
        yield {"event": "completed", "data": result}

    def _handle_message_send(
        self, req_id: Any, params: dict[str, Any], tenant: TenantContext
    ) -> dict[str, Any]:
        raw_msg = params.get("message")
        if not isinstance(raw_msg, dict):
            return self._err(req_id, -32602, "message/send requires params.message")

        message_id = str(raw_msg.get("messageId") or f"msg-{uuid.uuid4().hex[:10]}")
        existing = self.task_store.find_by_message_id(message_id)
        if existing is not None:
            return self._ok(req_id, existing.to_dict())

        context_id = str(raw_msg.get("contextId") or f"ctx-{uuid.uuid4().hex[:8]}")
        raw_parts = raw_msg.get("parts") or []
        parts = [
            MessagePart(text=str(p["text"]))
            for p in raw_parts
            if isinstance(p, dict) and isinstance(p.get("text"), str)
        ]
        if not parts:
            return self._err(req_id, -32602, "params.message.parts must include text")

        user_msg = A2AMessage(
            message_id=message_id,
            role=str(raw_msg.get("role") or "ROLE_USER"),
            parts=parts,
            context_id=context_id,
        )
        reply_text, hops, tools_used = self.supervisor.execute_turn(
            user_msg.text_content(), tenant
        )
        agent_msg = A2AMessage(
            message_id=f"msg-{uuid.uuid4().hex[:10]}",
            role="ROLE_AGENT",
            parts=[MessagePart(text=reply_text)],
            context_id=context_id,
        )
        task = A2ATask(
            task_id=f"task-{uuid.uuid4().hex[:10]}",
            context_id=context_id,
            state="TASK_STATE_COMPLETED",
            history=[user_msg, agent_msg],
            delegation_trace=hops,
            mcp_tools_used=tools_used,
        )
        self.task_store.save(task, trigger_message_id=message_id)
        return self._ok(req_id, task.to_dict())

    @staticmethod
    def _ok(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    @staticmethod
    def _err(req_id: Any, code: int, message: str) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}
