"""Performance smoke test ensuring pipeline throughput and latency stay within regression bounds."""

from scripts.load_test import run_end_to_end_load_test, run_engine_throughput_benchmark


async def test_200_call_pipeline_performance_smoke():
    result = await run_end_to_end_load_test(num_calls=200, concurrency=4)
    assert result["calls_persisted"] == 200
    assert result["audits_completed"] == 200
    assert result["failure_rate_pct"] == 0.0
    assert result["duplicate_processing_count"] == 0
    assert result["queue_backlog_remaining"] == 0
    assert result["calls_per_second"] >= 10.0
    assert result["p95_eval_only_latency_ms"] < 50.0


async def test_1000_call_evaluation_engine_throughput():
    result = await run_engine_throughput_benchmark(num_calls=1000)
    assert result["audits_completed"] == 1000
    assert result["calls_per_second"] >= 1000.0
    assert result["p95_full_engine_call_latency_ms"] < 5.0
