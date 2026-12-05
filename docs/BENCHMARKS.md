# VoiceGuard AI — Empirical Benchmarks & Scalability Analysis

## 1. Workload Math (100,000 Daily Calls)
- **Official Requirement Baseline**: $100,000\text{ calls/day} \div 86,400\text{ s/day} \approx 1.16\text{ calls/sec}$ average throughput.
- **Designed Stress-Test Peak Assumption**: A $10\times$ burst window ($\approx 11.6\text{ calls/sec}$ sustained peak, up to $\sim 50\text{ calls/sec}$ short bursts) is used as a designed engineering stress target, not an official Yubi threshold.
- **Burst & Backlog Handling**: FastAPI ingestion writes `CallRecord` (`PENDING`) and enqueues to Redis Streams (`XADD`) / `InMemoryReliableQueue` asynchronously, decoupling client response time from worker processing. Workers scale concurrently (`AuditWorkerPool`), retry transient errors up to `QUEUE_MAX_RETRIES`, and route exhausted jobs to the Dead-Letter Queue (`dead_letter_jobs` + DLQ stream).
- **Database Indexing Strategy**: Composite indexes on `calls(agent_id, status)`, `calls(ingested_at, status)`, `audits(overall_risk_level, evaluated_at)`, `audits(agent_id, overall_risk_level)`, and `violations(severity, review_status)`.

---

## 2. Measured Environment & Command
- **Command**: `.\.venv\Scripts\python.exe -m scripts.run_benchmarks`
- **Python**: `3.14.7`
- **OS / CPU**: `Windows-11-10.0.26300-SP0`, `AMD64 Family 23 Model 104 Stepping 1, AuthenticAMD`, `16` logical CPUs
- **Evaluation Mode**: `deterministic` (Layer 1 regex + negation guards + multi-turn disclosure rules + risk scoring)
- **Source Artifact**: `benchmark_results.json`

---

## 3. Actual Measured Results

### A. Full End-to-End Pipeline (`sqlite+aiosqlite` WAL `NullPool` + `InMemoryReliableQueue` + 8 Workers)
Measures per-call end-to-end latency from `CallRecord.ingested_at` to `AuditRecord.evaluated_at` (including queue wait, worker DB fetch, evaluation, and SQLite commit), alongside evaluation-only CPU latency (`SafetyEvaluationOrchestrator.evaluate()`):

| Target Calls | Persisted / Completed | Total Wall Time (s) | Throughput (calls/s) | Avg E2E Latency (ms) | P95 E2E Latency (ms) | P99 E2E Latency (ms) | Avg Eval-Only (ms) | P95 Eval-Only (ms) | Failures / Duplicates / Backlog |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 1,000 | 1,000 / 1,000 | 66.165 | 15.11 | 85.43 | 169.11 | 267.75 | 0.174 | 0.286 | 0 / 0 / 0 |

### B. In-Memory Evaluation Engine Only (No Database, No Queue, 1 Worker)
Measures pure per-call CPU processing (`ConversationProcessor.process()` + `SafetyEvaluationOrchestrator.evaluate()`):

| Target Calls | Completed | Total Wall Time (s) | Throughput (calls/s) | Avg Full CPU Latency (ms) | P95 Full CPU Latency (ms) | P99 Full CPU Latency (ms) | Avg Eval-Only (ms) | Failures |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 10,000 | 10,000 | 2.663 | 3,755.35 | 0.2656 | 0.6775 | 1.1014 | 0.144 | 0 |
| 100,000 | 100,000 | 21.209 | 4,715.05 | 0.2115 | 0.4698 | 0.8636 | 0.1142 | 0 |

### Observations & Honest Limitations
- **Why E2E latency (`85.43 ms`) differs from Eval-Only latency (`0.174 ms`)**: Over 99% of local pipeline latency is SQLite `NullPool` connection open/close and Windows NTFS WAL commit serialization—not safety rule evaluation.
- **PostgreSQL + Redis Not Benchmarked Locally**: Both `Dockerfile` (`python:3.12-slim`) and `frontend/Dockerfile` built cleanly and `docker compose config` validated, but live multi-container `docker compose up` benchmarks against PostgreSQL 16 and Redis 7 were not executed because existing local containers (`repox-backend`, `repox-postgres`) occupied ports `8000` and `5432`.
