"""FastAPI application entrypoint and lifecycle management for VoiceGuard AI."""

import json
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import func, select, text

from src.api.middleware import (
    CorrelationAndSecurityMiddleware,
    register_exception_handlers,
)
from src.api.routes_audits import router as audits_router
from src.api.routes_auth import router as auth_router
from src.api.routes_calls import router as calls_router
from src.api.routes_metrics import router as metrics_router
from src.api.routes_policies import router as policies_router
from src.audit.policy_service import PolicyManagementService
from src.config import Settings, get_settings
from src.database.models import CallRecord
from src.database.session import create_db_engine, get_session_factory, init_db
from src.evaluation.llm_provider import LLMProvider, create_llm_provider
from src.ingestion.schemas import CallIngestRequest
from src.ingestion.service import CallIngestionService
from src.monitoring.logger import configure_logging, get_logger
from src.monitoring.metrics import MetricsRegistry
from src.queue import QueueBackend, create_queue_backend
from src.security.rate_limiter import InMemoryRateLimiter
from src.workers.worker import AuditWorkerPool

logger = get_logger("main")


async def _seed_initial_conversations(
    session_factory,
    ingestion_service: CallIngestionService,
    seed_path: str,
) -> int:
    path = Path(seed_path)
    if not path.exists():
        return 0
    async with session_factory() as session:
        count = int((await session.execute(select(func.count(CallRecord.id)))).scalar_one() or 0)
        if count > 0:
            return 0
        raw_items = json.loads(path.read_text(encoding="utf-8"))
        valid_calls: list[CallIngestRequest] = []
        for item in raw_items:
            try:
                valid_calls.append(CallIngestRequest.model_validate(item))
            except Exception:
                # Sample file may include intentional malformed examples for testing
                continue
        if valid_calls:
            res = await ingestion_service.ingest_batch(session, valid_calls)
            logger.info("Auto-seeded %d sample conversations", res.accepted)
            return res.accepted
    return 0


def create_app(
    settings: Settings | None = None,
    queue_override: QueueBackend | None = None,
    llm_override: LLMProvider | None = None,
    start_workers: bool | None = None,
) -> FastAPI:
    """Construct and configure the VoiceGuard AI FastAPI application."""
    cfg = settings or get_settings()
    configure_logging(level=cfg.log_level, log_format=cfg.log_format)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine = create_db_engine(cfg)
        session_factory = get_session_factory(engine)
        await init_db(engine)

        async with session_factory() as session:
            await PolicyManagementService.seed_from_yaml_if_empty(session, cfg.policies_path)

        queue = queue_override or create_queue_backend(cfg)
        await queue.initialize()

        metrics = MetricsRegistry()
        llm_provider = llm_override or create_llm_provider(cfg)
        ingestion_service = CallIngestionService(
            queue=queue,
            metrics=metrics,
            max_utterances=cfg.max_utterances_per_call,
        )

        app.state.settings = cfg
        app.state.engine = engine
        app.state.session_factory = session_factory
        app.state.queue = queue
        app.state.metrics = metrics
        app.state.llm_provider = llm_provider
        app.state.ingestion_service = ingestion_service

        should_run_workers = (
            start_workers if start_workers is not None else cfg.enable_embedded_workers
        )
        worker_pool = AuditWorkerPool(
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
        app.state.worker_pool = worker_pool

        if should_run_workers:
            await worker_pool.start()

        if cfg.auto_seed_on_startup:
            await _seed_initial_conversations(
                session_factory=session_factory,
                ingestion_service=ingestion_service,
                seed_path=cfg.seed_data_path,
            )

        logger.info("VoiceGuard AI API started (mode=%s, queue=%s)", cfg.evaluation_mode, cfg.queue_backend)
        try:
            yield
        finally:
            await worker_pool.stop()
            await queue.close()
            await engine.dispose()
            logger.info("VoiceGuard AI API shut down cleanly")

    app = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        description=(
            "VoiceGuard AI — Automated Safety Auditing & Invariant Verification Platform "
            "for Autonomous AI Voice Agents."
        ),
        lifespan=lifespan,
    )

    rate_limiter = InMemoryRateLimiter(max_requests_per_minute=cfg.rate_limit_requests_per_minute)
    app.add_middleware(
        CorrelationAndSecurityMiddleware,
        max_payload_bytes=cfg.max_payload_bytes,
        rate_limiter=rate_limiter,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_exception_handlers(app)

    app.include_router(auth_router)
    app.include_router(calls_router)
    app.include_router(audits_router)
    app.include_router(policies_router)
    app.include_router(metrics_router)

    @app.get("/health", tags=["Health"])
    async def health_check() -> JSONResponse:
        db_ok = False
        try:
            async with app.state.session_factory() as session:
                await session.execute(text("SELECT 1"))
                db_ok = True
        except Exception as exc:
            logger.error("Health check DB failure: %s", exc)

        queue_stats = await app.state.queue.get_stats()
        queue_ok = bool(queue_stats.get("healthy", False))
        overall_ok = db_ok and queue_ok

        return JSONResponse(
            status_code=status.HTTP_200_OK if overall_ok else status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "healthy" if overall_ok else "degraded",
                "database": "up" if db_ok else "down",
                "queue": queue_stats,
                "version": cfg.app_version,
            },
        )

    return app


app = create_app()
