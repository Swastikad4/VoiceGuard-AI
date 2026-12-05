"""Background worker pool for asynchronous safety auditing, retries, crash recovery, and DLQ."""

import asyncio
from typing import Callable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import selectinload

from src.audit.policy_service import PolicyManagementService
from src.audit.service import AuditService
from src.database.models import AuditRecord, AuditStatus, CallRecord, CallStatus
from src.evaluation.llm_provider import LLMProvider, NullLLMProvider
from src.evaluation.orchestrator import SafetyEvaluationOrchestrator
from src.monitoring.logger import clear_correlation_id, get_logger, set_correlation_id
from src.monitoring.metrics import MetricsRegistry
from src.policy_engine.engine import DeterministicPolicyEngine
from src.processing.processor import ConversationProcessor
from src.queue.base import QueueBackend, QueueJob

logger = get_logger("workers.pool")


class AuditWorkerPool:
    """Manages concurrent async audit workers with retry, stale-claim recovery, and graceful shutdown."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        queue: QueueBackend,
        metrics: MetricsRegistry,
        llm_provider: LLMProvider | None = None,
        evaluation_mode: str = "deterministic",
        concurrency: int = 4,
        batch_size: int = 10,
        poll_interval_ms: int = 100,
        max_retries: int = 3,
        claim_idle_ms: int = 15000,
        job_hook: Callable[[QueueJob], None] | None = None,
    ) -> None:
        self.session_factory = session_factory
        self.queue = queue
        self.metrics = metrics
        self.llm_provider = llm_provider or NullLLMProvider()
        self.evaluation_mode = evaluation_mode
        self.concurrency = concurrency
        self.batch_size = batch_size
        self.poll_interval_ms = poll_interval_ms
        self.max_retries = max_retries
        self.claim_idle_ms = claim_idle_ms
        self.job_hook = job_hook

        self.processor = ConversationProcessor()
        self._stop_event = asyncio.Event()
        self._tasks: list[asyncio.Task] = []
        self._running = False

    async def start(self) -> None:
        """Start worker tasks and stale-job reclaimer."""
        if self._running:
            return
        self._stop_event.clear()
        self._running = True
        for i in range(self.concurrency):
            worker_id = f"worker-{i}"
            await self.metrics.update_worker(worker_id, "idle")
            self._tasks.append(asyncio.create_task(self._worker_loop(worker_id), name=worker_id))
        self._tasks.append(asyncio.create_task(self._reclaim_loop(), name="worker-reclaimer"))
        logger.info("Started AuditWorkerPool with %d workers", self.concurrency)

    async def stop(self, timeout_seconds: float = 5.0) -> None:
        """Gracefully signal workers to stop and await in-flight tasks."""
        if not self._running:
            return
        self._stop_event.set()
        if self._tasks:
            done, pending = await asyncio.wait(self._tasks, timeout=timeout_seconds)
            for task in pending:
                task.cancel()
            await asyncio.gather(*pending, return_exceptions=True)
            for task in done:
                if not task.cancelled() and task.exception() is not None:
                    logger.error("Worker exited with error: %s", task.exception())
        self._tasks.clear()
        self._running = False
        for i in range(self.concurrency):
            await self.metrics.update_worker(f"worker-{i}", "stopped")
        logger.info("AuditWorkerPool stopped gracefully")

    async def _worker_loop(self, worker_id: str) -> None:
        while not self._stop_event.is_set():
            try:
                await self.metrics.update_worker(worker_id, "idle")
                jobs = await self.queue.consume(
                    consumer_name=worker_id,
                    count=self.batch_size,
                    block_ms=self.poll_interval_ms,
                )
                for job in jobs:
                    if self._stop_event.is_set():
                        break
                    await self.process_job(job, worker_id=worker_id)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.error("Worker %s loop error: %s", worker_id, exc)
                await asyncio.sleep(0.2)

    async def _reclaim_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                await asyncio.sleep(max(1.0, self.claim_idle_ms / 2000.0))
                if self._stop_event.is_set():
                    break
                stale_jobs = await self.queue.reclaim_stale(
                    consumer_name="worker-reclaimer",
                    min_idle_ms=self.claim_idle_ms,
                    count=self.batch_size,
                )
                for job in stale_jobs:
                    logger.warning(
                        "Reclaimed stale job for call %s",
                        job.call_id,
                    )
                    await self.process_job(job, worker_id="worker-reclaimer")
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.debug("Reclaim loop error: %s", exc)

    async def process_job(self, job: QueueJob, worker_id: str = "worker-0") -> bool:
        """Process a single queued call audit job with idempotency, retries, and DLQ."""
        set_correlation_id(job.correlation_id or job.call_id)
        await self.metrics.update_worker(worker_id, "processing", current_call_id=job.call_id)

        try:
            if self.job_hook is not None:
                self.job_hook(job)

            async with self.session_factory() as session:
                stmt = select(CallRecord).where(CallRecord.call_id == job.call_id)
                call = (await session.execute(stmt)).scalar_one_or_none()
                if call is None:
                    logger.warning("Call %s not found in DB; acknowledging orphan message", job.call_id)
                    await self.queue.ack(job.message_id)
                    return False

                # Invariant 7: never overwrite a completed/locked audit
                existing_audit = (
                    await session.execute(
                        select(AuditRecord).where(AuditRecord.call_record_id == call.id)
                    )
                ).scalar_one_or_none()
                if existing_audit is not None and existing_audit.is_locked:
                    await self.queue.ack(job.message_id)
                    return True

                policy_version, rules = await PolicyManagementService.get_active_bundle(session)
                policy_engine = DeterministicPolicyEngine(policy_version, rules)
                orchestrator = SafetyEvaluationOrchestrator(
                    policy_engine=policy_engine,
                    llm_provider=self.llm_provider,
                    evaluation_mode=self.evaluation_mode,
                )

                processed = self.processor.process(call.call_id, call.raw_transcript)
                terminal_status = (
                    AuditStatus.QUARANTINED.value
                    if len(processed.utterances) == 0
                    else AuditStatus.COMPLETED.value
                )

                eval_result = await orchestrator.evaluate(processed)
                audit_record, _created = await AuditService.persist_evaluation(
                    session=session,
                    call=call,
                    result=eval_result,
                    terminal_status=terminal_status,
                )

                await self.metrics.record_completion(
                    duration_ms=eval_result.processing_duration_ms,
                    status=audit_record.evaluation_status,
                    worker_id=worker_id,
                )
                await self.queue.ack(job.message_id)
                return True

        except Exception as exc:
            logger.error(
                "Error processing call %s (attempt %d/%d): %s",
                job.call_id,
                job.retry_count + 1,
                self.max_retries + 1,
                exc,
            )
            await self._handle_failure(job, str(exc), worker_id)
            return False
        finally:
            clear_correlation_id()

    async def _handle_failure(self, job: QueueJob, error_msg: str, worker_id: str) -> None:
        if job.retry_count < self.max_retries:
            await self.metrics.record_retry(worker_id)
            async with self.session_factory() as session:
                stmt = select(CallRecord).where(CallRecord.call_id == job.call_id)
                call = (await session.execute(stmt)).scalar_one_or_none()
                if call is not None:
                    call.retry_count = job.retry_count + 1
                    call.last_error = error_msg[:2000]
                    await session.commit()

            await self.queue.enqueue(
                call_id=job.call_id,
                audit_id=job.audit_id,
                idempotency_key=job.idempotency_key,
                retry_count=job.retry_count + 1,
                correlation_id=job.correlation_id,
            )
            await self.queue.ack(job.message_id)
            return

        # Max retries exhausted -> mark FAILED in DB + send to DLQ (Invariants 1 & 6)
        await self.metrics.record_dlq()
        await self.metrics.record_completion(duration_ms=0.0, status="FAILED", worker_id=worker_id)
        async with self.session_factory() as session:
            stmt = select(CallRecord).where(CallRecord.call_id == job.call_id)
            call = (await session.execute(stmt)).scalar_one_or_none()
            policy_version, _ = await PolicyManagementService.get_active_bundle(session)
            if call is not None:
                await AuditService.persist_failure(
                    session=session,
                    call=call,
                    error_message=error_msg,
                    retry_count=job.retry_count,
                    policy_version=policy_version,
                    evaluation_method=self.evaluation_mode,
                    stream_message_id=job.message_id,
                )
        await self.queue.send_to_dlq(job, error_msg)
