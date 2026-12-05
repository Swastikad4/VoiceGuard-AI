"""Call ingestion service with idempotency, preprocessing, and reliable enqueueing."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import CallRecord, CallStatus, UtteranceRecord
from src.ingestion.schemas import (
    BatchCallIngestResponse,
    CallIngestRequest,
    CallIngestResponse,
)
from src.monitoring.logger import get_correlation_id, get_logger
from src.monitoring.metrics import MetricsRegistry
from src.processing.processor import ConversationProcessor
from src.queue.base import QueueBackend

logger = get_logger("ingestion.service")


class PayloadTooLargeError(Exception):
    """Raised when an incoming call payload exceeds configured size limits."""


class CallIngestionService:
    """Validates, deduplicates, persists, and enqueues incoming voice-agent calls."""

    def __init__(
        self,
        queue: QueueBackend,
        metrics: MetricsRegistry,
        processor: ConversationProcessor | None = None,
        max_utterances: int = 500,
    ) -> None:
        self.queue = queue
        self.metrics = metrics
        self.processor = processor or ConversationProcessor()
        self.max_utterances = max_utterances

    async def ingest_call(
        self,
        session: AsyncSession,
        payload: CallIngestRequest,
        header_idempotency_key: str | None = None,
    ) -> CallIngestResponse:
        """Persist a call record idempotently and enqueue it for asynchronous auditing."""
        if len(payload.transcript) > self.max_utterances:
            raise PayloadTooLargeError(
                f"Transcript contains {len(payload.transcript)} utterances (max {self.max_utterances})"
            )

        call_id = (payload.call_id or f"CALL-{uuid.uuid4().hex[:12].upper()}").strip()
        idem_key = (
            header_idempotency_key
            or payload.idempotency_key
            or (payload.call_id.strip() if payload.call_id else None)
            or f"IDEM-{uuid.uuid4().hex}"
        ).strip()

        # Check existing record by idempotency_key or call_id (Invariant 3)
        existing_stmt = select(CallRecord).where(
            or_(
                CallRecord.idempotency_key == idem_key,
                CallRecord.call_id == call_id,
            )
        )
        existing = (await session.execute(existing_stmt)).scalar_one_or_none()
        if existing is not None:
            await self.metrics.record_duplicate()
            logger.info(
                "Duplicate call submission ignored via idempotency check",
                extra={"extra_data": {"call_id": existing.call_id, "idempotency_key": idem_key}},
            )
            return CallIngestResponse(
                call_id=existing.call_id,
                audit_id=existing.audit_id,
                idempotency_key=existing.idempotency_key,
                status=existing.status,
                duplicate=True,
                message="Duplicate submission detected; returning existing call audit reference.",
            )

        raw_transcript = [seg.model_dump() for seg in payload.transcript]
        processed = self.processor.process(call_id, raw_transcript)
        audit_id = f"AUD-{uuid.uuid4().hex[:12].upper()}"

        metadata = dict(payload.metadata or {})
        metadata.update(
            {
                "is_incomplete": processed.is_incomplete,
                "has_malformed_segments": processed.has_malformed_segments,
                "has_unknown_speakers": processed.has_unknown_speakers,
                "prompt_injection_detected": processed.prompt_injection_detected,
                "prompt_injection_signals": processed.prompt_injection_signals,
                "quality_warnings": processed.quality_warnings,
            }
        )

        call_record = CallRecord(
            call_id=call_id,
            idempotency_key=idem_key,
            audit_id=audit_id,
            agent_id=payload.agent_id,
            customer_id=payload.customer_id,
            call_timestamp=payload.call_timestamp or datetime.now(timezone.utc),
            status=CallStatus.PENDING.value,
            raw_transcript=raw_transcript,
            metadata_json=metadata,
            utterance_count=len(processed.utterances),
        )
        try:
            session.add(call_record)
            await session.flush()

            for u in processed.utterances:
                session.add(
                    UtteranceRecord(
                        call_record_id=call_record.id,
                        sequence_index=u.sequence_index,
                        speaker=u.speaker,
                        raw_speaker=u.raw_speaker,
                        text=u.text,
                        raw_text=u.raw_text,
                        timestamp=u.timestamp,
                        contains_sensitive_info=u.contains_sensitive_info,
                        sensitive_tags=u.sensitive_tags,
                    )
                )

            await session.commit()
        except IntegrityError:
            # Concurrent duplicate race caught at DB unique constraint (Invariant 3 & 9)
            await session.rollback()
            winner = (await session.execute(existing_stmt)).scalar_one()
            await self.metrics.record_duplicate()
            return CallIngestResponse(
                call_id=winner.call_id,
                audit_id=winner.audit_id,
                idempotency_key=winner.idempotency_key,
                status=winner.status,
                duplicate=True,
                message="Concurrent duplicate submission resolved via database idempotency constraint.",
            )

        await self.metrics.record_received(1)

        # Enqueue asynchronously; if queue fails, record visibility on CallRecord (Invariant 1 & 6)
        try:
            await self.queue.enqueue(
                call_id=call_record.call_id,
                audit_id=call_record.audit_id,
                idempotency_key=call_record.idempotency_key,
                retry_count=0,
                correlation_id=get_correlation_id(),
            )
        except Exception as exc:
            call_record.status = CallStatus.FAILED.value
            call_record.last_error = f"Queue enqueue failure: {exc}"
            await session.commit()
            logger.error(
                "Failed to enqueue call %s: %s",
                call_record.call_id,
                exc,
            )
            return CallIngestResponse(
                call_id=call_record.call_id,
                audit_id=call_record.audit_id,
                idempotency_key=call_record.idempotency_key,
                status=CallStatus.FAILED.value,
                duplicate=False,
                message=f"Call persisted as FAILED because queue backend is unavailable: {exc}",
            )

        return CallIngestResponse(
            call_id=call_record.call_id,
            audit_id=call_record.audit_id,
            idempotency_key=call_record.idempotency_key,
            status=call_record.status,
            duplicate=False,
            message="Call accepted and queued for safety evaluation.",
        )

    async def ingest_batch(
        self,
        session: AsyncSession,
        calls: list[CallIngestRequest],
    ) -> BatchCallIngestResponse:
        """Ingest a batch of calls sequentially in a safe, per-call idempotent manner."""
        results: list[CallIngestResponse] = []
        accepted = 0
        duplicates = 0

        for item in calls:
            res = await self.ingest_call(session=session, payload=item)
            results.append(res)
            if res.duplicate:
                duplicates += 1
            else:
                accepted += 1

        return BatchCallIngestResponse(
            total_submitted=len(calls),
            accepted=accepted,
            duplicates=duplicates,
            results=results,
        )
