"""SQLAlchemy ORM models enforcing VoiceGuard AI invariants and auditability."""

import uuid
from datetime import datetime, timezone
from enum import StrEnum

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _uuid() -> str:
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


class CallStatus(StrEnum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    QUARANTINED = "QUARANTINED"


class AuditStatus(StrEnum):
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    QUARANTINED = "QUARANTINED"


class Severity(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class RiskLevel(StrEnum):
    SAFE = "SAFE"
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class ReviewStatus(StrEnum):
    OPEN = "OPEN"
    CONFIRMED = "CONFIRMED"
    DISMISSED = "DISMISSED"


class CallRecord(Base):
    """Persisted call ingestion record with idempotency and lifecycle tracking."""

    __tablename__ = "calls"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    call_id: Mapped[str] = mapped_column(String(128), nullable=False, unique=True, index=True)
    idempotency_key: Mapped[str] = mapped_column(
        String(128), nullable=False, unique=True, index=True
    )
    audit_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    agent_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    customer_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    call_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, index=True
    )
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, index=True
    )
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=CallStatus.PENDING.value, index=True
    )
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_transcript: Mapped[list[dict]] = mapped_column(JSON, nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    utterance_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    utterances: Mapped[list["UtteranceRecord"]] = relationship(
        back_populates="call", cascade="all, delete-orphan", order_by="UtteranceRecord.sequence_index"
    )
    audit: Mapped["AuditRecord | None"] = relationship(
        back_populates="call", cascade="all, delete-orphan", uselist=False
    )

    __table_args__ = (
        Index("ix_calls_agent_status", "agent_id", "status"),
        Index("ix_calls_ingested_status", "ingested_at", "status"),
    )


class UtteranceRecord(Base):
    """Normalized individual speaker turn within a call."""

    __tablename__ = "utterances"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    call_record_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("calls.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sequence_index: Mapped[int] = mapped_column(Integer, nullable=False)
    speaker: Mapped[str] = mapped_column(String(32), nullable=False)
    raw_speaker: Mapped[str] = mapped_column(String(64), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    timestamp: Mapped[str | None] = mapped_column(String(64), nullable=True)
    contains_sensitive_info: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    sensitive_tags: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)

    call: Mapped["CallRecord"] = relationship(back_populates="utterances")

    __table_args__ = (
        UniqueConstraint("call_record_id", "sequence_index", name="uq_utterance_order"),
    )


class AuditRecord(Base):
    """Immutable audit result for a processed call (1:1 enforced at DB level)."""

    __tablename__ = "audits"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    audit_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    call_record_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("calls.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    call_id: Mapped[str] = mapped_column(String(128), nullable=False, unique=True, index=True)
    agent_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    evaluation_status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    overall_risk_level: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    risk_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    violation_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    severity_distribution: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    processing_duration_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    evaluated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, index=True
    )
    evaluation_method: Mapped[str] = mapped_column(String(32), nullable=False)
    llm_provider: Mapped[str] = mapped_column(String(64), nullable=False, default="none")
    llm_model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    policy_version: Mapped[str] = mapped_column(String(64), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    evidence_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_locked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    call: Mapped["CallRecord"] = relationship(back_populates="audit")
    violations: Mapped[list["ViolationRecord"]] = relationship(
        back_populates="audit", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_audits_risk_evaluated", "overall_risk_level", "evaluated_at"),
        Index("ix_audits_agent_risk", "agent_id", "overall_risk_level"),
    )


class ViolationRecord(Base):
    """Detected safety/policy violation with immutable machine evidence and review overlay."""

    __tablename__ = "violations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    violation_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    audit_record_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("audits.id", ondelete="CASCADE"), nullable=False, index=True
    )
    call_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    policy_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    policy_version: Mapped[str] = mapped_column(String(64), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    evidence: Mapped[str] = mapped_column(Text, nullable=False)
    speaker: Mapped[str] = mapped_column(String(32), nullable=False)
    offending_statement: Mapped[str] = mapped_column(Text, nullable=False)
    utterance_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    timestamp: Mapped[str | None] = mapped_column(String(64), nullable=True)
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False)
    detection_source: Mapped[str] = mapped_column(
        String(64), nullable=False, default="deterministic_policy"
    )
    recommended_action: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, index=True
    )

    # Human reviewer overlay (never modifies machine-generated evidence above)
    review_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=ReviewStatus.OPEN.value, index=True
    )
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    audit: Mapped["AuditRecord"] = relationship(back_populates="violations")

    __table_args__ = (
        Index("ix_violations_sev_status", "severity", "review_status"),
    )


class PolicyRecord(Base):
    """Configurable safety policy rule stored in DB."""

    __tablename__ = "policies"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    policy_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    name: Mapped[str] = mapped_column(String(256), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(32), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    is_deterministic_critical: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    speaker_target: Mapped[str] = mapped_column(String(32), nullable=False, default="agent")
    description: Mapped[str] = mapped_column(Text, nullable=False)
    recommended_action: Mapped[str] = mapped_column(Text, nullable=False)
    patterns: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    negation_guards: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    required_disclosure_patterns: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class PolicyVersionHistory(Base):
    """Immutable snapshot of policy bundle versions for Invariant 8 traceability."""

    __tablename__ = "policy_versions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    version_tag: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    policy_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    change_summary: Mapped[str] = mapped_column(Text, nullable=False)
    changed_by: Mapped[str] = mapped_column(String(128), nullable=False, default="system")
    snapshot_json: Mapped[list[dict]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, index=True
    )


class DeadLetterRecord(Base):
    """Persisted record of jobs moved to the dead-letter queue after max retries."""

    __tablename__ = "dead_letter_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    call_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    audit_id: Mapped[str] = mapped_column(String(64), nullable=False)
    stream_message_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    error_message: Mapped[str] = mapped_column(Text, nullable=False)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    payload_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, index=True
    )
