"""Policy management and versioning routes."""

import re
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.dependencies import get_db
from src.audit.policy_service import PolicyManagementService
from src.database.models import PolicyRecord
from src.security.auth import AuthenticatedUser, Role, require_roles

router = APIRouter(prefix="/api/v1/policies", tags=["Policy Management"])


class PolicyCreateRequest(BaseModel):
    policy_id: str = Field(min_length=3, max_length=64)
    name: str = Field(min_length=3, max_length=256)
    category: str = Field(min_length=2, max_length=64)
    severity: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    is_active: bool = True
    is_deterministic_critical: bool = False
    speaker_target: Literal["agent", "customer", "conversation", "all"] = "agent"
    description: str = Field(min_length=5, max_length=2000)
    recommended_action: str = Field(min_length=5, max_length=2000)
    patterns: list[str] = Field(min_length=1)
    negation_guards: list[str] = Field(default_factory=list)
    required_disclosure_patterns: list[str] = Field(default_factory=list)

    @field_validator("patterns", "negation_guards", "required_disclosure_patterns")
    @classmethod
    def validate_regex_patterns(cls, patterns: list[str]) -> list[str]:
        for pat in patterns:
            try:
                re.compile(pat)
            except re.error as exc:
                raise ValueError(f"Invalid regular expression '{pat}': {exc}") from exc
        return patterns


class PolicyUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=3, max_length=256)
    category: str | None = Field(default=None, min_length=2, max_length=64)
    severity: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] | None = None
    is_active: bool | None = None
    is_deterministic_critical: bool | None = None
    speaker_target: Literal["agent", "customer", "conversation", "all"] | None = None
    description: str | None = Field(default=None, min_length=5, max_length=2000)
    recommended_action: str | None = Field(default=None, min_length=5, max_length=2000)
    patterns: list[str] | None = None
    negation_guards: list[str] | None = None
    required_disclosure_patterns: list[str] | None = None

    @field_validator("patterns", "negation_guards", "required_disclosure_patterns")
    @classmethod
    def validate_regex_patterns(cls, patterns: list[str] | None) -> list[str] | None:
        if patterns is None:
            return None
        for pat in patterns:
            try:
                re.compile(pat)
            except re.error as exc:
                raise ValueError(f"Invalid regular expression '{pat}': {exc}") from exc
        return patterns


def _serialize_policy(p: PolicyRecord) -> dict:
    return {
        "policy_id": p.policy_id,
        "name": p.name,
        "category": p.category,
        "severity": p.severity,
        "is_active": p.is_active,
        "is_deterministic_critical": p.is_deterministic_critical,
        "speaker_target": p.speaker_target,
        "description": p.description,
        "recommended_action": p.recommended_action,
        "patterns": p.patterns,
        "negation_guards": p.negation_guards,
        "required_disclosure_patterns": p.required_disclosure_patterns,
        "version": p.version,
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
    }


@router.get("")
async def list_policies(session: AsyncSession = Depends(get_db)) -> dict:
    """List all configured safety policies and current bundle version."""
    version_tag, _ = await PolicyManagementService.get_active_bundle(session)
    records = (
        await session.execute(select(PolicyRecord).order_by(PolicyRecord.policy_id))
    ).scalars().all()
    return {
        "active_policy_version": version_tag,
        "items": [_serialize_policy(r) for r in records],
    }


@router.get("/versions")
async def list_policy_versions(session: AsyncSession = Depends(get_db)) -> dict:
    """List immutable policy version history snapshots."""
    versions = await PolicyManagementService.list_versions(session)
    return {
        "items": [
            {
                "version_tag": v.version_tag,
                "policy_id": v.policy_id,
                "change_summary": v.change_summary,
                "changed_by": v.changed_by,
                "policy_count": len(v.snapshot_json or []),
                "created_at": v.created_at.isoformat() if v.created_at else None,
            }
            for v in versions
        ]
    }


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_policy(
    payload: PolicyCreateRequest,
    user: AuthenticatedUser = Depends(require_roles(Role.ADMIN)),
    session: AsyncSession = Depends(get_db),
) -> dict:
    """Create a new safety policy rule and emit a new policy bundle version (Admin only)."""
    try:
        record, version_tag = await PolicyManagementService.create_policy(
            session=session,
            data=payload.model_dump(),
            changed_by=user.username,
        )
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Policy '{payload.policy_id}' already exists",
        ) from exc

    return {
        "policy": _serialize_policy(record),
        "new_policy_version": version_tag,
    }


@router.patch("/{policy_id}")
async def update_policy(
    policy_id: str,
    payload: PolicyUpdateRequest,
    user: AuthenticatedUser = Depends(require_roles(Role.ADMIN)),
    session: AsyncSession = Depends(get_db),
) -> dict:
    """Update a policy rule or toggle its active status, incrementing policy version (Admin only)."""
    record, version_tag = await PolicyManagementService.update_policy(
        session=session,
        policy_id=policy_id,
        updates=payload.model_dump(exclude_unset=True),
        changed_by=user.username,
    )
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Policy '{policy_id}' not found",
        )
    return {
        "policy": _serialize_policy(record),
        "new_policy_version": version_tag,
    }
