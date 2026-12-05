"""Abstract queue interfaces for asynchronous call auditing."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class QueueJob:
    """Unit of work representing a call awaiting safety auditing."""

    message_id: str
    call_id: str
    audit_id: str
    idempotency_key: str
    retry_count: int = 0
    correlation_id: str = "-"
    enqueued_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class QueueBackend(ABC):
    """Reliable message queue abstraction supporting consumer groups, retries, and DLQ."""

    @abstractmethod
    async def initialize(self) -> None:
        """Prepare stream, consumer group, or internal structures."""

    @abstractmethod
    async def enqueue(
        self,
        call_id: str,
        audit_id: str,
        idempotency_key: str,
        retry_count: int = 0,
        correlation_id: str = "-",
    ) -> str:
        """Enqueue a call for evaluation and return the queue message ID."""

    @abstractmethod
    async def consume(
        self,
        consumer_name: str,
        count: int = 10,
        block_ms: int = 100,
    ) -> list[QueueJob]:
        """Claim up to `count` jobs for `consumer_name`."""

    @abstractmethod
    async def ack(self, message_id: str) -> None:
        """Acknowledge successful or terminal handling of a message."""

    @abstractmethod
    async def reclaim_stale(
        self,
        consumer_name: str,
        min_idle_ms: int,
        count: int = 10,
    ) -> list[QueueJob]:
        """Reclaim unacknowledged jobs abandoned by crashed or stalled workers."""

    @abstractmethod
    async def send_to_dlq(self, job: QueueJob, error: str) -> str:
        """Move a permanently failed job to the dead-letter queue and ack the primary message."""

    @abstractmethod
    async def get_stats(self) -> dict:
        """Return queue depth, pending count, DLQ depth, and health status."""

    @abstractmethod
    async def close(self) -> None:
        """Gracefully close queue connections."""
