"""Pluggable STT and TTS provider contracts + zero-key deterministic reference adapters."""

from __future__ import annotations

import math
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Protocol


class SttProvider(Protocol):
    def transcribe_frames(self, frames: list[bytes], fallback_text: str = "") -> str: ...


class TtsProvider(Protocol):
    def synthesize_chunks(self, text: str, chunk_size: int = 48) -> Iterator[bytes]: ...


@dataclass(frozen=True)
class VoiceMetrics:
    stt_latency_ms: float
    agent_latency_ms: float
    tts_first_chunk_ms: float
    audio_chunks_emitted: int
    total_audio_bytes: int
    interrupted: bool


class DeterministicStreamingStt:
    """Offline-safe streaming STT port (swap with Whisper / Deepgram / Transcribe)."""

    def transcribe_frames(self, frames: list[bytes], fallback_text: str = "") -> str:
        if fallback_text.strip():
            return fallback_text.strip()
        decoded = b"".join(frames).decode("utf-8", errors="ignore").strip()
        return decoded or "Check order ORD-1001 status"


class ChunkedPcmTts:
    """Streaming TTS chunk generator (swap with ElevenLabs / Polly / Piper)."""

    def synthesize_chunks(self, text: str, chunk_size: int = 48) -> Iterator[bytes]:
        raw = text.encode("utf-8")
        if not raw:
            return
        for i in range(0, len(raw), chunk_size):
            yield raw[i : i + chunk_size]


def compute_pcm_rms(frame: bytes) -> float:
    """Compute normalized RMS energy (0.0..1.0) for simple Voice Activity Detection (VAD)."""
    if not frame:
        return 0.0
    total_sq = sum((b - 128) * (b - 128) for b in frame)
    rms = math.sqrt(total_sq / len(frame)) / 128.0
    return round(min(1.0, rms), 4)
