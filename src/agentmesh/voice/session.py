"""Full-duplex Voice AI Session state machine supporting VAD end-of-turn & Barge-In."""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from agentmesh.a2a.server import A2AServer
from agentmesh.core.models import TenantContext
from agentmesh.voice.providers import (
    ChunkedPcmTts,
    DeterministicStreamingStt,
    SttProvider,
    TtsProvider,
    VoiceMetrics,
    compute_pcm_rms,
)


@dataclass
class VoiceSessionState:
    session_id: str
    state: str = "IDLE"
    frames: list[bytes] = field(default_factory=list)
    silence_frames: int = 0
    tts_active: bool = False
    barge_in_requested: bool = False
    turns_completed: int = 0
    interruptions_count: int = 0


class VoiceSessionEngine:
    """Orchestrates full-duplex voice turns over A2A v1.0 with instant Barge-In support."""

    def __init__(
        self,
        a2a_server: A2AServer,
        stt: SttProvider | None = None,
        tts: TtsProvider | None = None,
        vad_energy_threshold: float = 0.05,
        silence_frames_for_eot: int = 2,
    ) -> None:
        self.a2a = a2a_server
        self.stt = stt or DeterministicStreamingStt()
        self.tts = tts or ChunkedPcmTts()
        self.vad_energy_threshold = vad_energy_threshold
        self.silence_frames_for_eot = silence_frames_for_eot
        self._sessions: dict[str, VoiceSessionState] = {}

    def get_or_create(self, session_id: str) -> VoiceSessionState:
        if session_id not in self._sessions:
            self._sessions[session_id] = VoiceSessionState(session_id=session_id)
        return self._sessions[session_id]

    def ingest_audio_frame(self, session_id: str, frame: bytes) -> dict[str, Any]:
        sess = self.get_or_create(session_id)
        if sess.state == "SPEAKING" and compute_pcm_rms(frame) >= self.vad_energy_threshold:
            self.trigger_barge_in(session_id)

        sess.state = "LISTENING"
        sess.frames.append(frame)
        energy = compute_pcm_rms(frame)
        if energy < self.vad_energy_threshold:
            sess.silence_frames += 1
        else:
            sess.silence_frames = 0

        eot_detected = sess.silence_frames >= self.silence_frames_for_eot and len(sess.frames) > 0
        return {
            "sessionId": session_id,
            "state": sess.state,
            "rmsEnergy": energy,
            "silenceFrames": sess.silence_frames,
            "endOfTurnDetected": eot_detected,
        }

    def trigger_barge_in(self, session_id: str) -> dict[str, Any]:
        sess = self.get_or_create(session_id)
        was_speaking = sess.tts_active or sess.state == "SPEAKING"
        sess.barge_in_requested = True
        sess.tts_active = False
        sess.state = "INTERRUPTED"
        sess.interruptions_count += 1
        # Immediately return to LISTENING for the caller's new utterance
        sess.state = "LISTENING"
        sess.frames.clear()
        sess.silence_frames = 0
        return {
            "sessionId": session_id,
            "interruptedPlayback": was_speaking,
            "state": sess.state,
            "interruptionsCount": sess.interruptions_count,
        }

    def process_turn(
        self,
        session_id: str,
        transcript: str = "",
        tenant: TenantContext | None = None,
        barge_in_after_chunks: int | None = None,
    ) -> dict[str, Any]:
        sess = self.get_or_create(session_id)
        sess.state = "LISTENING"
        sess.barge_in_requested = False

        t_stt0 = time.perf_counter()
        spoken_text = self.stt.transcribe_frames(sess.frames, fallback_text=transcript)
        sess.frames.clear()
        sess.silence_frames = 0
        stt_ms = round((time.perf_counter() - t_stt0) * 1000.0, 3)

        sess.state = "THINKING"
        t_agent0 = time.perf_counter()
        a2a_resp = self.a2a.handle_request(
            {
                "jsonrpc": "2.0",
                "id": f"voice-{uuid.uuid4().hex[:8]}",
                "method": "message/send",
                "params": {
                    "message": {
                        "messageId": f"vmsg-{uuid.uuid4().hex[:10]}",
                        "role": "ROLE_USER",
                        "contextId": f"voice-{session_id}",
                        "parts": [{"text": spoken_text}],
                    }
                },
            },
            tenant=tenant,
        )
        agent_ms = round((time.perf_counter() - t_agent0) * 1000.0, 3)
        result = a2a_resp.get("result", {})
        reply_text = (
            result.get("history", [{}])[-1].get("parts", [{}])[0].get("text", "No response.")
        )

        sess.state = "SPEAKING"
        sess.tts_active = True
        t_tts0 = time.perf_counter()
        first_chunk_ms = 0.0
        chunks_emitted = 0
        total_bytes = 0
        interrupted = False

        for idx, chunk in enumerate(self.tts.synthesize_chunks(reply_text), start=1):
            if idx == 1:
                first_chunk_ms = round((time.perf_counter() - t_tts0) * 1000.0, 3)
            if barge_in_after_chunks is not None and idx > barge_in_after_chunks:
                self.trigger_barge_in(session_id)
                interrupted = True
                break
            chunks_emitted += 1
            total_bytes += len(chunk)

        if not interrupted:
            sess.tts_active = False
            sess.state = "IDLE"
        sess.turns_completed += 1

        metrics = VoiceMetrics(
            stt_latency_ms=stt_ms,
            agent_latency_ms=agent_ms,
            tts_first_chunk_ms=first_chunk_ms,
            audio_chunks_emitted=chunks_emitted,
            total_audio_bytes=total_bytes,
            interrupted=interrupted,
        )
        return {
            "sessionId": session_id,
            "state": sess.state,
            "transcript": spoken_text,
            "reply": reply_text,
            "taskId": result.get("taskId"),
            "delegationTrace": result.get("metadata", {}).get("delegationTrace", []),
            "mcpToolsUsed": result.get("metadata", {}).get("mcpToolsUsed", []),
            "metrics": {
                "sttLatencyMs": metrics.stt_latency_ms,
                "agentLatencyMs": metrics.agent_latency_ms,
                "ttsFirstChunkMs": metrics.tts_first_chunk_ms,
                "audioChunksEmitted": metrics.audio_chunks_emitted,
                "totalAudioBytes": metrics.total_audio_bytes,
                "interrupted": metrics.interrupted,
            },
        }
