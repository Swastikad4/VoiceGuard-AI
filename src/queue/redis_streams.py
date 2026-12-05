"""Redis Streams reliable queue implementation with consumer groups, XAUTOCLAIM, and DLQ."""

from datetime import datetime, timezone
from typing import Any

import redis.asyncio as aioredis
from redis.exceptions import ResponseError

from src.monitoring.logger import get_logger
from src.queue.base import QueueBackend, QueueJob

logger = get_logger("queue.redis")


class RedisStreamsQueue(QueueBackend):
    """Production queue backend backed by Redis Streams consumer groups."""

    def __init__(
        self,
        redis_url: str,
        stream_name: str = "voiceguard:calls:stream",
        consumer_group: str = "voiceguard-auditors",
        dlq_stream: str = "voiceguard:calls:dlq",
        client: Any | None = None,
    ) -> None:
        self.redis_url = redis_url
        self.stream_name = stream_name
        self.consumer_group = consumer_group
        self.dlq_stream = dlq_stream
        self._client = client
        self._owns_client = client is None

    @property
    def client(self) -> aioredis.Redis:
        if self._client is None:
            self._client = aioredis.from_url(self.redis_url, decode_responses=True)
        return self._client

    async def initialize(self) -> None:
        try:
            await self.client.xgroup_create(
                name=self.stream_name,
                groupname=self.consumer_group,
                id="0",
                mkstream=True,
            )
        except ResponseError as exc:
            if "BUSYGROUP" not in str(exc):
                raise

    async def enqueue(
        self,
        call_id: str,
        audit_id: str,
        idempotency_key: str,
        retry_count: int = 0,
        correlation_id: str = "-",
    ) -> str:
        fields = {
            "call_id": call_id,
            "audit_id": audit_id,
            "idempotency_key": idempotency_key,
            "retry_count": str(retry_count),
            "correlation_id": correlation_id,
            "enqueued_at": datetime.now(timezone.utc).isoformat(),
        }
        msg_id = await self.client.xadd(self.stream_name, fields)
        return str(msg_id)

    @staticmethod
    def _parse_job(msg_id: Any, fields: dict[Any, Any]) -> QueueJob:
        decoded = {
            (k.decode() if isinstance(k, bytes) else str(k)): (
                v.decode() if isinstance(v, bytes) else str(v)
            )
            for k, v in fields.items()
        }
        return QueueJob(
            message_id=msg_id.decode() if isinstance(msg_id, bytes) else str(msg_id),
            call_id=decoded.get("call_id", ""),
            audit_id=decoded.get("audit_id", ""),
            idempotency_key=decoded.get("idempotency_key", ""),
            retry_count=int(decoded.get("retry_count", "0")),
            correlation_id=decoded.get("correlation_id", "-"),
            enqueued_at=decoded.get("enqueued_at", ""),
        )

    async def consume(
        self,
        consumer_name: str,
        count: int = 10,
        block_ms: int = 100,
    ) -> list[QueueJob]:
        response = await self.client.xreadgroup(
            groupname=self.consumer_group,
            consumername=consumer_name,
            streams={self.stream_name: ">"},
            count=count,
            block=block_ms,
        )
        if not response:
            return []

        jobs: list[QueueJob] = []
        for _stream, entries in response:
            for msg_id, fields in entries:
                jobs.append(self._parse_job(msg_id, fields))
        return jobs

    async def ack(self, message_id: str) -> None:
        await self.client.xack(self.stream_name, self.consumer_group, message_id)

    async def reclaim_stale(
        self,
        consumer_name: str,
        min_idle_ms: int,
        count: int = 10,
    ) -> list[QueueJob]:
        try:
            result = await self.client.xautoclaim(
                name=self.stream_name,
                groupname=self.consumer_group,
                consumername=consumer_name,
                min_idle_time=min_idle_ms,
                start_id="0-0",
                count=count,
            )
        except Exception as exc:
            logger.debug("xautoclaim skipped: %s", exc)
            return []

        entries = result[1] if isinstance(result, (list, tuple)) and len(result) > 1 else []
        jobs: list[QueueJob] = []
        for msg_id, fields in entries:
            if fields:
                jobs.append(self._parse_job(msg_id, fields))
        return jobs

    async def send_to_dlq(self, job: QueueJob, error: str) -> str:
        dlq_fields = {
            "original_message_id": job.message_id,
            "call_id": job.call_id,
            "audit_id": job.audit_id,
            "idempotency_key": job.idempotency_key,
            "retry_count": str(job.retry_count),
            "error": error[:1000],
            "failed_at": datetime.now(timezone.utc).isoformat(),
        }
        dlq_id = await self.client.xadd(self.dlq_stream, dlq_fields)
        await self.ack(job.message_id)
        return str(dlq_id)

    async def get_stats(self) -> dict:
        try:
            await self.client.ping()
            stream_len = await self.client.xlen(self.stream_name)
            dlq_len = await self.client.xlen(self.dlq_stream)
            pending_info = await self.client.xpending(self.stream_name, self.consumer_group)
            pending_count = (
                pending_info.get("pending", 0)
                if isinstance(pending_info, dict)
                else (pending_info[0] if pending_info else 0)
            )
            return {
                "backend": "redis_streams",
                "healthy": True,
                "stream_name": self.stream_name,
                "consumer_group": self.consumer_group,
                "queue_depth": int(stream_len),
                "pending_count": int(pending_count),
                "dlq_depth": int(dlq_len),
            }
        except Exception as exc:
            return {
                "backend": "redis_streams",
                "healthy": False,
                "stream_name": self.stream_name,
                "consumer_group": self.consumer_group,
                "queue_depth": 0,
                "pending_count": 0,
                "dlq_depth": 0,
                "error": str(exc),
            }

    async def close(self) -> None:
        if self._owns_client and self._client is not None:
            await self._client.aclose()
            self._client = None
