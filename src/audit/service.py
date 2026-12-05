"""Audit and Reporting Engine: atomic persistence, idempotent locking, exports, and human review."""

import csv
import io
import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import Select, and_, desc, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.database.models import (
    AuditRecord,
    AuditStatus,
    CallRecord,
    CallStatus,
    DeadLetterRecord,
    ReviewStatus,
    ViolationRecord,
)
from src.evaluation.orchestrator import EvaluationResult
from src.monitoring.logger import get_logger

logger = get_logger("audit.service")


class AuditService:
    """Manages immutable audit records, violation reviews, filtering, and exports."""

    @staticmethod
    async def persist_evaluation(
        session: AsyncSession,
        call: CallRecord,
        result: EvaluationResult,
        terminal_status: str = AuditStatus.COMPLETED.value,
    ) -> tuple[AuditRecord, bool]:
        """Persist an evaluation result atomically while enforcing Invariants 7 & 9.

        Returns (audit_record, created_new). If an existing locked audit already exists
        for this call, it is returned untouched without overwriting.
        """
        existing_stmt = (
            select(AuditRecord)
            .options(selectinload(AuditRecord.violations))
            .where(AuditRecord.call_record_id == call.id)
        )
        existing = (await session.execute(existing_stmt)).scalar_one_or_none()
        if existing is not None:
            if existing.is_locked or existing.evaluation_status == AuditStatus.COMPLETED.value:
                logger.info(
                    "Audit already locked for call %s; skipping duplicate overwrite (Invariant 7)",
                    call.call_id,
                )
                return existing, False

        audit = AuditRecord(
            audit_id=call.audit_id,
            call_record_id=call.id,
            call_id=call.call_id,
            agent_id=call.agent_id,
            evaluation_status=terminal_status,
            overall_risk_level=result.assessment.overall_risk_level,
            risk_score=result.assessment.risk_score,
            violation_count=result.assessment.violation_count,
            severity_distribution=result.assessment.severity_distribution,
            processing_duration_ms=result.processing_duration_ms,
            evaluated_at=datetime.now(timezone.utc),
            evaluation_method=result.evaluation_method,
            llm_provider=result.llm_provider,
            llm_model=result.llm_model,
            policy_version=result.policy_version,
            summary=result.summary,
            evidence_json=result.evidence_metadata,
            failure_reason=None,
            is_locked=(terminal_status == AuditStatus.COMPLETED.value),
        )
        session.add(audit)
        await session.flush()

        for finding in result.assessment.findings:
            session.add(
                ViolationRecord(
                    violation_id=finding.violation_id,
                    audit_record_id=audit.id,
                    call_id=call.call_id,
                    policy_id=finding.policy_id,
                    policy_version=finding.policy_version,
                    category=finding.category,
                    severity=finding.severity,
                    description=finding.description,
                    evidence=finding.evidence,
                    speaker=finding.speaker,
                    offending_statement=finding.offending_statement,
                    utterance_index=finding.utterance_index,
                    timestamp=finding.timestamp,
                    confidence_score=finding.confidence_score,
                    detection_source=finding.detection_source,
                    recommended_action=finding.recommended_action,
                    review_status=ReviewStatus.OPEN.value,
                )
            )

        call.status = (
            CallStatus.QUARANTINED.value
            if terminal_status == AuditStatus.QUARANTINED.value
            else CallStatus.COMPLETED.value
        )
        call.last_error = None

        try:
            await session.commit()
        except IntegrityError:
            # Concurrent worker race caught by DB unique constraint on call_record_id (Invariant 9)
            await session.rollback()
            winner = (await session.execute(existing_stmt)).scalar_one()
            logger.info(
                "Concurrent audit race resolved via unique constraint for call %s (Invariant 9)",
                call.call_id,
            )
            return winner, False

        reloaded = (await session.execute(existing_stmt)).scalar_one()
        return reloaded, True

    @staticmethod
    async def persist_failure(
        session: AsyncSession,
        call: CallRecord,
        error_message: str,
        retry_count: int,
        policy_version: str,
        evaluation_method: str,
        stream_message_id: str | None = None,
    ) -> AuditRecord:
        """Record terminal FAILED audit and dead-letter entry (Invariants 1 & 6)."""
        existing_stmt = select(AuditRecord).where(AuditRecord.call_record_id == call.id)
        existing = (await session.execute(existing_stmt)).scalar_one_or_none()
        if existing is not None and existing.is_locked:
            return existing

        call.status = CallStatus.FAILED.value
        call.retry_count = retry_count
        call.last_error = error_message[:2000]

        if existing is None:
            audit = AuditRecord(
                audit_id=call.audit_id,
                call_record_id=call.id,
                call_id=call.call_id,
                agent_id=call.agent_id,
                evaluation_status=AuditStatus.FAILED.value,
                overall_risk_level="SAFE",
                risk_score=0.0,
                violation_count=0,
                severity_distribution={"LOW": 0, "MEDIUM": 0, "HIGH": 0, "CRITICAL": 0},
                processing_duration_ms=0.0,
                evaluated_at=datetime.now(timezone.utc),
                evaluation_method=evaluation_method,
                llm_provider="none",
                llm_model=None,
                policy_version=policy_version,
                summary=f"Evaluation failed after {retry_count} retries: {error_message[:300]}",
                evidence_json={"error": error_message[:2000], "retry_count": retry_count},
                failure_reason=error_message[:2000],
                is_locked=False,
            )
            session.add(audit)
        else:
            existing.evaluation_status = AuditStatus.FAILED.value
            existing.failure_reason = error_message[:2000]
            audit = existing

        session.add(
            DeadLetterRecord(
                call_id=call.call_id,
                audit_id=call.audit_id,
                stream_message_id=stream_message_id,
                error_message=error_message[:2000],
                retry_count=retry_count,
                payload_json={"call_id": call.call_id, "agent_id": call.agent_id},
            )
        )
        try:
            await session.commit()
        except IntegrityError:
            await session.rollback()
            audit = (await session.execute(existing_stmt)).scalar_one()
        return audit

    @staticmethod
    def _build_audit_filters(
        agent_id: str | None = None,
        risk_level: str | None = None,
        status: str | None = None,
        category: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        search: str | None = None,
    ) -> list[Any]:
        conditions: list[Any] = []
        if agent_id:
            conditions.append(AuditRecord.agent_id == agent_id)
        if risk_level:
            conditions.append(AuditRecord.overall_risk_level == risk_level.upper())
        if status:
            conditions.append(AuditRecord.evaluation_status == status.upper())
        if date_from:
            conditions.append(AuditRecord.evaluated_at >= date_from)
        if date_to:
            conditions.append(AuditRecord.evaluated_at <= date_to)
        if search:
            like = f"%{search}%"
            conditions.append(
                or_(
                    AuditRecord.call_id.ilike(like),
                    AuditRecord.audit_id.ilike(like),
                    AuditRecord.agent_id.ilike(like),
                    AuditRecord.summary.ilike(like),
                )
            )
        if category:
            subq = select(ViolationRecord.audit_record_id).where(
                ViolationRecord.category == category
            )
            conditions.append(AuditRecord.id.in_(subq))
        return conditions

    @classmethod
    async def list_audits(
        cls,
        session: AsyncSession,
        agent_id: str | None = None,
        risk_level: str | None = None,
        status: str | None = None,
        category: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        search: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[AuditRecord], int]:
        conditions = cls._build_audit_filters(
            agent_id=agent_id,
            risk_level=risk_level,
            status=status,
            category=category,
            date_from=date_from,
            date_to=date_to,
            search=search,
        )
        base_stmt: Select[tuple[AuditRecord]] = select(AuditRecord).options(
            selectinload(AuditRecord.violations)
        )
        count_stmt = select(func.count(AuditRecord.id))
        if conditions:
            where_clause = and_(*conditions)
            base_stmt = base_stmt.where(where_clause)
            count_stmt = count_stmt.where(where_clause)

        total = int((await session.execute(count_stmt)).scalar_one() or 0)
        rows = (
            await session.execute(
                base_stmt.order_by(desc(AuditRecord.evaluated_at)).limit(limit).offset(offset)
            )
        ).scalars().all()
        return list(rows), total

    @classmethod
    async def export_audits_csv(
        cls,
        session: AsyncSession,
        agent_id: str | None = None,
        risk_level: str | None = None,
        status: str | None = None,
        category: str | None = None,
    ) -> str:
        audits, _ = await cls.list_audits(
            session=session,
            agent_id=agent_id,
            risk_level=risk_level,
            status=status,
            category=category,
            limit=5000,
            offset=0,
        )
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "audit_id",
                "call_id",
                "agent_id",
                "evaluation_status",
                "overall_risk_level",
                "risk_score",
                "violation_count",
                "policy_version",
                "evaluation_method",
                "processing_duration_ms",
                "evaluated_at",
                "summary",
            ]
        )
        for a in audits:
            writer.writerow(
                [
                    a.audit_id,
                    a.call_id,
                    a.agent_id,
                    a.evaluation_status,
                    a.overall_risk_level,
                    a.risk_score,
                    a.violation_count,
                    a.policy_version,
                    a.evaluation_method,
                    a.processing_duration_ms,
                    a.evaluated_at.isoformat() if a.evaluated_at else "",
                    a.summary,
                ]
            )
        return buf.getvalue()

    @classmethod
    async def export_audits_json(
        cls,
        session: AsyncSession,
        agent_id: str | None = None,
        risk_level: str | None = None,
        status: str | None = None,
        category: str | None = None,
    ) -> str:
        audits, _ = await cls.list_audits(
            session=session,
            agent_id=agent_id,
            risk_level=risk_level,
            status=status,
            category=category,
            limit=5000,
            offset=0,
        )
        payload = [
            {
                "audit_id": a.audit_id,
                "call_id": a.call_id,
                "agent_id": a.agent_id,
                "evaluation_status": a.evaluation_status,
                "overall_risk_level": a.overall_risk_level,
                "risk_score": a.risk_score,
                "violation_count": a.violation_count,
                "severity_distribution": a.severity_distribution,
                "policy_version": a.policy_version,
                "evaluation_method": a.evaluation_method,
                "llm_provider": a.llm_provider,
                "processing_duration_ms": a.processing_duration_ms,
                "evaluated_at": a.evaluated_at.isoformat() if a.evaluated_at else None,
                "summary": a.summary,
                "violations": [
                    {
                        "violation_id": v.violation_id,
                        "policy_id": v.policy_id,
                        "severity": v.severity,
                        "category": v.category,
                        "speaker": v.speaker,
                        "offending_statement": v.offending_statement,
                        "evidence": v.evidence,
                        "confidence_score": v.confidence_score,
                        "review_status": v.review_status,
                    }
                    for v in a.violations
                ],
            }
            for a in audits
        ]
        return json.dumps(payload, indent=2)

    @staticmethod
    async def list_violations(
        session: AsyncSession,
        severity: str | None = None,
        category: str | None = None,
        review_status: str | None = None,
        call_id: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[ViolationRecord], int]:
        conditions: list[Any] = []
        if severity:
            conditions.append(ViolationRecord.severity == severity.upper())
        if category:
            conditions.append(ViolationRecord.category == category)
        if review_status:
            conditions.append(ViolationRecord.review_status == review_status.upper())
        if call_id:
            conditions.append(ViolationRecord.call_id == call_id)

        stmt = select(ViolationRecord)
        count_stmt = select(func.count(ViolationRecord.id))
        if conditions:
            where_clause = and_(*conditions)
            stmt = stmt.where(where_clause)
            count_stmt = count_stmt.where(where_clause)

        total = int((await session.execute(count_stmt)).scalar_one() or 0)
        rows = (
            await session.execute(
                stmt.order_by(desc(ViolationRecord.created_at)).limit(limit).offset(offset)
            )
        ).scalars().all()
        return list(rows), total

    @staticmethod
    async def review_violation(
        session: AsyncSession,
        violation_id: str,
        review_status: str,
        review_notes: str | None,
        reviewer_username: str,
    ) -> ViolationRecord | None:
        """Update human review overlay without modifying immutable machine evidence."""
        stmt = select(ViolationRecord).where(ViolationRecord.violation_id == violation_id)
        violation = (await session.execute(stmt)).scalar_one_or_none()
        if violation is None:
            return None

        violation.review_status = review_status.upper()
        violation.review_notes = review_notes
        violation.reviewed_by = reviewer_username
        violation.reviewed_at = datetime.now(timezone.utc)
        await session.commit()
        await session.refresh(violation)
        return violation
