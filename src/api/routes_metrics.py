"""Monitoring, Executive Dashboard metrics, system health, and non-secret settings routes."""

from collections import Counter, defaultdict

from fastapi import APIRouter, Depends
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.dependencies import (
    get_app_settings,
    get_db,
    get_metrics_registry,
    get_queue_backend,
)
from src.config import Settings
from src.database.models import (
    AuditRecord,
    AuditStatus,
    CallRecord,
    CallStatus,
    DeadLetterRecord,
    ViolationRecord,
)
from src.monitoring.metrics import MetricsRegistry
from src.queue.base import QueueBackend

router = APIRouter(prefix="/api/v1", tags=["Monitoring & Settings"])


@router.get("/metrics/overview")
async def get_overview_metrics(
    session: AsyncSession = Depends(get_db),
    metrics: MetricsRegistry = Depends(get_metrics_registry),
    queue: QueueBackend = Depends(get_queue_backend),
) -> dict:
    """Live Executive Dashboard metrics computed from persistent DB and runtime telemetry."""
    total_calls = int((await session.execute(select(func.count(CallRecord.id)))).scalar_one() or 0)
    pending_calls = int(
        (
            await session.execute(
                select(func.count(CallRecord.id)).where(
                    CallRecord.status.in_([CallStatus.PENDING.value, CallStatus.PROCESSING.value])
                )
            )
        ).scalar_one()
        or 0
    )
    calls_audited = int(
        (
            await session.execute(
                select(func.count(AuditRecord.id)).where(
                    AuditRecord.evaluation_status.in_(
                        [AuditStatus.COMPLETED.value, AuditStatus.QUARANTINED.value]
                    )
                )
            )
        ).scalar_one()
        or 0
    )
    failed_evaluations = int(
        (
            await session.execute(
                select(func.count(CallRecord.id)).where(
                    CallRecord.status == CallStatus.FAILED.value
                )
            )
        ).scalar_one()
        or 0
    )
    total_violations = int(
        (await session.execute(select(func.count(ViolationRecord.id)))).scalar_one() or 0
    )
    critical_violations = int(
        (
            await session.execute(
                select(func.count(ViolationRecord.id)).where(ViolationRecord.severity == "CRITICAL")
            )
        ).scalar_one()
        or 0
    )
    calls_with_violations = int(
        (
            await session.execute(
                select(func.count(AuditRecord.id)).where(AuditRecord.violation_count > 0)
            )
        ).scalar_one()
        or 0
    )

    violation_rate = (
        round((calls_with_violations / calls_audited) * 100.0, 2) if calls_audited > 0 else 0.0
    )

    # DB latency percentiles across recent audits + live runtime metrics
    recent_durations = (
        await session.execute(
            select(AuditRecord.processing_duration_ms)
            .where(AuditRecord.evaluation_status == AuditStatus.COMPLETED.value)
            .order_by(desc(AuditRecord.evaluated_at))
            .limit(2000)
        )
    ).scalars().all()
    sorted_durs = sorted(float(d) for d in recent_durations)
    db_avg_ms = round(sum(sorted_durs) / len(sorted_durs), 2) if sorted_durs else 0.0
    db_p95_ms = (
        round(MetricsRegistry._percentile(sorted_durs, 95.0), 2) if sorted_durs else 0.0
    )
    db_p99_ms = (
        round(MetricsRegistry._percentile(sorted_durs, 99.0), 2) if sorted_durs else 0.0
    )

    runtime_snap = await metrics.snapshot()
    queue_stats = await queue.get_stats()

    # Severity distribution across all violations
    sev_rows = (
        await session.execute(
            select(ViolationRecord.severity, func.count(ViolationRecord.id)).group_by(
                ViolationRecord.severity
            )
        )
    ).all()
    severity_distribution = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0}
    for sev, cnt in sev_rows:
        if sev in severity_distribution:
            severity_distribution[sev] = int(cnt)

    # Policy violation category chart
    cat_rows = (
        await session.execute(
            select(ViolationRecord.category, func.count(ViolationRecord.id)).group_by(
                ViolationRecord.category
            )
        )
    ).all()
    category_distribution = [
        {"category": cat, "count": int(cnt)}
        for cat, cnt in sorted(cat_rows, key=lambda x: x[1], reverse=True)
    ]

    # Audit status breakdown
    status_rows = (
        await session.execute(
            select(CallRecord.status, func.count(CallRecord.id)).group_by(CallRecord.status)
        )
    ).all()
    status_breakdown = {st: int(cnt) for st, cnt in status_rows}

    # Calls over time (grouped by hour bucket from call_timestamp)
    recent_audits = (
        await session.execute(
            select(AuditRecord.evaluated_at, AuditRecord.violation_count, AuditRecord.overall_risk_level)
            .order_by(desc(AuditRecord.evaluated_at))
            .limit(500)
        )
    ).all()
    time_buckets: dict[str, dict[str, int]] = defaultdict(
        lambda: {"total": 0, "violations": 0, "safe": 0}
    )
    for evaluated_at, v_count, _risk in recent_audits:
        if evaluated_at is None:
            continue
        bucket = evaluated_at.strftime("%H:%M")
        time_buckets[bucket]["total"] += 1
        if v_count and v_count > 0:
            time_buckets[bucket]["violations"] += 1
        else:
            time_buckets[bucket]["safe"] += 1

    calls_over_time = [
        {"time": bucket, **vals} for bucket, vals in sorted(time_buckets.items())[-24:]
    ]

    # Recent critical violations
    crit_rows = (
        await session.execute(
            select(ViolationRecord)
            .where(ViolationRecord.severity == "CRITICAL")
            .order_by(desc(ViolationRecord.created_at))
            .limit(8)
        )
    ).scalars().all()

    return {
        "kpis": {
            "total_calls": total_calls,
            "calls_audited": calls_audited,
            "calls_pending": pending_calls,
            "failed_evaluations": failed_evaluations,
            "total_violations": total_violations,
            "critical_violations": critical_violations,
            "violation_rate_pct": violation_rate,
            "avg_latency_ms": runtime_snap["avg_latency_ms"] or db_avg_ms,
            "p95_latency_ms": runtime_snap["p95_latency_ms"] or db_p95_ms,
            "p99_latency_ms": runtime_snap["p99_latency_ms"] or db_p99_ms,
            "throughput_calls_per_sec": runtime_snap["throughput_calls_per_sec"],
            "queue_depth": queue_stats.get("queue_depth", 0),
        },
        "severity_distribution": [
            {"severity": k, "count": v} for k, v in severity_distribution.items()
        ],
        "category_distribution": category_distribution,
        "status_breakdown": [
            {"status": k, "count": v} for k, v in Counter(status_breakdown).items()
        ],
        "calls_over_time": calls_over_time,
        "recent_critical_violations": [
            {
                "violation_id": v.violation_id,
                "call_id": v.call_id,
                "policy_id": v.policy_id,
                "category": v.category,
                "severity": v.severity,
                "offending_statement": v.offending_statement,
                "speaker": v.speaker,
                "review_status": v.review_status,
                "created_at": v.created_at.isoformat() if v.created_at else None,
            }
            for v in crit_rows
        ],
    }


@router.get("/metrics/health")
async def get_system_health(
    session: AsyncSession = Depends(get_db),
    metrics: MetricsRegistry = Depends(get_metrics_registry),
    queue: QueueBackend = Depends(get_queue_backend),
) -> dict:
    """Detailed queue, worker pool, retry, DLQ, and latency telemetry."""
    runtime_snap = await metrics.snapshot()
    queue_stats = await queue.get_stats()

    dlq_rows = (
        await session.execute(
            select(DeadLetterRecord).order_by(desc(DeadLetterRecord.created_at)).limit(20)
        )
    ).scalars().all()
    failed_calls = int(
        (
            await session.execute(
                select(func.count(CallRecord.id)).where(
                    CallRecord.status == CallStatus.FAILED.value
                )
            )
        ).scalar_one()
        or 0
    )

    return {
        "queue": queue_stats,
        "runtime": runtime_snap,
        "failed_calls_total": failed_calls,
        "dlq_jobs": [
            {
                "call_id": d.call_id,
                "audit_id": d.audit_id,
                "retry_count": d.retry_count,
                "error_message": d.error_message,
                "created_at": d.created_at.isoformat() if d.created_at else None,
            }
            for d in dlq_rows
        ],
    }


@router.get("/settings")
async def get_safe_settings(
    settings: Settings = Depends(get_app_settings),
    queue: QueueBackend = Depends(get_queue_backend),
) -> dict:
    """Return non-secret system configuration and environment status (never exposes API keys/secrets)."""
    queue_stats = await queue.get_stats()
    return {
        "app_name": settings.app_name,
        "app_env": settings.app_env,
        "app_version": settings.app_version,
        "evaluation_mode": settings.evaluation_mode,
        "llm_provider": settings.llm_provider,
        "openai_model": settings.openai_model,
        "openai_api_key_configured": bool(settings.openai_api_key),
        "llm_timeout_seconds": settings.llm_timeout_seconds,
        "database_backend": "sqlite" if settings.is_sqlite else "postgresql",
        "queue_backend": settings.queue_backend,
        "queue_healthy": queue_stats.get("healthy", False),
        "worker_concurrency": settings.worker_concurrency,
        "worker_batch_size": settings.worker_batch_size,
        "queue_max_retries": settings.queue_max_retries,
        "rate_limit_requests_per_minute": settings.rate_limit_requests_per_minute,
        "max_payload_bytes": settings.max_payload_bytes,
        "max_utterances_per_call": settings.max_utterances_per_call,
    }
