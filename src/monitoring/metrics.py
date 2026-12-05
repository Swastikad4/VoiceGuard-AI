"""In-process telemetry registry for latency percentiles, throughput, and worker health."""

import asyncio
import math
import time
from collections import deque
from dataclasses import dataclass, field


@dataclass
class WorkerHeartbeat:
    """Live health state for an individual background worker."""

    worker_id: str
    status: str = "starting"
    processed_count: int = 0
    failed_count: int = 0
    retry_count: int = 0
    last_heartbeat_ts: float = field(default_factory=time.time)
    current_call_id: str | None = None


class MetricsRegistry:
    """Collects latency percentiles (avg/P95/P99), throughput, retries, and worker heartbeats."""

    def __init__(self, max_samples: int = 10000) -> None:
        self._lock = asyncio.Lock()
        self._start_time = time.monotonic()
        self._latencies_ms: deque[float] = deque(maxlen=max_samples)
        self._completion_timestamps: deque[float] = deque(maxlen=max_samples)
        self.calls_received: int = 0
        self.calls_audited: int = 0
        self.calls_failed: int = 0
        self.calls_quarantined: int = 0
        self.duplicates_prevented: int = 0
        self.retries_total: int = 0
        self.dlq_total: int = 0
        self.workers: dict[str, WorkerHeartbeat] = {}

    async def record_received(self, count: int = 1) -> None:
        async with self._lock:
            self.calls_received += count

    async def record_duplicate(self) -> None:
        async with self._lock:
            self.duplicates_prevented += 1

    async def record_retry(self, worker_id: str | None = None) -> None:
        async with self._lock:
            self.retries_total += 1
            if worker_id and worker_id in self.workers:
                self.workers[worker_id].retry_count += 1

    async def record_dlq(self) -> None:
        async with self._lock:
            self.dlq_total += 1

    async def record_completion(
        self,
        duration_ms: float,
        status: str,
        worker_id: str | None = None,
    ) -> None:
        now = time.monotonic()
        async with self._lock:
            self._latencies_ms.append(max(0.0, duration_ms))
            self._completion_timestamps.append(now)
            if status == "COMPLETED":
                self.calls_audited += 1
            elif status == "QUARANTINED":
                self.calls_quarantined += 1
                self.calls_audited += 1
            elif status == "FAILED":
                self.calls_failed += 1

            if worker_id and worker_id in self.workers:
                hb = self.workers[worker_id]
                if status == "FAILED":
                    hb.failed_count += 1
                else:
                    hb.processed_count += 1
                hb.current_call_id = None
                hb.last_heartbeat_ts = time.time()

    async def update_worker(
        self,
        worker_id: str,
        status: str,
        current_call_id: str | None = None,
    ) -> None:
        async with self._lock:
            hb = self.workers.get(worker_id)
            if hb is None:
                hb = WorkerHeartbeat(worker_id=worker_id)
                self.workers[worker_id] = hb
            hb.status = status
            hb.current_call_id = current_call_id
            hb.last_heartbeat_ts = time.time()

    @staticmethod
    def _percentile(sorted_vals: list[float], pct: float) -> float:
        if not sorted_vals:
            return 0.0
        idx = (len(sorted_vals) - 1) * (pct / 100.0)
        lo = math.floor(idx)
        hi = math.ceil(idx)
        if lo == hi:
            return sorted_vals[lo]
        return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (idx - lo)

    async def snapshot(self) -> dict:
        async with self._lock:
            samples = sorted(self._latencies_ms)
            avg_ms = sum(samples) / len(samples) if samples else 0.0
            p95_ms = self._percentile(samples, 95.0)
            p99_ms = self._percentile(samples, 99.0)

            now = time.monotonic()
            recent_window = 60.0
            recent_completions = sum(
                1 for ts in self._completion_timestamps if (now - ts) <= recent_window
            )
            elapsed_total = max(1.0, now - self._start_time)
            throughput_per_sec = (
                recent_completions / min(elapsed_total, recent_window)
                if recent_completions
                else 0.0
            )

            workers_list = [
                {
                    "worker_id": w.worker_id,
                    "status": w.status,
                    "processed_count": w.processed_count,
                    "failed_count": w.failed_count,
                    "retry_count": w.retry_count,
                    "current_call_id": w.current_call_id,
                    "last_heartbeat_age_s": round(max(0.0, time.time() - w.last_heartbeat_ts), 2),
                }
                for w in self.workers.values()
            ]

            return {
                "uptime_seconds": round(elapsed_total, 2),
                "calls_received_session": self.calls_received,
                "calls_audited_session": self.calls_audited,
                "calls_failed_session": self.calls_failed,
                "calls_quarantined_session": self.calls_quarantined,
                "duplicates_prevented": self.duplicates_prevented,
                "retries_total": self.retries_total,
                "dlq_total": self.dlq_total,
                "avg_latency_ms": round(avg_ms, 2),
                "p95_latency_ms": round(p95_ms, 2),
                "p99_latency_ms": round(p99_ms, 2),
                "throughput_calls_per_sec": round(throughput_per_sec, 2),
                "workers": workers_list,
            }
