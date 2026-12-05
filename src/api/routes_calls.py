"""Call ingestion and call detail API routes."""

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, UploadFile, status
from sqlalchemy import desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.api.dependencies import get_db, get_ingestion_service
from src.database.models import AuditRecord, CallRecord
from src.ingestion.schemas import (
    BatchCallIngestRequest,
    BatchCallIngestResponse,
    CallIngestRequest,
    CallIngestResponse,
)
from src.ingestion.service import CallIngestionService, PayloadTooLargeError
from src.ingestion.transcription import LocalStubTranscriptionProvider

router = APIRouter(prefix="/api/v1/calls", tags=["Call Ingestion"])


@router.post(
    "",
    response_model=CallIngestResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def ingest_call(
    payload: CallIngestRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    session: AsyncSession = Depends(get_db),
    ingestion_service: CallIngestionService = Depends(get_ingestion_service),
) -> CallIngestResponse:
    """Ingest a single voice-agent call transcript asynchronously."""
    try:
        return await ingestion_service.ingest_call(
            session=session,
            payload=payload,
            header_idempotency_key=idempotency_key,
        )
    except PayloadTooLargeError as exc:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=str(exc),
        ) from exc


@router.post(
    "/batch",
    response_model=BatchCallIngestResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def ingest_calls_batch(
    payload: BatchCallIngestRequest,
    session: AsyncSession = Depends(get_db),
    ingestion_service: CallIngestionService = Depends(get_ingestion_service),
) -> BatchCallIngestResponse:
    """Ingest a batch of voice-agent calls with per-call idempotency."""
    try:
        return await ingestion_service.ingest_batch(session=session, calls=payload.calls)
    except PayloadTooLargeError as exc:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=str(exc),
        ) from exc


@router.post(
    "/audio",
    response_model=CallIngestResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def ingest_audio_call(
    file: UploadFile = File(...),
    agent_id: str = Form(...),
    customer_id: str = Form(...),
    call_id: str | None = Form(default=None),
    idempotency_key: str | None = Form(default=None),
    session: AsyncSession = Depends(get_db),
    ingestion_service: CallIngestionService = Depends(get_ingestion_service),
) -> CallIngestResponse:
    """Optional audio upload endpoint using pluggable transcription provider."""
    audio_bytes = await file.read()
    if len(audio_bytes) > 5 * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="Audio file exceeds 5 MB limit",
        )
    provider = LocalStubTranscriptionProvider()
    try:
        segments = await provider.transcribe(file.filename or "audio.wav", audio_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    req = CallIngestRequest(
        call_id=call_id,
        idempotency_key=idempotency_key,
        agent_id=agent_id,
        customer_id=customer_id,
        transcript=segments,
        metadata={"transcription_provider": provider.provider_name, "filename": file.filename},
    )
    return await ingestion_service.ingest_call(session=session, payload=req)


@router.get("")
async def list_calls(
    status_filter: str | None = Query(default=None, alias="status"),
    agent_id: str | None = Query(default=None),
    search: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_db),
) -> dict:
    """List ingested calls with pagination and status/agent filters."""
    stmt = select(CallRecord).options(selectinload(CallRecord.audit))
    count_stmt = select(func.count(CallRecord.id))

    filters = []
    if status_filter:
        filters.append(CallRecord.status == status_filter.upper())
    if agent_id:
        filters.append(CallRecord.agent_id == agent_id)
    if search:
        like = f"%{search}%"
        filters.append(
            or_(
                CallRecord.call_id.ilike(like),
                CallRecord.audit_id.ilike(like),
                CallRecord.agent_id.ilike(like),
                CallRecord.customer_id.ilike(like),
            )
        )
    if filters:
        stmt = stmt.where(*filters)
        count_stmt = count_stmt.where(*filters)

    total = int((await session.execute(count_stmt)).scalar_one() or 0)
    calls = (
        await session.execute(stmt.order_by(desc(CallRecord.ingested_at)).limit(limit).offset(offset))
    ).scalars().all()

    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [
            {
                "call_id": c.call_id,
                "audit_id": c.audit_id,
                "idempotency_key": c.idempotency_key,
                "agent_id": c.agent_id,
                "customer_id": c.customer_id,
                "call_timestamp": c.call_timestamp.isoformat() if c.call_timestamp else None,
                "ingested_at": c.ingested_at.isoformat() if c.ingested_at else None,
                "status": c.status,
                "retry_count": c.retry_count,
                "last_error": c.last_error,
                "utterance_count": c.utterance_count,
                "overall_risk_level": c.audit.overall_risk_level if c.audit else None,
                "risk_score": c.audit.risk_score if c.audit else None,
                "violation_count": c.audit.violation_count if c.audit else 0,
                "processing_duration_ms": c.audit.processing_duration_ms if c.audit else None,
            }
            for c in calls
        ],
    }


@router.get("/{call_id}")
async def get_call_detail(
    call_id: str,
    session: AsyncSession = Depends(get_db),
) -> dict:
    """Retrieve complete call transcript, speaker utterances, audit metadata, and violations."""
    stmt = (
        select(CallRecord)
        .options(
            selectinload(CallRecord.utterances),
            selectinload(CallRecord.audit).selectinload(AuditRecord.violations),
        )
        .where(CallRecord.call_id == call_id)
    )
    call = (await session.execute(stmt)).scalar_one_or_none()
    if call is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Call '{call_id}' not found",
        )

    audit_payload = None
    if call.audit is not None:
        a = call.audit
        audit_payload = {
            "audit_id": a.audit_id,
            "evaluation_status": a.evaluation_status,
            "overall_risk_level": a.overall_risk_level,
            "risk_score": a.risk_score,
            "violation_count": a.violation_count,
            "severity_distribution": a.severity_distribution,
            "processing_duration_ms": a.processing_duration_ms,
            "evaluated_at": a.evaluated_at.isoformat() if a.evaluated_at else None,
            "evaluation_method": a.evaluation_method,
            "llm_provider": a.llm_provider,
            "llm_model": a.llm_model,
            "policy_version": a.policy_version,
            "summary": a.summary,
            "evidence_metadata": a.evidence_json,
            "failure_reason": a.failure_reason,
            "is_locked": a.is_locked,
            "violations": [
                {
                    "violation_id": v.violation_id,
                    "policy_id": v.policy_id,
                    "policy_version": v.policy_version,
                    "category": v.category,
                    "severity": v.severity,
                    "description": v.description,
                    "evidence": v.evidence,
                    "speaker": v.speaker,
                    "offending_statement": v.offending_statement,
                    "utterance_index": v.utterance_index,
                    "timestamp": v.timestamp,
                    "confidence_score": v.confidence_score,
                    "detection_source": v.detection_source,
                    "recommended_action": v.recommended_action,
                    "review_status": v.review_status,
                    "review_notes": v.review_notes,
                    "reviewed_by": v.reviewed_by,
                    "reviewed_at": v.reviewed_at.isoformat() if v.reviewed_at else None,
                }
                for v in a.violations
            ],
        }

    return {
        "call_id": call.call_id,
        "audit_id": call.audit_id,
        "idempotency_key": call.idempotency_key,
        "agent_id": call.agent_id,
        "customer_id": call.customer_id,
        "call_timestamp": call.call_timestamp.isoformat() if call.call_timestamp else None,
        "ingested_at": call.ingested_at.isoformat() if call.ingested_at else None,
        "status": call.status,
        "retry_count": call.retry_count,
        "last_error": call.last_error,
        "metadata": call.metadata_json,
        "utterances": [
            {
                "sequence_index": u.sequence_index,
                "speaker": u.speaker,
                "raw_speaker": u.raw_speaker,
                "text": u.text,
                "timestamp": u.timestamp,
                "contains_sensitive_info": u.contains_sensitive_info,
                "sensitive_tags": u.sensitive_tags,
            }
            for u in call.utterances
        ],
        "audit": audit_payload,
    }
