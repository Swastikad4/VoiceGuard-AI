"""Audit Explorer, Export, and Violation Review routes."""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.dependencies import get_db
from src.audit.service import AuditService
from src.security.auth import AuthenticatedUser, Role, require_roles

router = APIRouter(prefix="/api/v1", tags=["Audits & Violations"])


class ViolationReviewRequest(BaseModel):
    review_status: Literal["OPEN", "CONFIRMED", "DISMISSED"]
    review_notes: str | None = Field(default=None, max_length=2000)


@router.get("/audits")
async def list_audits(
    agent_id: str | None = Query(default=None),
    risk_level: str | None = Query(default=None),
    audit_status: str | None = Query(default=None, alias="status"),
    category: str | None = Query(default=None),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    search: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_db),
) -> dict:
    """Search and filter completed, failed, or quarantined audit records."""
    audits, total = await AuditService.list_audits(
        session=session,
        agent_id=agent_id,
        risk_level=risk_level,
        status=audit_status,
        category=category,
        date_from=date_from,
        date_to=date_to,
        search=search,
        limit=limit,
        offset=offset,
    )
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [
            {
                "audit_id": a.audit_id,
                "call_id": a.call_id,
                "agent_id": a.agent_id,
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
                "failure_reason": a.failure_reason,
                "categories": sorted({v.category for v in a.violations}),
            }
            for a in audits
        ],
    }


@router.get("/audits/export/csv")
async def export_audits_csv(
    agent_id: str | None = Query(default=None),
    risk_level: str | None = Query(default=None),
    audit_status: str | None = Query(default=None, alias="status"),
    category: str | None = Query(default=None),
    session: AsyncSession = Depends(get_db),
) -> Response:
    """Export filtered audit records as CSV."""
    csv_body = await AuditService.export_audits_csv(
        session=session,
        agent_id=agent_id,
        risk_level=risk_level,
        status=audit_status,
        category=category,
    )
    return Response(
        content=csv_body,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=voiceguard_audits.csv"},
    )


@router.get("/audits/export/json")
async def export_audits_json(
    agent_id: str | None = Query(default=None),
    risk_level: str | None = Query(default=None),
    audit_status: str | None = Query(default=None, alias="status"),
    category: str | None = Query(default=None),
    session: AsyncSession = Depends(get_db),
) -> Response:
    """Export filtered audit records and findings as JSON."""
    json_body = await AuditService.export_audits_json(
        session=session,
        agent_id=agent_id,
        risk_level=risk_level,
        status=audit_status,
        category=category,
    )
    return Response(
        content=json_body,
        media_type="application/json",
        headers={"Content-Disposition": "attachment; filename=voiceguard_audits.json"},
    )


@router.get("/violations")
async def list_violations(
    severity: str | None = Query(default=None),
    category: str | None = Query(default=None),
    review_status: str | None = Query(default=None),
    call_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_db),
) -> dict:
    """List detected violations for triage and human review."""
    rows, total = await AuditService.list_violations(
        session=session,
        severity=severity,
        category=category,
        review_status=review_status,
        call_id=call_id,
        limit=limit,
        offset=offset,
    )
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [
            {
                "violation_id": v.violation_id,
                "call_id": v.call_id,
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
                "created_at": v.created_at.isoformat() if v.created_at else None,
                "review_status": v.review_status,
                "review_notes": v.review_notes,
                "reviewed_by": v.reviewed_by,
                "reviewed_at": v.reviewed_at.isoformat() if v.reviewed_at else None,
            }
            for v in rows
        ],
    }


@router.patch("/violations/{violation_id}/review")
async def review_violation(
    violation_id: str,
    payload: ViolationReviewRequest,
    user: AuthenticatedUser = Depends(require_roles(Role.REVIEWER, Role.ADMIN)),
    session: AsyncSession = Depends(get_db),
) -> dict:
    """Confirm or dismiss a violation finding with reviewer identity (machine evidence stays immutable)."""
    updated = await AuditService.review_violation(
        session=session,
        violation_id=violation_id,
        review_status=payload.review_status,
        review_notes=payload.review_notes,
        reviewer_username=user.username,
    )
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Violation '{violation_id}' not found",
        )
    return {
        "violation_id": updated.violation_id,
        "call_id": updated.call_id,
        "policy_id": updated.policy_id,
        "severity": updated.severity,
        "evidence": updated.evidence,
        "offending_statement": updated.offending_statement,
        "review_status": updated.review_status,
        "review_notes": updated.review_notes,
        "reviewed_by": updated.reviewed_by,
        "reviewed_at": updated.reviewed_at.isoformat() if updated.reviewed_at else None,
    }
