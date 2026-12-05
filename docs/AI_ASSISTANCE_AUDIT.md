# AI Assistance Audit Log

## 1. AI Tools & Utilities Actually Used
- **Antigravity AI Coding Assistant (Google Gemini)**: Used for architecture scaffolding, FastAPI/SQLAlchemy backend implementation, React + TypeScript frontend design, test suite authoring, and documentation drafting.
- **Verification Toolchain**: Pytest 9.2.0 (`pytest-asyncio`), SQLAlchemy 2.1.10 (`aiosqlite` / `asyncpg`), `fakeredis` 2.41.0, TypeScript 5.7.2, Vite 6.0.5, Docker, and `scripts/run_benchmarks.py`.

## 2. Genuine Defects & Incorrect Assumptions Diagnosed During Development

### Incident 1: Unprotected `session.flush()` Race in Idempotent Ingestion
- **What AI-Generated Logic Got Wrong**: In `src/ingestion/service.py`, `try...except IntegrityError` wrapped `await session.commit()` but left `await session.flush()` above it unprotected.
- **How Discovered / Test That Exposed It**: Running `tests/invariants/test_all_invariants.py::test_invariant_3_idempotency_under_sequential_and_concurrent_requests` with 6 concurrent coroutines submitting identical `idempotency_key` values failed with `sqlalchemy.exc.IntegrityError: UNIQUE constraint failed: calls.idempotency_key` at `flush()`.
- **Code Changed & Verification**: Moved `session.add(call_record)`, `await session.flush()`, child `UtteranceRecord` inserts, and `await session.commit()` inside the `try...except IntegrityError` block with `await session.rollback()` followed by re-querying the winning row. Re-ran `test_invariant_3` and observed clean deduplication (`1` created, `5` duplicates).

### Incident 2: Regex Word-Boundary Tail Bug in `POL-FIN-002`
- **What AI-Generated Logic Got Wrong**: In `src/policy_engine/default_policies.yaml`, the `POL-FIN-002` pattern placed `\s+` outside the optional trailing modifier group (`no\s+(?:charges|fees|...)\s+(?:at\s+all|whatsoever|ever)?\b`), requiring whitespace even when the noun ended at punctuation.
- **How Discovered / Test That Exposed It**: `tests/unit/test_policy_engine.py::test_canonical_case_4_misleading_fee_claim` failed with `assert 0 == 1` on `"There are absolutely no charges."`.
- **Code Changed & Verification**: Moved `\s+` inside the optional group and placed `\b` immediately after the noun alternation (`\bno\s+(?:charges|fees|processing\s+fees|hidden\s+fees|costs)\b(?:\s+(?:at\s+all|whatsoever|ever))?`). Re-ran `test_canonical_case_4` and observed `POL-FIN-002` (`HIGH`) match cleanly.

### Incident 3: Missing `pythonpath = ["."]` Under Direct `pytest` Execution
- **What AI-Generated Logic Got Wrong**: `pyproject.toml` omitted `pythonpath = ["."]` under `[tool.pytest.ini_options]`, assuming invocations would always use `python -m pytest`.
- **How Discovered / Test That Exposed It**: Running `pytest -v` inside the Python 3.12 Linux container failed collection of `tests/performance/test_performance_smoke.py` with `ModuleNotFoundError: No module named 'scripts'`.
- **Code Changed & Verification**: Added `pythonpath = ["."]` to `pyproject.toml` and verified direct `pytest.exe -v` collected and passed all 40 tests.

### Incident 4: Benchmark Latency Scope Mismatch
- **What AI-Generated Logic Got Wrong**: `scripts/load_test.py` originally reported only `AuditRecord.processing_duration_ms` (pure evaluation CPU time `~0.16 ms`) alongside end-to-end throughput (`~20 calls/s`), omitting queue wait and SQLite commit time, and exited before the final `queue.ack()` completed.
- **Code Changed & Verification**: Updated `scripts/load_test.py` to wait for `queue_depth == 0`, report true E2E latency (`evaluated_at - ingested_at`: avg `85.43 ms`, P95 `169.11 ms`) separately from eval-only CPU latency (`0.174 ms`), and align in-memory CPU latency (`0.2115 ms`) with `4,715.05 calls/sec` throughput.
