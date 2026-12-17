"""Zero-dependency stdlib ThreadingHTTPServer exposing A2A, MCP, Voice, Metrics, and Console."""

from __future__ import annotations

import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from agentmesh.runtime import AgentMeshRuntime
from agentmesh.server.console_html import CONSOLE_HTML


def render_prometheus_metrics(runtime: AgentMeshRuntime) -> str:
    roi = runtime.roi_adapter.get_summary(runtime.default_tenant.tenant_id)
    fin = runtime.finops.snapshot(runtime.default_tenant.tenant_id)
    lines = [
        "# HELP agentmesh_roi_value_usd Total business value generated across adapters",
        "# TYPE agentmesh_roi_value_usd gauge",
        f'agentmesh_roi_value_usd{{tenant="{roi["tenant_id"]}"}} {roi["total_value_usd"]}',
        "# HELP agentmesh_llm_spend_usd Cumulative FinOps spend in USD",
        "# TYPE agentmesh_llm_spend_usd gauge",
        f'agentmesh_llm_spend_usd{{tenant="{roi["tenant_id"]}"}} {fin["spent_usd"]}',
        "# HELP agentmesh_roi_events_total Total ROI events recorded",
        "# TYPE agentmesh_roi_events_total counter",
        f'agentmesh_roi_events_total{{tenant="{roi["tenant_id"]}"}} {roi["events_recorded"]}',
    ]
    return "\n".join(lines) + "\n"


def create_stdlib_server(
    runtime: AgentMeshRuntime,
    host: str = "127.0.0.1",
    port: int = 8090,
) -> ThreadingHTTPServer:
    """Create a multi-threaded stdlib HTTP server wired to AgentMeshRuntime."""

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send_json(self, status: int, body: dict[str, Any]) -> None:
            raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length > 0 else b"{}"
            parsed = json.loads(raw.decode("utf-8"))
            return parsed if isinstance(parsed, dict) else {}

        def do_GET(self) -> None:  # noqa: N802
            path = self.path.split("?", 1)[0]
            if path == "/":
                raw = CONSOLE_HTML.encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            if path == "/health":
                self._send_json(HTTPStatus.OK, {"status": "ok", "protocol": "A2A+MCP+Voice"})
                return
            if path == "/metrics":
                raw = render_prometheus_metrics(runtime).encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            if path in ("/.well-known/agent-card.json", "/.well-known/agent.json"):
                self._send_json(HTTPStatus.OK, runtime.a2a.get_agent_card())
                return
            if path == "/api/v1/roi/summary":
                summary = runtime.roi_adapter.get_summary(runtime.default_tenant.tenant_id)
                self._send_json(HTTPStatus.OK, summary)
                return
            if path == "/api/v1/audit/recent":
                events = runtime.audit.recent(runtime.default_tenant.tenant_id, limit=20)
                self._send_json(HTTPStatus.OK, {"events": events})
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Not found: {path}"})

        def do_POST(self) -> None:  # noqa: N802
            path = self.path.split("?", 1)[0]
            try:
                body = self._read_json()
            except json.JSONDecodeError:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON body"})
                return

            if path == "/mcp":
                resp = runtime.mcp.handle_request(body)
                self._send_json(HTTPStatus.OK, resp)
                return

            if path == "/a2a/jsonrpc":
                if body.get("method") == "message/stream":
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", "text/event-stream")
                    self.send_header("Cache-Control", "no-cache")
                    self.end_headers()
                    for ev in runtime.a2a.stream_request(body, tenant=runtime.default_tenant):
                        frame = (
                            f"event: {ev['event']}\n"
                            f"data: {json.dumps(ev['data'], ensure_ascii=False)}\n\n"
                        ).encode("utf-8")
                        self.wfile.write(frame)
                    return
                resp = runtime.a2a.handle_request(body, tenant=runtime.default_tenant)
                self._send_json(HTTPStatus.OK, resp)
                return

            if path == "/api/v1/voice/turn":
                session_id = str(body.get("sessionId") or "default-voice")
                transcript = str(body.get("transcript") or "")
                barge = body.get("bargeInAfterChunks")
                barge_int = int(barge) if isinstance(barge, int) else None
                res = runtime.voice.process_turn(
                    session_id=session_id,
                    transcript=transcript,
                    tenant=runtime.default_tenant,
                    barge_in_after_chunks=barge_int,
                )
                self._send_json(HTTPStatus.OK, res)
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Not found: {path}"})

    return ThreadingHTTPServer((host, port), Handler)
