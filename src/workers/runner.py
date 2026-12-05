"""Standalone background worker entrypoint for horizontally scaled deployments."""

import asyncio
import signal

from src.audit.policy_service import PolicyManagementService
from src.config import get_settings
from src.database.session import create_db_engine, get_session_factory, init_db
from src.evaluation.llm_provider import create_llm_provider
from src.monitoring.logger import configure_logging, get_logger
from src.monitoring.metrics import MetricsRegistry
from src.queue import create_queue_backend
from src.workers.worker import AuditWorkerPool

logger = get_logger("workers.runner")


async def run_standalone_workers() -> None:
    """Initialize dependencies and run AuditWorkerPool until SIGINT/SIGTERM."""
    cfg = get_settings()
    configure_logging(level=cfg.log_level, log_format=cfg.log_format)

    engine = create_db_engine(cfg)
    session_factory = get_session_factory(engine)
    await init_db(engine)
    async with session_factory() as session:
        await PolicyManagementService.seed_from_yaml_if_empty(session, cfg.policies_path)

    queue = create_queue_backend(cfg)
    await queue.initialize()
    metrics = MetricsRegistry()
    llm_provider = create_llm_provider(cfg)

    pool = AuditWorkerPool(
        session_factory=session_factory,
        queue=queue,
        metrics=metrics,
        llm_provider=llm_provider,
        evaluation_mode=cfg.evaluation_mode,
        concurrency=cfg.worker_concurrency,
        batch_size=cfg.worker_batch_size,
        poll_interval_ms=cfg.worker_poll_interval_ms,
        max_retries=cfg.queue_max_retries,
        claim_idle_ms=cfg.queue_claim_idle_ms,
    )

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            pass

    await pool.start()
    logger.info("Standalone worker pool running (queue=%s)", cfg.queue_backend)
    try:
        await stop_event.wait()
    finally:
        await pool.stop()
        await queue.close()
        await engine.dispose()
        logger.info("Standalone worker pool shut down cleanly")


if __name__ == "__main__":
    asyncio.run(run_standalone_workers())
