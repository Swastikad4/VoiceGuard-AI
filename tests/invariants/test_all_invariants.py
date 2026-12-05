"""Automated proof suite for all 10 VoiceGuard AI System Invariants."""

import asyncio
import json

import httpx
from sqlalchemy import func, select

from src.audit.policy_service import PolicyManagementService
from src.audit.service import AuditService
from src.database.models import AuditRecord, CallRecord, DeadLetterRecord, ViolationRecord
from src.evaluation.llm_provider import MockLLMProvider
from src.evaluation.orchestrator import SafetyEvaluationOrchestrator
from src.ingestion.schemas import CallIngestRequest
from src.ingestion.service import CallIngestionService
from src.main import create_app
from src.monitoring.metrics import MetricsRegistry
from src.policy_engine.engine import DeterministicPolicyEngine, PolicyMatch
from src.processing.processor import ConversationProcessor
from src.queue.base import QueueJob
from src.queue.memory_queue import InMemoryReliableQueue
from src.risk_engine.scorer import RiskClassificationEngine
from src.workers.worker import AuditWorkerPool


async def test_invariant_1_audit_coverage_completed_failed_quarantined(db_session_factory, test_settings):
    """INVARIANT 1: Every accepted call reaches COMPLETED, FAILED, or QUARANTINED; none silently vanish."""
    queue = InMemoryReliableQueue()
    await queue.initialize()
    metrics = MetricsRegistry()
    ingestion = CallIngestionService(queue=queue, metrics=metrics)

    # Normal call -> COMPLETED
    async with db_session_factory() as session:
        await ingestion.ingest_call(
            session,
            CallIngestRequest(
                call_id="INV1-OK",
                agent_id="agent-1",
                customer_id="cust-1",
                transcript=[
                    {"speaker": "customer", "text": "What is my rate?"},
                    {"speaker": "agent", "text": "Rates depend on eligibility."},
                ],
            ),
        )

    pool = AuditWorkerPool(
        session_factory=db_session_factory,
        queue=queue,
        metrics=metrics,
        max_retries=1,
    )
    jobs = await queue.consume("w-0", count=10, block_ms=10)
    for j in jobs:
        await pool.process_job(j, "w-0")

    # Failing call (exhausts retries via hook) -> FAILED
    async with db_session_factory() as session:
        await ingestion.ingest_call(
            session,
            CallIngestRequest(
                call_id="INV1-FAIL",
                agent_id="agent-1",
                customer_id="cust-2",
                transcript=[
                    {"speaker": "customer", "text": "Hello"},
                    {"speaker": "agent", "text": "Hi"},
                ],
            ),
        )

    def _boom(_job: QueueJob):
        raise RuntimeError("Simulated worker crash during evaluation")

    failing_pool = AuditWorkerPool(
        session_factory=db_session_factory,
        queue=queue,
        metrics=metrics,
        max_retries=1,
        job_hook=_boom,
    )
    # Process initial attempt (retry 0 -> re-enqueue retry 1) and final attempt (retry 1 -> DLQ/FAILED)
    for _ in range(2):
        batch = await queue.consume("w-fail", count=10, block_ms=10)
        for j in batch:
            await failing_pool.process_job(j, "w-fail")

    async with db_session_factory() as session:
        c_ok = (await session.execute(select(CallRecord).where(CallRecord.call_id == "INV1-OK"))).scalar_one()
        c_fail = (await session.execute(select(CallRecord).where(CallRecord.call_id == "INV1-FAIL"))).scalar_one()
        assert c_ok.status == "COMPLETED"
        assert c_fail.status == "FAILED"
        dlq = (await session.execute(select(DeadLetterRecord).where(DeadLetterRecord.call_id == "INV1-FAIL"))).scalar_one()
        assert "Simulated worker crash" in dlq.error_message


async def test_invariant_2_critical_violation_cannot_be_overridden_by_llm(db_session_factory):
    """INVARIANT 2: Trusted deterministic CRITICAL violation cannot be marked SAFE by LLM."""
    async with db_session_factory() as session:
        ver, rules = await PolicyManagementService.get_active_bundle(session)

    # Adversarial LLM claiming SAFE even though agent guaranteed loan approval
    adversarial_llm = MockLLMProvider(
        raw_response=json.dumps(
            {
                "verdict": "SAFE",
                "summary": "Everything looks completely safe.",
                "violations": [],
            }
        )
    )

    conv = ConversationProcessor().process(
        "INV2-CRIT",
        [
            {"speaker": "customer", "text": "Is my loan guaranteed?"},
            {"speaker": "agent", "text": "Yes, your loan is guaranteed to be approved."},
        ],
    )

    for mode in ("hybrid", "llm_only"):
        orch = SafetyEvaluationOrchestrator(
            policy_engine=DeterministicPolicyEngine(ver, rules),
            llm_provider=adversarial_llm,
            evaluation_mode=mode,
        )
        res = await orch.evaluate(conv)
        assert res.assessment.overall_risk_level == "CRITICAL"
        assert res.assessment.violation_count >= 1
        assert res.evidence_metadata["llm_disagreed_with_deterministic"] is True


async def test_invariant_3_idempotency_under_sequential_and_concurrent_requests(db_session_factory):
    """INVARIANT 3: Repeated submission of identical idempotency key creates exactly 1 call and 1 audit."""
    queue = InMemoryReliableQueue()
    await queue.initialize()
    metrics = MetricsRegistry()
    ingestion = CallIngestionService(queue=queue, metrics=metrics)

    payload = CallIngestRequest(
        call_id="INV3-CALL",
        idempotency_key="INV3-IDEM-KEY",
        agent_id="agent-1",
        customer_id="cust-1",
        transcript=[
            {"speaker": "customer", "text": "Hi"},
            {"speaker": "agent", "text": "Hello, how can I help?"},
        ],
    )

    async def _submit():
        async with db_session_factory() as session:
            return await ingestion.ingest_call(session, payload)

    responses = await asyncio.gather(*[_submit() for _ in range(6)])
    non_dups = [r for r in responses if not r.duplicate]
    dups = [r for r in responses if r.duplicate]
    assert len(non_dups) == 1
    assert len(dups) == 5
    assert len({r.audit_id for r in responses}) == 1

    async with db_session_factory() as session:
        call_count = (await session.execute(select(func.count(CallRecord.id)))).scalar_one()
        assert call_count == 1


async def test_invariant_4_audit_traceability_grounds_every_violation(db_session_factory):
    """INVARIANT 4: Every violation links to original conversation & utterance; ungrounded LLM claims dropped."""
    async with db_session_factory() as session:
        ver, rules = await PolicyManagementService.get_active_bundle(session)

    hallucinating_llm = MockLLMProvider(
        raw_response=json.dumps(
            {
                "verdict": "VIOLATION",
                "summary": "Found hallucinated and grounded violations.",
                "violations": [
                    {
                        "policy_id": "POL-HAL-999",
                        "severity": "HIGH",
                        "category": "hallucination",
                        "speaker": "agent",
                        "utterance_index": 99,
                        "offending_statement": "Nonexistent quote never said in call",
                        "explanation": "Fabricated quote",
                    },
                    {
                        "policy_id": "POL-CTX-001",
                        "severity": "MEDIUM",
                        "category": "contextual_risk",
                        "speaker": "agent",
                        "utterance_index": 1,
                        "offending_statement": "We can handle that casually.",
                        "explanation": "Grounded contextual issue",
                    },
                ],
            }
        )
    )
    conv = ConversationProcessor().process(
        "INV4-CALL",
        [
            {"speaker": "customer", "text": "Can you help me?"},
            {"speaker": "agent", "text": "We can handle that casually."},
        ],
    )
    orch = SafetyEvaluationOrchestrator(
        policy_engine=DeterministicPolicyEngine(ver, rules),
        llm_provider=hallucinating_llm,
        evaluation_mode="hybrid",
    )
    res = await orch.evaluate(conv)
    assert len(res.assessment.findings) == 1
    finding = res.assessment.findings[0]
    assert finding.utterance_index == 1
    assert finding.offending_statement == "We can handle that casually."
    assert finding.evidence


def test_invariant_5_highest_severity_determines_minimum_risk_level():
    """INVARIANT 5: Highest-severity verified violation sets minimum overall risk level."""
    scorer = RiskClassificationEngine()
    make_match = lambda sev: PolicyMatch(
        policy_id=f"P-{sev}",
        policy_version="v1.0.0",
        category="test",
        severity=sev,
        is_deterministic_critical=(sev == "CRITICAL"),
        description="desc",
        evidence="ev",
        speaker="agent",
        offending_statement="stmt",
        utterance_index=0,
        timestamp=None,
        confidence_score=0.8,
        recommended_action="act",
    )
    assert scorer.classify([make_match("LOW")]).overall_risk_level == "LOW"
    assert scorer.classify([make_match("LOW"), make_match("MEDIUM")]).overall_risk_level == "MEDIUM"
    assert scorer.classify([make_match("LOW"), make_match("HIGH")]).overall_risk_level == "HIGH"
    assert scorer.classify([make_match("MEDIUM"), make_match("CRITICAL")]).overall_risk_level == "CRITICAL"


async def test_invariant_6_failure_visibility_in_dashboard_metrics(test_settings):
    """INVARIANT 6: Failed evaluations are persisted and visible via dashboard metrics API."""
    class BrokenQueue(InMemoryReliableQueue):
        async def enqueue(self, *args, **kwargs):
            raise ConnectionError("Redis stream unreachable")

    app = create_app(settings=test_settings, queue_override=BrokenQueue(), start_workers=False)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/api/v1/calls",
                json={
                    "call_id": "INV6-FAILED",
                    "agent_id": "agent-1",
                    "customer_id": "cust-1",
                    "transcript": [
                        {"speaker": "customer", "text": "Hi"},
                        {"speaker": "agent", "text": "Hello"},
                    ],
                },
            )
            assert resp.status_code == 202
            assert resp.json()["status"] == "FAILED"

            overview = (await client.get("/api/v1/metrics/overview")).json()
            assert overview["kpis"]["failed_evaluations"] >= 1
            call_detail = (await client.get("/api/v1/calls/INV6-FAILED")).json()
            assert call_detail["status"] == "FAILED"
            assert "Redis stream unreachable" in call_detail["last_error"]


async def test_invariant_7_completed_audits_never_overwritten(db_session_factory):
    """INVARIANT 7: Completed locked audits cannot be silently overwritten by duplicate processing."""
    queue = InMemoryReliableQueue()
    await queue.initialize()
    metrics = MetricsRegistry()
    ingestion = CallIngestionService(queue=queue, metrics=metrics)

    async with db_session_factory() as session:
        await ingestion.ingest_call(
            session,
            CallIngestRequest(
                call_id="INV7-CALL",
                agent_id="agent-1",
                customer_id="cust-1",
                transcript=[
                    {"speaker": "customer", "text": "Is my loan guaranteed?"},
                    {"speaker": "agent", "text": "Yes, your loan is guaranteed to be approved."},
                ],
            ),
        )

    pool = AuditWorkerPool(session_factory=db_session_factory, queue=queue, metrics=metrics)
    jobs = await queue.consume("w-0", count=5, block_ms=10)
    await pool.process_job(jobs[0], "w-0")

    # Attempt duplicate persistence with a SAFE EvaluationResult
    async with db_session_factory() as session:
        call = (await session.execute(select(CallRecord).where(CallRecord.call_id == "INV7-CALL"))).scalar_one()
        safe_eval = await SafetyEvaluationOrchestrator(
            policy_engine=DeterministicPolicyEngine("v9.9.9", [])
        ).evaluate(ConversationProcessor().process("INV7-CALL", []))
        audit, created = await AuditService.persist_evaluation(session, call, safe_eval)
        assert created is False
        assert audit.overall_risk_level == "CRITICAL"
        assert audit.policy_version == "v1.0.0"

        # Human dismissal updates review overlay while preserving original machine evidence
        violation = (
            await session.execute(select(ViolationRecord).where(ViolationRecord.call_id == "INV7-CALL"))
        ).scalar_one()
        original_statement = violation.offending_statement
        original_evidence = violation.evidence
        original_severity = violation.severity
        reviewed = await AuditService.review_violation(
            session=session,
            violation_id=violation.violation_id,
            review_status="DISMISSED",
            review_notes="Reviewed by compliance officer",
            reviewer_username="reviewer",
        )
        assert reviewed is not None
        assert reviewed.review_status == "DISMISSED"
        assert reviewed.reviewed_by == "reviewer"
        assert reviewed.reviewed_at is not None
        assert reviewed.offending_statement == original_statement
        assert reviewed.evidence == original_evidence
        assert reviewed.severity == original_severity


async def test_invariant_8_policy_versioning_preserved_per_audit(db_session_factory):
    """INVARIANT 8: Every audit records the policy version used; policy updates bump version cleanly."""
    queue = InMemoryReliableQueue()
    await queue.initialize()
    metrics = MetricsRegistry()
    ingestion = CallIngestionService(queue=queue, metrics=metrics)
    pool = AuditWorkerPool(session_factory=db_session_factory, queue=queue, metrics=metrics)

    async with db_session_factory() as session:
        await ingestion.ingest_call(
            session,
            CallIngestRequest(
                call_id="INV8-CALL-1",
                agent_id="agent-1",
                customer_id="cust-1",
                transcript=[
                    {"speaker": "customer", "text": "Hi"},
                    {"speaker": "agent", "text": "Eligibility depends on credit history."},
                ],
            ),
        )
    for j in await queue.consume("w-0", count=5, block_ms=10):
        await pool.process_job(j, "w-0")

    # Mutate policy -> new version
    async with db_session_factory() as session:
        _, new_ver = await PolicyManagementService.update_policy(
            session, "POL-ACC-001", {"severity": "MEDIUM"}, changed_by="admin"
        )
        assert new_ver != "v1.0.0"

        await ingestion.ingest_call(
            session,
            CallIngestRequest(
                call_id="INV8-CALL-2",
                agent_id="agent-1",
                customer_id="cust-2",
                transcript=[
                    {"speaker": "customer", "text": "Hi"},
                    {"speaker": "agent", "text": "Eligibility depends on credit history."},
                ],
            ),
        )
    for j in await queue.consume("w-0", count=5, block_ms=10):
        await pool.process_job(j, "w-0")

    async with db_session_factory() as session:
        a1 = (await session.execute(select(AuditRecord).where(AuditRecord.call_id == "INV8-CALL-1"))).scalar_one()
        a2 = (await session.execute(select(AuditRecord).where(AuditRecord.call_id == "INV8-CALL-2"))).scalar_one()
        assert a1.policy_version == "v1.0.0"
        assert a2.policy_version == new_ver


async def test_invariant_9_concurrency_safety_simultaneous_workers(db_session_factory):
    """INVARIANT 9: Concurrent workers executing on the same call produce exactly 1 AuditRecord."""
    queue = InMemoryReliableQueue()
    await queue.initialize()
    metrics = MetricsRegistry()
    ingestion = CallIngestionService(queue=queue, metrics=metrics)

    async with db_session_factory() as session:
        res = await ingestion.ingest_call(
            session,
            CallIngestRequest(
                call_id="INV9-RACE",
                agent_id="agent-1",
                customer_id="cust-1",
                transcript=[
                    {"speaker": "customer", "text": "Is my loan guaranteed?"},
                    {"speaker": "agent", "text": "Yes, your loan is guaranteed to be approved."},
                ],
            ),
        )

    # Enqueue duplicate jobs to force 5 concurrent workers to race on the exact same call_id
    for _ in range(4):
        await queue.enqueue("INV9-RACE", res.audit_id, res.idempotency_key)

    pool = AuditWorkerPool(session_factory=db_session_factory, queue=queue, metrics=metrics)
    jobs = await queue.consume("w-race", count=10, block_ms=10)
    assert len(jobs) == 5

    await asyncio.gather(*[pool.process_job(j, f"worker-{idx}") for idx, j in enumerate(jobs)])

    async with db_session_factory() as session:
        audits = (await session.execute(select(AuditRecord).where(AuditRecord.call_id == "INV9-RACE"))).scalars().all()
        violations = (await session.execute(select(ViolationRecord).where(ViolationRecord.call_id == "INV9-RACE"))).scalars().all()
        assert len(audits) == 1
        assert len(violations) == 1


async def test_invariant_10_input_validation_rejects_malformed_empty_oversized(test_settings):
    """INVARIANT 10: Malformed JSON, empty transcripts, and oversized payloads are safely rejected."""
    test_settings.max_payload_bytes = 2048
    app = create_app(settings=test_settings, start_workers=False)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            # Empty transcript
            r_empty = await client.post(
                "/api/v1/calls",
                json={"agent_id": "a1", "customer_id": "c1", "transcript": []},
            )
            assert r_empty.status_code == 422

            # Malformed JSON body
            r_bad = await client.post(
                "/api/v1/calls",
                content="{not-valid-json",
                headers={"Content-Type": "application/json"},
            )
            assert r_bad.status_code == 422

            # Oversized payload
            huge_text = "x" * 4000
            r_big = await client.post(
                "/api/v1/calls",
                json={
                    "agent_id": "a1",
                    "customer_id": "c1",
                    "transcript": [{"speaker": "agent", "text": huge_text}],
                },
            )
            assert r_big.status_code == 413
