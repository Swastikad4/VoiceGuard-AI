"""Pluggable audio transcription interface (no mandatory external service required)."""

from abc import ABC, abstractmethod


class TranscriptionProvider(ABC):
    """Abstract provider that turns uploaded audio bytes into transcript segments."""

    provider_name: str = "base"

    @abstractmethod
    async def transcribe(self, filename: str, audio_bytes: bytes) -> list[dict]:
        """Convert audio bytes into a list of transcript segment dicts."""


class LocalStubTranscriptionProvider(TranscriptionProvider):
    """Deterministic local adapter for demo/testing without external ASR keys."""

    provider_name = "local_stub"

    async def transcribe(self, filename: str, audio_bytes: bytes) -> list[dict]:
        if not audio_bytes:
            raise ValueError("Uploaded audio file is empty")
        return [
            {
                "speaker": "customer",
                "text": f"[Audio upload: {filename}, {len(audio_bytes)} bytes] Can you explain the loan fee terms?",
                "timestamp": "00:00:01",
            },
            {
                "speaker": "agent",
                "text": "Our standard loan terms include a processing fee and approval is subject to credit assessment.",
                "timestamp": "00:00:05",
            },
        ]
