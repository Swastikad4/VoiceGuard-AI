"""Shared pytest fixtures for VoiceGuard AI test suite."""

from pathlib import Path

import pytest

from src.config import Settings
from src.database.session import create_db_engine, get_session_factory, init_db
from src.audit.policy_service import PolicyManagementService


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    """Provide isolated per-test Settings backed by a temporary SQLite database."""
    db_file = tmp_path / "test_voiceguard.db"
    return Settings(
        app_env="test",
        database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}",
        queue_backend="memory",
        evaluation_mode="deterministic",
        llm_provider="none",
        auto_seed_on_startup=False,
        worker_concurrency=2,
        worker_poll_interval_ms=25,
        queue_max_retries=2,
        rate_limit_requests_per_minute=10000,
        log_level="WARNING",
    )


@pytest.fixture
async def db_session_factory(test_settings: Settings):
    """Initialize isolated DB schema + baseline policies and yield session factory."""
    engine = create_db_engine(test_settings)
    factory = get_session_factory(engine)
    await init_db(engine)
    async with factory() as session:
        await PolicyManagementService.seed_from_yaml_if_empty(
            session, test_settings.policies_path
        )
    try:
        yield factory
    finally:
        await engine.dispose()
