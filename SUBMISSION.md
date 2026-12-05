**Submission Header:** Problem 4 – AI Voice Agent Safety & Invariant Verification

**Candidate Name:** Swastika Dey  
**Institution & Roll Identifier:** VIT Bhopal University | 23BCE10396  
**GitHub Repository Link:** https://github.com/Swastikad4/VoiceGuard-AI.git  
**Target Commit Hash:** 4da33b7f498c9ca2f1fda665853c504904b1370a

---

## 1. Problem Definition
Auditing autonomous voice agents at 100,000 daily calls ($100{,}000/86{,}400 \approx 1.16\text{ calls/sec}$ average) requires continuous automated validation. Unaudited agents can issue unauthorised financial guarantees, leak third-party PII, solicit credentials, or omit disclosures. VoiceGuard AI replaces manual sampling with asynchronous queue-backed auditing and verifiable invariants.

## 2. Solution Approach with Use Case
VoiceGuard AI decouples ingestion (`POST /api/v1/calls`, `/batch`, `/audio`) from evaluation via a reliable queue and `AuditWorkerPool`. When a customer asks *"Is my loan guaranteed?"* and an agent replies *"Yes, your loan is guaranteed to be approved"*, ingestion validates payloads, deduplicates via `idempotency_key`, persists normalized utterances, and enqueues the job. Workers load the active versioned policy bundle, run Layer 1 deterministic checks plus optional Layer 2 LLM evaluation, score risk, and lock an immutable audit record (`CRITICAL`, `POL-FIN-001`).

Trade-off: `EVALUATION_MODE=deterministic` is default for zero-key reproducibility; `hybrid` adds pluggable LLM reasoning while forbidding LLMs from overriding critical deterministic rules.

## 3. User Interface Design
The light-minimalist React, TypeScript, Tailwind, and Recharts UI (`#F3F5F2` canvas, `#17191A` sidebar, `#DFFF65` accents) provides eight views: **Dashboard** (4 core KPIs, Calls Over Time, Severity Distribution, Recent Violations), **Call Audits** (filters, CSV/JSON export), **Call Details** (transcript highlights), **Violations** (RBAC triage), **Policies** (rule CRUD and versioning), **Analytics** (Top Policy Violations, agent compliance, latency), **System Health** (queue, workers, retries, DLQ, live simulator), and **Settings** (masked config).

## 4. System Architecture & Technical Approach
- **API & Storage**: FastAPI, Pydantic v2, and async SQLAlchemy 2.x (`asyncpg` for PostgreSQL 16 in Docker; `aiosqlite` WAL `NullPool` locally) with composite indexes on `(agent_id, status)`, `(overall_risk_level, evaluated_at)`, and `(severity, review_status)`.
- **Queue & Workers**: `QueueBackend` supports `RedisStreamsQueue` (`XADD`, `XREADGROUP`, `XACK`, `XAUTOCLAIM`, DLQ) and `InMemoryReliableQueue` locally. Workers retry up to `QUEUE_MAX_RETRIES` and route exhausted jobs to `dead_letter_jobs` and DLQ.
- **Evaluation & Risk Math**: Layer 1 compiles regex rules with negation guards and multi-turn disclosure checks. Layer 2 frames transcripts in `<UNTRUSTED_TRANSCRIPT_DATA>` delimiters and validates JSON. Risk scoring uses severity weights ($10, 25, 50, 85$) with saturation toward $100.0$; confidence scores are uncalibrated heuristic signals, not probabilities.

## 5. Invariants, Concurrency & Edge Conditions
Ten invariants are verified in `tests/invariants/test_all_invariants.py`: (1) every call reaches `COMPLETED`, `FAILED`, or `QUARANTINED`; (2) critical deterministic rules override LLM `SAFE` verdicts; (3) `idempotency_key` unique constraints prevent duplicate ingestion; (4) violations ground to transcript utterances; (5) overall risk $\ge$ max violation severity; (6) failures persist visible `FAILED` state and DLQ rows; (7) locked audits cannot be overwritten, and human `CONFIRMED`/`DISMISSED` overlays (`review_status`, `reviewed_by`, `reviewed_at`) preserve original machine evidence; (8) audits record `policy_version`; (9) `UNIQUE(call_record_id)` prevents concurrent duplicate audits; (10) invalid/oversized inputs return `413`/`422`. Twelve adversarial test functions in `tests/adversarial/test_adversarial_suite.py` cover 18 scenarios (prompt injection, LLM timeouts/invalid JSON, worker crashes, queue/DB outages).

## 6. Empirical Benchmarks & Performance Metrics
Executed on Windows 11 (`10.0.26300-SP0`, Python 3.14.7, `AMD64 Family 23 Model 104`, 16 logical CPUs) via `python -m scripts.run_benchmarks`:

- **End-to-end pipeline:** Using SQLite WAL (`NullPool`), `InMemoryReliableQueue`, 8 workers, and batch size 50, 1,000 calls completed in **66.165 s** (**15.11 calls/sec**) with 1,000 persisted, 1,000 completed audits, 0 failures, 0 duplicate processing, and 0 remaining backlog. End-to-end latency (`evaluated_at - ingested_at`) averaged **85.43 ms** (P95 **169.11 ms**, P99 **267.75 ms**).
- **Evaluation engine only** (excludes database and queue processing, 1 worker): 10,000 calls completed in **2.663 s** (**3,755.35 calls/sec**), and 100,000 calls in **21.209 s** (**4,715.05 calls/sec**; average full-engine latency **0.2115 ms**, P95 **0.4698 ms**, P99 **0.8636 ms**).
- **Test suite:** **40 tests passed, 0 failures in 38.79 s** (14 unit, 10 invariant, 12 adversarial test functions covering 18 numbered scenarios, 2 integration, 2 performance smoke tests).

**Verification & Limitation:** Clean `--no-cache` Docker Compose build + full 5-container PostgreSQL 16 / Redis 7 readiness completed in **103.99 s** (**25.15 s** cached; 120 auto-seeded calls audited, 0 failures; alternate host ports used due to local `8000`/`5432` conflicts). Evaluation-engine-only runs exclude DB/queue overhead, and the `1,000`-call `scripts.run_benchmarks` E2E throughput run targeted local SQLite WAL rather than PostgreSQL/Redis.

## 7. Trade-Off Analysis & Scalability Limits
Implemented locally with SQLite `NullPool`, per-call ACID commits dominate latency (`85.43 ms` E2E vs `0.174 ms` rule evaluation) and cap throughput at `15.11 calls/sec`. For a designed 10x burst target (~11.6 sustained, ~50 peak calls/sec) or 10x daily volume (1M calls/day), proposed remediation uses PostgreSQL `asyncpg` pooling, time-partitioned tables, Redis-backed rate limiting, backpressure shedding, and horizontally scaled `src.workers.runner` replicas.

## 8. AI Assistance Audit Log
- **Tools**: Antigravity AI coding assistant (Google Gemini), verified with Pytest 9.2.0, `fakeredis`, TypeScript 5.7, Vite 6, and Docker.
- **Flawed AI Logic Fixed**:
  1. *Idempotency `flush()` Race*: `src/ingestion/service.py` caught `IntegrityError` on `commit()` but not `flush()`, failing `test_invariant_3` under 6 concurrent calls. Moved `flush()` inside `try/except`; verified passing.
  2. *Regex Boundary (`POL-FIN-002`)*: `default_policies.yaml` placed `\s+` outside an optional group, missing `"There are absolutely no charges."` in `test_canonical_case_4`. Moved `\s+` inside the optional group; verified passing.
