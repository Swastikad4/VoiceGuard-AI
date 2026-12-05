"""Integration tests for RedisStreamsQueue using fakeredis (full Redis Streams semantics)."""

import fakeredis.aioredis

from src.queue.redis_streams import RedisStreamsQueue


async def test_redis_streams_enqueue_consume_ack_and_dlq():
    fake_client = fakeredis.aioredis.FakeRedis(decode_responses=True)
    queue = RedisStreamsQueue(
        redis_url="redis://localhost:6379/0",
        stream_name="test:stream",
        consumer_group="test:group",
        dlq_stream="test:dlq",
        client=fake_client,
    )
    await queue.initialize()

    msg_id = await queue.enqueue("CALL-R1", "AUD-R1", "IDEM-R1", retry_count=0, correlation_id="corr-1")
    assert msg_id

    jobs = await queue.consume("worker-a", count=5, block_ms=10)
    assert len(jobs) == 1
    assert jobs[0].call_id == "CALL-R1"

    stats_pending = await queue.get_stats()
    assert stats_pending["healthy"] is True
    assert stats_pending["pending_count"] == 1

    await queue.ack(jobs[0].message_id)
    stats_after = await queue.get_stats()
    assert stats_after["pending_count"] == 0

    # Test DLQ routing
    msg_id2 = await queue.enqueue("CALL-R2", "AUD-R2", "IDEM-R2", retry_count=3)
    jobs2 = await queue.consume("worker-a", count=5, block_ms=10)
    assert len(jobs2) == 1
    dlq_id = await queue.send_to_dlq(jobs2[0], "Permanent DB failure")
    assert dlq_id

    stats_dlq = await queue.get_stats()
    assert stats_dlq["dlq_depth"] == 1
    assert stats_dlq["pending_count"] == 0
    await fake_client.aclose()
