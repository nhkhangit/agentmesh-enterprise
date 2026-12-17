"""Optional FastAPI ASGI & WebSocket E2E tests (executed in CI fastapi-asgi-e2e job)."""

from __future__ import annotations

import importlib.util
import unittest

HAS_FASTAPI = (
    importlib.util.find_spec("fastapi") is not None
    and importlib.util.find_spec("httpx") is not None
)


@unittest.skipUnless(HAS_FASTAPI, "FastAPI/httpx optional server deps not installed locally")
class TestFastApiAsgiAndWebSocket(unittest.TestCase):
    def test_asgi_endpoints_and_websocket_voice_barge_in(self) -> None:
        from fastapi.testclient import TestClient

        from agentmesh.server.fastapi_app import create_fastapi_app

        client = TestClient(create_fastapi_app())

        health = client.get("/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json()["protocol"], "A2A+MCP+Voice-ASGI")

        card = client.get("/.well-known/agent-card.json")
        self.assertEqual(card.status_code, 200)
        self.assertEqual(len(card.json()["skills"]), 4)

        with client.websocket_connect("/ws/voice/ws-sess-1") as ws:
            ws.send_json({"type": "audio_frame", "data": "hello"})
            vad = ws.receive_json()
            self.assertEqual(vad["type"], "vad_state")

            ws.send_json({"type": "end_of_turn", "transcript": "Check order ORD-1001"})
            turn = ws.receive_json()
            self.assertEqual(turn["type"], "voice_turn_result")
            self.assertIn("ORD-1001", turn["reply"])

            ws.send_json({"type": "barge_in"})
            ack = ws.receive_json()
            self.assertEqual(ack["type"], "barge_in_ack")
            self.assertEqual(ack["state"], "LISTENING")


if __name__ == "__main__":
    unittest.main()
