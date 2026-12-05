"""In-memory reliable queue mimicking Redis Streams consumer group semantics for local dev and tests."""

import asyncio
import time
import uuid
from collections import deque

from src.queue.base import QueueBackend, QueueJob


class InMemoryReliableQueue(QueueBackend):
    """Async in-memory queue supporting consumer acks, stale claim recovery, and DLQ."""

    def __init__(
        self,
        stream_name: str = "voiceguard:calls:stream",
        consumer_group: str = "voiceguard-auditors",
        dlq_stream: str = "voiceguard:calls:dlq",
    ) -> None:
        self.stream_name = stream_name
        self.consumer_group = consumer_group
        self.dlq_stream = dlq_stream
        self._lock = asyncio.Lock()
        self._ready: deque[QueueJob] = deque()
        self._inflight: dict[str, tuple[QueueJob, str, float]] = {}
        self._dlq: list[tuple[QueueJob, str]] = []
        self._seq = 0
        self._new_item_event = asyncio.Event()

    async def initialize(self) -> None:
        return None

    async def enqueue(
        self,
        call_id: str,
        audit_id: str,
        idempotency_key: str,
        retry_count: int = 0,
        correlation_id: str = "-",
    ) -> str:
        async with self._lock:
            self._seq += 1
            msg_id = f"{int(time.time() * 1000)}-{self._seq}"
            job = QueueJob(
                message_id=msg_id,
                call_id=call_id,
                audit_id=audit_id,
                idempotency_key=idempotency_key,
                retry_count=retry_count,
                correlation_id=correlation_id,
            )
            self._ready.append(job)
            self._new_item_event.set()
            return msg_id

    async def consume(
        self,
        consumer_name: str,
        count: int = 10,
        block_ms: int = 100,
    ) -> list[QueueJob]:
        jobs = await self._pop_ready(consumer_name, count)
        if jobs or block_ms <= 0:
            return jobs

        try:
            await asyncio.wait_for(self._new_item_event.wait(), timeout=block_ms / 1000.0)
        except TimeoutError:
            return []
        return await self._pop_ready(consumer_name, count)

    async def _pop_ready(self, consumer_name: str, count: int) -> list[QueueJob]:
        now = time.monotonic()
        claimed: list[QueueJob] = []
        async with self._lock:
            while self._ready and len(claimed) < count:
                job = self._ready.popleft()
                self._inflight[job.message_id] = (job, consumer_name, now)
                claimed.append(job)
            if not self._ready:
                self._new_item_event.clear()
        return claimed

    async def ack(self, message_id: str) -> None:
        async with self._lock:
            self._inflight.pop(message_id, None)

    async def reclaim_stale(
        self,
        consumer_name: str,
        min_idle_ms: int,
        count: int = 10,
    ) -> list[QueueJob]:
        now = time.monotonic()
        threshold_s = min_idle_ms / 1000.0
        reclaimed: list[QueueJob] = []
        async with self._lock:
            for msg_id, (job, _owner, claimed_at) in list(self._inflight.items()):
                if (now - claimed_at) >= threshold_s:
                    self._inflight[msg_id] = (job, consumer_name, now)
                    reclaimed.append(job)
                    if len(reclaimed) >= count:
                        break
        return reclaimed

    async def send_to_dlq(self, job: QueueJob, error: str) -> str:
        async with self._lock:
            self._inflight.pop(job.message_id, None)
            self._dlq.append((job, error))
            return f"dlq-{uuid.uuid4().hex[:12]}"

    async def get_stats(self) -> dict:
        async with self._lock:
            return {
                "backend": "in_memory_reliable",
                "healthy": True,
                "stream_name": self.stream_name,
                "consumer_group": self.consumer_group,
                "queue_depth": len(self._ready) + len(self._inflight),
                "ready_count": len(self._ready),
                "pending_count": len(self._inflight),
                "dlq_depth": len(self._dlq),
            }

    async def close(self) -> None:
        return None
