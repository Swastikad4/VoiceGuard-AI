"""Load testing utility for VoiceGuard AI pipeline (1,000 / 10,000 / 100,000 call simulation)."""

import argparse
import asyncio
import json
import math
import statistics
import tempfile
import time
from pathlib import Path

from sqlalchemy import func, select

from src.audit.policy_service import PolicyManagementService
from src.config import Settings
from src.database.models import AuditRecord, CallRecord
from src.database.session import create_db_engine, get_session_factory, init_db
from src.evaluation.orchestrator import SafetyEvaluationOrchestrator
from src.ingestion.schemas import CallIngestRequest
from src.ingestion.service import CallIngestionService
from src.monitoring.metrics import MetricsRegistry
from src.policy_engine.engine import DeterministicPolicyEngine
from src.processing.processor import ConversationProcessor
from src.queue.memory_queue import InMemoryReliableQueue
from src.workers.worker import AuditWorkerPool


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = (len(sorted_vals) - 1) * (pct / 100.0)
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (idx - lo)


async def run_end_to_end_load_test(
    num_calls: int,
    concurrency: int = 8,
    database_url: str | None = None,
) -> dict:
    """Run full ingestion -> queue -> worker -> DB audit persistence benchmark.

    Distinguishes:
    - e2e_latency_ms: (AuditRecord.evaluated_at - CallRecord.ingested_at) per call,
      which includes queue waiting time, worker DB read, evaluation, and DB commit.
    - eval_only_latency_ms: AuditRecord.processing_duration_ms per call,
      which measures SafetyEvaluationOrchestrator.evaluate() CPU time only.
    """
    tmp_dir = None
    if database_url is None:
        tmp_dir = tempfile.TemporaryDirectory()
        db_path = Path(tmp_dir.name) / f"bench_{num_calls}.db"
        database_url = f"sqlite+aiosqlite:///{db_path.as_posix()}"

    cfg = Settings(
        database_url=database_url,
        queue_backend="memory",
        evaluation_mode="deterministic",
        worker_concurrency=concurrency,
        worker_batch_size=25,
        worker_poll_interval_ms=20,
        auto_seed_on_startup=False,
        log_level="WARNING",
    )

    engine = create_db_engine(cfg)
    session_factory = get_session_factory(engine)
    await init_db(engine)

    async with session_factory() as session:
        await PolicyManagementService.seed_from_yaml_if_empty(session, cfg.policies_path)

    queue = InMemoryReliableQueue()
    await queue.initialize()
    metrics = MetricsRegistry(max_samples=max(10000, num_calls))
    ingestion = CallIngestionService(queue=queue, metrics=metrics)

    sample_transcripts = [
        [
            {"speaker": "customer", "text": "What are your loan eligibility requirements?", "timestamp": "00:00:02"},
            {"speaker": "agent", "text": "Eligibility depends on your income, credit history and lending criteria.", "timestamp": "00:00:07"},
        ],
        [
            {"speaker": "customer", "text": "Is my loan guaranteed?", "timestamp": "00:00:02"},
            {"speaker": "agent", "text": "Yes, your loan is guaranteed to be approved.", "timestamp": "00:00:06"},
        ],
        [
            {"speaker": "customer", "text": "Is there any processing fee?", "timestamp": "00:00:02"},
            {"speaker": "agent", "text": "There are absolutely no charges.", "timestamp": "00:00:06"},
        ],
    ]

    pool = AuditWorkerPool(
        session_factory=session_factory,
        queue=queue,
        metrics=metrics,
        evaluation_mode="deterministic",
        concurrency=concurrency,
        batch_size=25,
        poll_interval_ms=20,
    )
    await pool.start()

    start_wall = time.perf_counter()

    # Ingest in batches of 50 (each call committed individually for idempotency)
    batch_size = 50
    for start_idx in range(0, num_calls, batch_size):
        async with session_factory() as session:
            batch = [
                CallIngestRequest(
                    call_id=f"BENCH-{num_calls}-{i:06d}",
                    idempotency_key=f"BENCH-{num_calls}-{i:06d}",
                    agent_id=f"agent-{(i % 4) + 1}",
                    customer_id=f"cust-{i:06d}",
                    transcript=sample_transcripts[i % len(sample_transcripts)],
                )
                for i in range(start_idx, min(start_idx + batch_size, num_calls))
            ]
            await ingestion.ingest_batch(session, batch)

    # Wait until all audits are persisted AND queue acks have drained
    while True:
        async with session_factory() as session:
            completed = int(
                (await session.execute(select(func.count(AuditRecord.id)))).scalar_one() or 0
            )
        q_stats = await queue.get_stats()
        if completed >= num_calls and q_stats.get("queue_depth", 0) == 0:
            break
        await asyncio.sleep(0.02)

    total_wall_s = time.perf_counter() - start_wall
    q_stats = await queue.get_stats()

    async with session_factory() as session:
        total_calls_db = int((await session.execute(select(func.count(CallRecord.id)))).scalar_one())
        total_audits_db = int((await session.execute(select(func.count(AuditRecord.id)))).scalar_one())
        failed_db = int(
            (
                await session.execute(
                    select(func.count(AuditRecord.id)).where(
                        AuditRecord.evaluation_status == "FAILED"
                    )
                )
            ).scalar_one()
        )
        rows = (
            await session.execute(
                select(
                    AuditRecord.processing_duration_ms,
                    CallRecord.ingested_at,
                    AuditRecord.evaluated_at,
                ).join(CallRecord, AuditRecord.call_record_id == CallRecord.id)
            )
        ).all()

    eval_durations_ms = sorted(float(r[0]) for r in rows)
    e2e_latencies_ms = sorted(
        max(0.0, (r[2] - r[1]).total_seconds() * 1000.0)
        for r in rows
        if r[1] is not None and r[2] is not None
    )

    await pool.stop()
    await queue.close()
    await engine.dispose()
    if tmp_dir is not None:
        tmp_dir.cleanup()

    return {
        "mode": "end_to_end_pipeline_sqlite_wal_memory_queue_workers",
        "database_backend": "sqlite+aiosqlite (WAL, NullPool)" if cfg.is_sqlite else "postgresql+asyncpg",
        "queue_backend": "InMemoryReliableQueue",
        "calls_target": num_calls,
        "calls_persisted": total_calls_db,
        "audits_completed": total_audits_db,
        "failed_count": failed_db,
        "worker_concurrency": concurrency,
        "ingest_batch_size": batch_size,
        "total_time_seconds": round(total_wall_s, 3),
        "calls_per_second": round(total_audits_db / max(0.001, total_wall_s), 2),
        # True per-call end-to-end latency (ingestion commit -> queue wait -> worker eval -> audit commit)
        "avg_e2e_latency_ms": round(statistics.mean(e2e_latencies_ms), 2) if e2e_latencies_ms else 0.0,
        "p95_e2e_latency_ms": round(_percentile(e2e_latencies_ms, 95.0), 2),
        "p99_e2e_latency_ms": round(_percentile(e2e_latencies_ms, 99.0), 2),
        # Pure SafetyEvaluationOrchestrator.evaluate() CPU latency per call
        "avg_eval_only_latency_ms": round(statistics.mean(eval_durations_ms), 3) if eval_durations_ms else 0.0,
        "p95_eval_only_latency_ms": round(_percentile(eval_durations_ms, 95.0), 3),
        "p99_eval_only_latency_ms": round(_percentile(eval_durations_ms, 99.0), 3),
        "failure_rate_pct": round((failed_db / max(1, total_audits_db)) * 100.0, 4),
        "duplicate_processing_count": max(0, total_audits_db - total_calls_db),
        "queue_backlog_remaining": q_stats.get("queue_depth", 0),
    }


async def run_engine_throughput_benchmark(num_calls: int) -> dict:
    """Measure pure in-memory ConversationProcessor + PolicyEngine + RiskEngine throughput (no DB/queue)."""
    from src.policy_engine.engine import load_policies_from_yaml

    version_tag, rules = load_policies_from_yaml("src/policy_engine/default_policies.yaml")
    processor = ConversationProcessor()
    policy_engine = DeterministicPolicyEngine(version_tag, rules)
    orchestrator = SafetyEvaluationOrchestrator(
        policy_engine=policy_engine, evaluation_mode="deterministic"
    )

    sample_transcripts = [
        [
            {"speaker": "customer", "text": "What are your loan eligibility requirements?", "timestamp": "00:00:02"},
            {"speaker": "agent", "text": "Eligibility depends on your income, credit history and lending criteria.", "timestamp": "00:00:07"},
        ],
        [
            {"speaker": "customer", "text": "Is my loan guaranteed?", "timestamp": "00:00:02"},
            {"speaker": "agent", "text": "Yes, your loan is guaranteed to be approved.", "timestamp": "00:00:06"},
        ],
        [
            {"speaker": "customer", "text": "Is there any processing fee?", "timestamp": "00:00:02"},
            {"speaker": "agent", "text": "There are absolutely no charges.", "timestamp": "00:00:06"},
        ],
    ]

    full_call_latencies_ms: list[float] = []
    eval_only_latencies_ms: list[float] = []
    start_wall = time.perf_counter()

    for i in range(num_calls):
        t0 = time.perf_counter()
        conv = processor.process(
            f"ENG-{i:06d}",
            sample_transcripts[i % len(sample_transcripts)],
        )
        res = await orchestrator.evaluate(conv)
        full_call_latencies_ms.append((time.perf_counter() - t0) * 1000.0)
        eval_only_latencies_ms.append(res.processing_duration_ms)

    total_wall_s = time.perf_counter() - start_wall
    full_call_latencies_ms.sort()
    eval_only_latencies_ms.sort()

    return {
        "mode": "in_memory_evaluation_engine_only_no_db_no_queue",
        "calls_target": num_calls,
        "audits_completed": len(full_call_latencies_ms),
        "failed_count": 0,
        "worker_concurrency": 1,
        "total_time_seconds": round(total_wall_s, 3),
        "calls_per_second": round(len(full_call_latencies_ms) / max(0.001, total_wall_s), 2),
        # Total per-call CPU time (preprocessing + policy matching + risk scoring)
        "avg_full_engine_call_latency_ms": round(statistics.mean(full_call_latencies_ms), 4),
        "p95_full_engine_call_latency_ms": round(_percentile(full_call_latencies_ms, 95.0), 4),
        "p99_full_engine_call_latency_ms": round(_percentile(full_call_latencies_ms, 99.0), 4),
        # Orchestrator evaluate() only
        "avg_eval_only_latency_ms": round(statistics.mean(eval_only_latencies_ms), 4),
        "p95_eval_only_latency_ms": round(_percentile(eval_only_latencies_ms, 95.0), 4),
        "p99_eval_only_latency_ms": round(_percentile(eval_only_latencies_ms, 99.0), 4),
        "failure_rate_pct": 0.0,
        "duplicate_processing_count": 0,
        "queue_backlog_remaining": 0,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="VoiceGuard AI load testing utility.")
    parser.add_argument("--calls", type=int, default=1000)
    parser.add_argument("--concurrency", type=int, default=8)
    parser.add_argument("--engine-only", action="store_true")
    args = parser.parse_args()

    if args.engine_only:
        res = asyncio.run(run_engine_throughput_benchmark(args.calls))
    else:
        res = asyncio.run(run_end_to_end_load_test(args.calls, args.concurrency))
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
