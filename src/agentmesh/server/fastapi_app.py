"""Production FastAPI + WebSocket ASGI adapter wrapping AgentMeshRuntime."""

from __future__ import annotations

import json
import os
from collections.abc import Iterator
from typing import Any

from agentmesh.runtime import AgentMeshRuntime
from agentmesh.server.console_html import CONSOLE_HTML
from agentmesh.server.stdlib_server import render_prometheus_metrics


def create_fastapi_app(runtime: AgentMeshRuntime | None = None) -> Any:
    try:
        from fastapi import FastAPI, WebSocket, WebSocketDisconnect
        from fastapi.responses import (
            HTMLResponse,
            JSONResponse,
            PlainTextResponse,
            StreamingResponse,
        )
    except ImportError as exc:
        raise RuntimeError(
            "Install optional server dependencies with `pip install .[server]`."
        ) from exc

    rt = runtime or AgentMeshRuntime.create(db_path=os.getenv("AGENTMESH_DB", ":memory:"))
    app = FastAPI(title="AgentMesh Enterprise", version="1.0.0")

    @app.get("/", response_class=HTMLResponse)
    def console() -> str:
        return CONSOLE_HTML

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "protocol": "A2A+MCP+Voice-ASGI"}

    @app.get("/metrics", response_class=PlainTextResponse)
    def metrics() -> str:
        return render_prometheus_metrics(rt)

    @app.get("/.well-known/agent-card.json")
    @app.get("/.well-known/agent.json")
    def agent_card() -> dict[str, Any]:
        return rt.a2a.get_agent_card()

    @app.post("/mcp")
    def mcp_endpoint(payload: dict[str, Any]) -> dict[str, Any]:
        return rt.mcp.handle_request(payload)

    @app.post("/a2a/jsonrpc")
    def a2a_endpoint(payload: dict[str, Any]) -> Any:
        if payload.get("method") == "message/stream":
            def _gen() -> Iterator[str]:
                for ev in rt.a2a.stream_request(payload, tenant=rt.default_tenant):
                    yield f"event: {ev['event']}\ndata: {json.dumps(ev['data'])}\n\n"

            return StreamingResponse(_gen(), media_type="text/event-stream")
        return JSONResponse(rt.a2a.handle_request(payload, tenant=rt.default_tenant))

    @app.post("/api/v1/voice/turn")
    def voice_turn(payload: dict[str, Any]) -> dict[str, Any]:
        session_id = str(payload.get("sessionId") or "asgi-voice")
        transcript = str(payload.get("transcript") or "")
        barge = payload.get("bargeInAfterChunks")
        return rt.voice.process_turn(
            session_id=session_id,
            transcript=transcript,
            tenant=rt.default_tenant,
            barge_in_after_chunks=int(barge) if isinstance(barge, int) else None,
        )

    @app.get("/api/v1/roi/summary")
    def roi_summary() -> dict[str, Any]:
        return rt.roi_adapter.get_summary(rt.default_tenant.tenant_id)

    @app.get("/api/v1/audit/recent")
    def audit_recent() -> dict[str, Any]:
        return {"events": rt.audit.recent(rt.default_tenant.tenant_id, limit=20)}

    @app.websocket("/ws/voice/{session_id}")
    async def voice_ws(websocket: WebSocket, session_id: str) -> None:
        await websocket.accept()
        try:
            while True:
                msg = await websocket.receive_json()
                action = msg.get("type")
                if action == "barge_in":
                    await websocket.send_json(
                        {"type": "barge_in_ack", **rt.voice.trigger_barge_in(session_id)}
                    )
                elif action == "audio_frame":
                    raw = str(msg.get("data", "")).encode("utf-8")
                    await websocket.send_json(
                        {"type": "vad_state", **rt.voice.ingest_audio_frame(session_id, raw)}
                    )
                elif action == "end_of_turn":
                    res = rt.voice.process_turn(
                        session_id=session_id,
                        transcript=str(msg.get("transcript", "")),
                        tenant=rt.default_tenant,
                    )
                    await websocket.send_json({"type": "voice_turn_result", **res})
                else:
                    await websocket.send_json(
                        {"type": "error", "detail": f"Unknown type: {action}"}
                    )
        except WebSocketDisconnect:
            return

    return app
