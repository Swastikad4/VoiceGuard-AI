"""FastAPI dependency injection providers."""

from collections.abc import AsyncGenerator

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import Settings
from src.ingestion.service import CallIngestionService
from src.monitoring.metrics import MetricsRegistry
from src.queue.base import QueueBackend


async def get_db(request: Request) -> AsyncGenerator[AsyncSession, None]:
    """Yield an async database session from the application state factory."""
    session_factory = request.app.state.session_factory
    async with session_factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_ingestion_service(request: Request) -> CallIngestionService:
    return request.app.state.ingestion_service


def get_queue_backend(request: Request) -> QueueBackend:
    return request.app.state.queue


def get_metrics_registry(request: Request) -> MetricsRegistry:
    return request.app.state.metrics
