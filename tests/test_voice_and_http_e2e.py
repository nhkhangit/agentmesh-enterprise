"""Tests for full-duplex Voice AI Gateway (VAD, Barge-In) and live stdlib HTTP E2E."""

from __future__ import annotations

import json
import threading
import unittest
import urllib.request

from agentmesh.runtime import AgentMeshRuntime
from agentmesh.server.stdlib_server import create_stdlib_server


class TestVoiceAndHttpE2E(unittest.TestCase):
    def setUp(self) -> None:
        self.runtime = AgentMeshRuntime.create()
        self.server = create_stdlib_server(self.runtime, host="127.0.0.1", port=0)
        self.port = self.server.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def _get(self, path: str) -> tuple[int, str]:
        with urllib.request.urlopen(f"{self.base_url}{path}", timeout=5) as resp:
            return resp.status, resp.read().decode("utf-8")

    def _post_json(self, path: str, body: dict[str, object]) -> tuple[int, dict[str, object]]:
        data = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}{path}",
            data=data,
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    def test_voice_vad_end_of_turn_and_barge_in_interruption(self) -> None:
        # 1. Active speech frame followed by silence frames triggers VAD end-of-turn
        speech = self.runtime.voice.ingest_audio_frame("s-vad", b"\xff\x00\xff\x00")
        self.assertFalse(speech["endOfTurnDetected"])
        self.runtime.voice.ingest_audio_frame("s-vad", b"\x80\x80\x80\x80")
        sil2 = self.runtime.voice.ingest_audio_frame("s-vad", b"\x80\x80\x80\x80")
        self.assertTrue(sil2["endOfTurnDetected"])

        # 2. Normal turn completes TTS cleanly and returns to IDLE
        normal = self.runtime.voice.process_turn(
            "s-vad",
            transcript="Check order ORD-1001",
            tenant=self.runtime.default_tenant,
        )
        self.assertEqual(normal["state"], "IDLE")
        self.assertFalse(normal["metrics"]["interrupted"])
        self.assertGreater(normal["metrics"]["audioChunksEmitted"], 1)

        # 3. Barge-In interrupts TTS playback after 1 chunk and resets state to LISTENING
        barge = self.runtime.voice.process_turn(
            "s-vad",
            transcript="Recommend an Enterprise upgrade plan",
            tenant=self.runtime.default_tenant,
            barge_in_after_chunks=1,
        )
        self.assertTrue(barge["metrics"]["interrupted"])
        self.assertEqual(barge["metrics"]["audioChunksEmitted"], 1)
        self.assertEqual(barge["state"], "LISTENING")

    def test_live_http_endpoints_console_a2a_mcp_voice_and_metrics(self) -> None:
        code_html, html = self._get("/")
        self.assertEqual(code_html, 200)
        self.assertIn("AgentMesh Enterprise", html)

        code_card, raw_card = self._get("/.well-known/agent-card.json")
        self.assertEqual(code_card, 200)
        card = json.loads(raw_card)
        self.assertEqual(card["supportedInterfaces"][0]["protocolVersion"], "1.0")

        code_mcp, mcp_res = self._post_json(
            "/mcp",
            {"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        )
        self.assertEqual(code_mcp, 200)
        self.assertGreaterEqual(len(mcp_res["result"]["tools"]), 7)

        code_a2a, a2a_res = self._post_json(
            "/a2a/jsonrpc",
            {
                "jsonrpc": "2.0",
                "id": "e2e-1",
                "method": "message/send",
                "params": {
                    "message": {
                        "messageId": "msg-http-e2e",
                        "role": "ROLE_USER",
                        "parts": [
                            {
                                "text": (
                                    "Check order ORD-1001, research SLA, "
                                    "and qualify Enterprise upgrade."
                                )
                            }
                        ],
                    }
                },
            },
        )
        self.assertEqual(code_a2a, 200)
        self.assertEqual(a2a_res["result"]["status"]["state"], "TASK_STATE_COMPLETED")

        code_voice, voice_res = self._post_json(
            "/api/v1/voice/turn",
            {"sessionId": "http-voice", "transcript": "Check order ORD-1001"},
        )
        self.assertEqual(code_voice, 200)
        self.assertIn("ORD-1001", voice_res["reply"])

        _, raw_roi = self._get("/api/v1/roi/summary")
        roi = json.loads(raw_roi)
        self.assertGreater(roi["total_value_usd"], 0.0)

        _, metrics = self._get("/metrics")
        self.assertIn("agentmesh_roi_value_usd", metrics)


if __name__ == "__main__":
    unittest.main()
