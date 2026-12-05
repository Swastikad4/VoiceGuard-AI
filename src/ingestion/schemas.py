"""Pydantic schemas for call ingestion and validation (Invariant 10)."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator


class TranscriptSegmentInput(BaseModel):
    """Single utterance in a call transcript payload."""

    speaker: str | None = Field(default=None, max_length=64)
    text: str = Field(min_length=1, max_length=20000)
    timestamp: str | None = Field(default=None, max_length=64)
    sequence: int | None = Field(default=None, ge=0)

    @field_validator("text")
    @classmethod
    def text_must_not_be_blank(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("Transcript utterance text must not be empty or whitespace-only")
        return v


class CallIngestRequest(BaseModel):
    """Validated payload for ingesting a voice-agent call transcript."""

    call_id: str | None = Field(default=None, min_length=1, max_length=128)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=128)
    agent_id: str = Field(min_length=1, max_length=128)
    customer_id: str = Field(min_length=1, max_length=128)
    call_timestamp: datetime | None = Field(default=None)
    transcript: list[TranscriptSegmentInput] = Field(min_length=1, max_length=500)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("agent_id", "customer_id")
    @classmethod
    def strip_non_empty(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Identifier must not be blank")
        return cleaned

    @field_validator("transcript")
    @classmethod
    def check_total_transcript_size(
        cls, v: list[TranscriptSegmentInput]
    ) -> list[TranscriptSegmentInput]:
        total_chars = sum(len(seg.text) for seg in v)
        if total_chars > 250_000:
            raise ValueError("Total transcript length exceeds 250,000 character safety limit")
        return v


class CallIngestResponse(BaseModel):
    """Response returned upon accepting or deduplicating an ingested call."""

    call_id: str
    audit_id: str
    idempotency_key: str
    status: str
    duplicate: bool = False
    message: str


class BatchCallIngestRequest(BaseModel):
    """Batch ingestion request for up to 500 calls per request."""

    calls: list[CallIngestRequest] = Field(min_length=1, max_length=500)


class BatchCallIngestResponse(BaseModel):
    """Summary response for batch ingestion."""

    total_submitted: int
    accepted: int
    duplicates: int
    results: list[CallIngestResponse]
