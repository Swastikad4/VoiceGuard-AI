"""Centralized configuration management for VoiceGuard AI."""

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = Field(default="VoiceGuard AI")
    app_env: Literal["development", "test", "staging", "production"] = Field(default="development")
    app_version: str = Field(default="1.0.0")
    log_level: str = Field(default="INFO")
    log_format: Literal["json", "text"] = Field(default="json")

    # API Server
    api_host: str = Field(default="0.0.0.0")
    api_port: int = Field(default=8000, ge=1, le=65535)
    cors_origins: str = Field(
        default="http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173"
    )

    # Database
    database_url: str = Field(default="sqlite+aiosqlite:///./voiceguard.db")
    db_pool_size: int = Field(default=20, ge=1, le=200)
    db_max_overflow: int = Field(default=10, ge=0, le=200)

    # Queue
    queue_backend: Literal["redis", "memory"] = Field(default="memory")
    redis_url: str = Field(default="redis://localhost:6379/0")
    redis_stream_name: str = Field(default="voiceguard:calls:stream")
    redis_consumer_group: str = Field(default="voiceguard-auditors")
    redis_dlq_stream: str = Field(default="voiceguard:calls:dlq")
    queue_max_retries: int = Field(default=3, ge=0, le=20)
    queue_claim_idle_ms: int = Field(default=15000, ge=100)

    # Worker Pool
    enable_embedded_workers: bool = Field(default=True)
    worker_concurrency: int = Field(default=4, ge=1, le=64)
    worker_batch_size: int = Field(default=10, ge=1, le=200)
    worker_poll_interval_ms: int = Field(default=100, ge=10, le=10000)

    # Evaluation Engine
    evaluation_mode: Literal["deterministic", "hybrid", "llm_only"] = Field(
        default="deterministic"
    )
    llm_provider: Literal["none", "openai", "mock"] = Field(default="none")
    openai_api_key: str = Field(default="")
    openai_model: str = Field(default="gpt-4o-mini")
    openai_base_url: str = Field(default="https://api.openai.com/v1")
    llm_timeout_seconds: float = Field(default=15.0, gt=0.1, le=120.0)
    llm_max_tokens: int = Field(default=1024, ge=64, le=8192)

    # Policies
    policies_path: str = Field(default="src/policy_engine/default_policies.yaml")

    # Security & RBAC
    jwt_secret_key: str = Field(
        default="dev-only-change-in-production-voiceguard-jwt-secret-key-2026"
    )
    jwt_algorithm: str = Field(default="HS256")
    jwt_expire_minutes: int = Field(default=480, ge=5, le=43200)
    api_key_header: str = Field(default="X-API-Key")
    demo_admin_username: str = Field(default="admin")
    demo_admin_password: str = Field(default="VoiceGuardAdmin!2026")
    demo_reviewer_username: str = Field(default="reviewer")
    demo_reviewer_password: str = Field(default="VoiceGuardReviewer!2026")
    rate_limit_requests_per_minute: int = Field(default=600, ge=10, le=100000)
    max_payload_bytes: int = Field(default=1048576, ge=1024, le=10485760)
    max_utterances_per_call: int = Field(default=500, ge=1, le=10000)

    # Seeding
    auto_seed_on_startup: bool = Field(default=True)
    seed_data_path: str = Field(default="data/sample_conversations.json")

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
