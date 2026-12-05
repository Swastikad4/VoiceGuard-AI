"""Queue abstraction and concrete Redis Streams / in-memory reliable queue implementations."""

from src.config import Settings
from src.queue.base import QueueBackend, QueueJob
from src.queue.memory_queue import InMemoryReliableQueue
from src.queue.redis_streams import RedisStreamsQueue

__all__ = [
    "InMemoryReliableQueue",
    "QueueBackend",
    "QueueJob",
    "RedisStreamsQueue",
    "create_queue_backend",
]


def create_queue_backend(settings: Settings) -> QueueBackend:
    """Instantiate configured queue backend."""
    if settings.queue_backend == "redis":
        return RedisStreamsQueue(
            redis_url=settings.redis_url,
            stream_name=settings.redis_stream_name,
            consumer_group=settings.redis_consumer_group,
            dlq_stream=settings.redis_dlq_stream,
        )
    return InMemoryReliableQueue(
        stream_name=settings.redis_stream_name,
        consumer_group=settings.redis_consumer_group,
        dlq_stream=settings.redis_dlq_stream,
    )
