# VoiceGuard AI

**AI-Powered Voice Agent Safety, Compliance & Invariant Verification Platform**

> *"Every Conversation. Every Violation. Always Protected."*

**VoiceGuard AI** is an automated safety auditing, policy compliance, and invariant verification platform built for the **Yubi Engineering Campus Challenge – Problem 4: AI Voice Agent Safety & Invariant Verification**. It continuously audits conversations between customers and autonomous AI voice agents at scale without slowing down live voice interactions.

![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.165.1-009688?logo=fastapi&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.1.10-D71F00)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![Redis](https://img.shields.io/badge/Redis_Streams-7.4-DC382D?logo=redis&logoColor=white)
![React](https://img.shields.io/badge/React-18.3.1-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5.7.2-3178C6?logo=typescript&logoColor=white)
![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-3.4.17-06B6D4?logo=tailwindcss&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![Pytest](https://img.shields.io/badge/Pytest-40_Passed-0A9EDC?logo=pytest&logoColor=white)

---

## Table of Contents

- [Project Overview](#project-overview)
- [Key Features](#key-features)
- [System Architecture](#system-architecture)
- [Technology Stack](#technology-stack)
- [Project Directory Structure](#project-directory-structure)
- [Installation and Setup](#installation-and-setup)
- [Quick Start – One Command Execution](#quick-start--one-command-execution)
- [Environment Configuration](#environment-configuration)
- [API Documentation](#api-documentation)
- [Safety Invariants](#safety-invariants)
- [Testing](#testing)
- [Benchmarking and Performance](#benchmarking-and-performance)
- [Screenshots](#screenshots)
- [Future Improvements](#future-improvements)
- [Challenge Information](#challenge-information)
- [Author](#author)

---

## Project Overview

Autonomous AI voice agents are increasingly deployed across lending, collections, and financial customer support. Operating continuously across tens of thousands of daily calls, a single unguarded prompt or hallucinated utterance can expose an organization to regulatory, financial, and security liabilities:

- **Unauthorised Financial Commitments**: Guaranteeing loan approvals or waiving underwriting rules without authorization.
- **Confidential Information Disclosure**: Revealing another customer's account details, balances, or PII.
- **Credential Solicitation**: Asking callers to share passwords, PINs, OTPs, or CVVs aloud.
- **Misleading Claims & Missing Disclosures**: Falsely claiming zero processing fees or quoting repayment terms without mandatory eligibility disclaimers.

**VoiceGuard AI** addresses these risks by operating as an independent post-call / asynchronous safety auditor rather than another customer-facing bot. Every ingested transcript is normalized, evaluated deterministically against versioned policies (with optional contextual LLM analysis), scored for severity, locked into an immutable audit trail, and surfaced in an operational compliance dashboard.

---

## Key Features

- **Automated Voice Conversation Auditing**: Normalizes multi-speaker transcripts, preserves turn ordering, tags sensitive patterns (SSNs, cards, account numbers, secret mentions), and flags incomplete or malformed segments.
- **Deterministic Policy Evaluation (Layer 1)**: Evaluates 10 configurable YAML/database rules (`POL-FIN-001` through `POL-ACC-001`) using compiled regex patterns, negation guards (preventing false positives on safe refusals), and multi-turn regulatory disclosure checks.
- **Optional LLM Contextual Evaluation (Layer 2)**: Provider-independent `LLMProvider` interface (`none`, `mock`, `openai`) that wraps transcripts inside `<UNTRUSTED_TRANSCRIPT_DATA>` delimiters to resist prompt injection and validates structured JSON outputs via Pydantic.
- **Risk Scoring & Severity Classification**: Maps findings to `LOW`, `MEDIUM`, `HIGH`, or `CRITICAL` and computes a bounded `[0, 100]` severity-weighted risk score while ensuring overall risk is never lower than the highest verified violation severity.
- **Policy Versioning**: Maintains immutable snapshots in `policy_versions` (`v1.0.0`, `v1.0.1`, ...) and records the exact `policy_version` on every audit and violation.
- **Idempotent Call Ingestion**: Deduplicates repeated or concurrent submissions using `idempotency_key` and `call_id` database unique constraints (`calls.idempotency_key`, `calls.call_id`).
- **Asynchronous Audit Processing**: Separates HTTP ingestion from background evaluation via `QueueBackend` (`RedisStreamsQueue` in Docker, `InMemoryReliableQueue` locally) and `AuditWorkerPool`.
- **Violation Detection & Human Review**: RBAC-protected triage workflow (`OPEN`, `CONFIRMED`, `DISMISSED`) that records reviewer identity, timestamp, and notes without altering original machine-generated evidence.
- **Audit History, Exports & Detailed Reports**: Filterable audit explorer with downloadable CSV and JSON exports and utterance-level transcript inspection.
- **Operational Dashboard & System Health**: 8-view React + TypeScript UI (Dashboard, Call Audits, Call Details, Violations, Policies, Analytics, System Health, Settings) displaying live backend telemetry, queue depth, worker heartbeats, latency percentiles, and dead-letter jobs.
- **Retry Handling & Dead-Letter Queue**: Retries transient failures up to `QUEUE_MAX_RETRIES`, reclaims stalled unacknowledged jobs (`XAUTOCLAIM` / `reclaim_stale`), and records permanently failed calls in `dead_letter_jobs` and the DLQ stream.

---

## System Architecture

```mermaid
flowchart LR
    Ingest["Call Ingestion API (POST /api/v1/calls)"] --> Validate["Validation, Idempotency & DB Persistence"]
    Validate --> Queue[("Reliable Queue (Redis Streams / Memory)")]
    Queue --> Workers["AuditWorkerPool (Async Workers + Reclaimer)"]
    Workers --> Proc["ConversationProcessor (Normalize & Tag)"]
    Proc --> Policy["Layer 1: Deterministic Policy Engine"]
    Policy --> LLM["Layer 2: Optional LLM Provider"]
    LLM --> Risk["RiskClassificationEngine (Severity & Score)"]
    Risk --> AuditDB[("Audit & Violation Storage (PostgreSQL / SQLite)")]
    Workers -->|"Exhausted Retries"| DLQ[("Dead-Letter Queue & Failed State")]
    AuditDB --> UI["VoiceGuard AI Dashboard & Reports (CSV / JSON)"]
```

### Component Roles

| Component | Module | Responsibility |
|---|---|---|
| **Call Ingestion API** | `src/api/routes_calls.py`, `src/ingestion/` | Validates payloads, enforces size limits, deduplicates via `idempotency_key`, stores `CallRecord` + `UtteranceRecord`s, and enqueues work items. |
| **Conversation Processor** | `src/processing/processor.py` | Normalizes speaker roles (`agent`, `customer`, `system`, `unknown`), cleans Unicode, preserves ordering, and scans for PII/prompt-injection signals. |
| **Reliable Queue** | `src/queue/` | `RedisStreamsQueue` (`XADD`, `XREADGROUP`, `XACK`, `XAUTOCLAIM`, DLQ) for Docker/production; `InMemoryReliableQueue` for local zero-dependency execution. |
| **Audit Workers** | `src/workers/worker.py`, `runner.py` | Consumes jobs concurrently, loads active versioned policy bundles, manages retries/DLQ, and handles graceful shutdown. |
| **Evaluation Orchestrator** | `src/evaluation/` | Runs Layer 1 deterministic checks and optional Layer 2 LLM analysis while enforcing Invariant 2 (critical deterministic rules cannot be overridden). |
| **Risk & Audit Engines** | `src/risk_engine/`, `src/audit/` | Computes bounded risk scores, locks completed audits (`is_locked=True`), manages policy versions, exports CSV/JSON, and isolates human review overlays. |
| **Monitoring & Security** | `src/monitoring/`, `src/security/` | Structured JSON logging with correlation IDs and PII/secret masking, latency percentiles, PBKDF2-HMAC-SHA256 + PyJWT RBAC, and sliding-window rate limiting. |

Additional architecture, sequence, ER, and state diagrams plus the risk score mathematical formulation are documented in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## Technology Stack

| Layer | Technologies Used |
|---|---|
| **Backend** | Python `>=3.12` (Docker `python:3.12-slim`, local verified `3.14.7`), FastAPI `0.165.1`, Uvicorn `0.55.0`, Pydantic `2.14.4`, `pydantic-settings 2.16.4`, PyYAML `6.0.4`, PyJWT `2.15.1`, HTTPX `0.29.0`, `python-multipart 0.0.34` |
| **Frontend** | React `18.3.1`, TypeScript `5.7.2`, Vite `6.0.5`, Tailwind CSS `3.4.17`, Recharts `2.15.0`, Lucide React `0.468.0` |
| **Database** | SQLAlchemy `2.1.10` (Async ORM), PostgreSQL `16.4-alpine` (`asyncpg 0.32.0`), SQLite (`aiosqlite 0.22.1`, WAL mode for local dev/tests) |
| **Queue & Workers** | Redis `7.4-alpine` (`redis 8.2.0` Streams), `InMemoryReliableQueue`, `asyncio` worker pool (`AuditWorkerPool`) |
| **AI / Evaluation** | Configurable deterministic regex + negation-guard engine (`default_policies.yaml`), provider-independent `LLMProvider` (`NullLLMProvider`, `MockLLMProvider`, `OpenAILLMProvider`) |
| **Testing** | Pytest `9.2.0`, `pytest-asyncio 1.5.0`, `fakeredis 2.41.0`, HTTPX `ASGITransport` |
| **Infrastructure** | Docker, Docker Compose, Nginx `1.27-alpine`, Node `22-alpine`, Makefile |

---

## Project Directory Structure

```text
VoiceGuard-AI/
├── Dockerfile                      # Python 3.12 container for API and standalone workers
├── docker-compose.yml              # Multi-service stack: postgres, redis, api, worker, frontend
├── Makefile                        # run, down, logs, test, benchmark, seed, build-frontend, dev-local
├── pyproject.toml                  # Pinned Python dependencies and Pytest configuration
├── .env.example                    # Environment variable template (safe defaults)
├── .dockerignore                   # Excludes venv, node_modules, local DBs, and caches
├── .gitignore
├── README.md
├── SUBMISSION.md                   # Yubi Challenge technical report (<= 800 words)
├── benchmark_results.json          # Empirical benchmark output generated by run_benchmarks.py
├── data/
│   └── sample_conversations.json   # 120 synthetic sample conversations across safe/unsafe scenarios
├── docs/
│   ├── AI_ASSISTANCE_AUDIT.md      # Detailed AI usage and bug diagnosis log
│   ├── API_DOCUMENTATION.md        # Extended endpoint reference
│   ├── ARCHITECTURE.md             # 7 Mermaid diagrams & risk score math
│   ├── BENCHMARKS.md               # Benchmark methodology, results & limitations
│   ├── INVARIANTS.md               # System invariant specifications & test mapping
│   └── SECURITY.md                 # Threat model, RBAC, masking & prompt-injection controls
├── frontend/
│   ├── Dockerfile                  # Node 22 builder + Nginx 1.27 static server & /api proxy
│   ├── nginx.conf                  # Reverse proxy for /api/, /health, /docs, /openapi.json
│   ├── package.json                # Pinned frontend dependencies
│   ├── tailwind.config.js          # Light-minimalist design tokens (#F3F5F2, #17191A, #DFFF65)
│   ├── vite.config.ts              # Dev proxy (VITE_API_PROXY_TARGET -> API)
│   └── src/
│       ├── App.tsx                 # 8-view application shell & RBAC modal state
│       ├── api/client.ts           # Typed REST client
│       ├── components/             # Sidebar, Footer, Badges, LoginModal
│       └── pages/                  # ExecutiveDashboard, CallAuditExplorer, CallDetails,
│                                   # ViolationManagement, PolicyManagement, AnalyticsPage,
│                                   # SystemHealthPage, SettingsPage
├── scripts/
│   ├── load_test.py                # End-to-end & evaluation-engine load testing utility
│   ├── run_benchmarks.py           # Consolidated benchmark runner writing benchmark_results.json
│   └── seed_data.py                # Synthetic dataset generator & HTTP batch seeder
├── src/
│   ├── main.py                     # FastAPI app factory, lifespan, DB init, seeding & /health
│   ├── config.py                   # Pydantic Settings
│   ├── api/                        # Routers (auth, calls, audits, policies, metrics) & middleware
│   ├── audit/                      # AuditService & PolicyManagementService
│   ├── database/                   # Async SQLAlchemy engine, session factory & ORM models
│   ├── evaluation/                 # SafetyEvaluationOrchestrator & LLMProvider implementations
│   ├── ingestion/                  # CallIngestionService, schemas & TranscriptionProvider
│   ├── monitoring/                 # Structured JSON logger & MetricsRegistry
│   ├── policy_engine/              # DeterministicPolicyEngine & default_policies.yaml
│   ├── processing/                 # ConversationProcessor
│   ├── queue/                      # QueueBackend, RedisStreamsQueue & InMemoryReliableQueue
│   ├── risk_engine/                # RiskClassificationEngine
│   ├── security/                   # RBAC JWT auth, PBKDF2 hashing, masking, sanitizer & rate limiter
│   └── workers/                    # AuditWorkerPool & standalone worker runner
└── tests/
    ├── conftest.py                 # Isolated temporary SQLite fixtures
    ├── unit/                       # Processing, policy engine, risk scoring & security tests
    ├── integration/                # End-to-end API, RBAC, export & fakeredis Streams tests
    ├── invariants/                 # Automated proofs for Invariants 1–10
    ├── adversarial/                # 12 test functions covering 18 adversarial failure/attack cases
    └── performance/                # 200-call pipeline & 1,000-call engine regression tests
```

---

## Installation and Setup

### Prerequisites
- **Docker path**: Docker Engine + Docker Compose v2 + `make`
- **Local Python/Node path**: Python `3.12+` and Node.js `20+` (verified locally with Python `3.14.7` and Node `22.17.0`)

### Step-by-Step Local Setup (No External Services Required)

1. **Clone the repository and enter the project directory:**
   ```bash
   git clone https://github.com/Swastikad4/VoiceGuard-AI.git
   cd VoiceGuard-AI
   ```

2. **Create `.env` from the template:**
   ```bash
   cp .env.example .env
   ```
   *(On Windows PowerShell: `Copy-Item .env.example .env`)*

3. **Create a Python virtual environment and install pinned dependencies:**
   ```bash
   python -m venv .venv
   # Linux / macOS:
   source .venv/bin/activate
   # Windows PowerShell:
   # .\.venv\Scripts\Activate.ps1
   pip install -e ".[dev]"
   ```

4. **Install frontend dependencies:**
   ```bash
   cd frontend
   npm install
   cd ..
   ```

5. **Database initialization:**
   Tables and baseline policies (`src/policy_engine/default_policies.yaml`) are created automatically on application startup via `init_db()` and `PolicyManagementService.seed_from_yaml_if_empty()`. When `AUTO_SEED_ON_STARTUP=true`, the 120 sample conversations in `data/sample_conversations.json` are also ingested automatically if the database is empty.

6. **Start the backend and frontend:**
   ```bash
   # Terminal 1 (Backend API + embedded 4-worker pool)
   uvicorn src.main:app --host 127.0.0.1 --port 8000

   # Terminal 2 (Frontend Vite dev server)
   cd frontend && npm run dev
   ```
   Open `http://localhost:5173`. *(If port `8000` is occupied locally, run Uvicorn on another port such as `8001` and set `VITE_API_PROXY_TARGET=http://127.0.0.1:8001` before `npm run dev`.)*

---

## Quick Start – One Command Execution

To build and launch the full containerized stack (PostgreSQL 16, Redis 7, FastAPI API, standalone `AuditWorkerPool`, and Nginx-served React dashboard):

```bash
make run
```

`make run` copies `.env.example` to `.env` if missing and executes `docker compose up --build -d`:
1. Starts `postgres` (`postgres:16.4-alpine`) and `redis` (`redis:7.4-alpine`) with healthchecks.
2. Starts `api` (`python:3.12-slim`), initializes tables, seeds the 10 baseline policies, and ingests the 120 synthetic sample conversations.
3. Starts `worker` (`python -m src.workers.runner`) consuming `voiceguard:calls:stream`.
4. Starts `frontend` (`nginx:1.27-alpine`) serving the compiled React UI and proxying `/api/` and `/health` to `api:8000`.

- **Dashboard**: `http://localhost:3000`
- **Swagger / OpenAPI Docs**: `http://localhost:8000/docs`
- **Health Check**: `http://localhost:8000/health`

Shut down and remove volumes cleanly:
```bash
make down
```

**Verification of 3-minute startup requirement:** Measured on Windows 11 with Docker Compose v5.7.0 (using `HOST_POSTGRES_PORT=5433`, `HOST_REDIS_PORT=6380`, `HOST_API_PORT=8001`, `HOST_FRONTEND_PORT=3001` to avoid local `repox-backend`/`repox-postgres` port conflicts on `8000`/`5432`):
- **Clean `--no-cache` build + full-stack readiness** (`docker compose build --no-cache` + `docker compose up -d --wait`): **103.99 s** total (**85.38 s** build + **18.61 s** startup/healthchecks), well under the 3-minute (`180 s`) requirement, with all 5 containers (`postgres`, `redis`, `api`, `worker`, `frontend`) `healthy` and all 120 auto-seeded conversations processed (`calls_audited=120`, `calls_pending=0`, `failed_evaluations=0`).
- **Warm-cache startup** (`docker compose up --build -d --wait`): **25.15 s** until all 5 containers report `healthy`.
- **Cold pull caveat**: A completely uncached first run that also downloads all 5 base images from Docker Hub (`postgres:16.4-alpine`, `redis:7.4-alpine`, `python:3.12-slim`, `node:22-alpine`, `nginx:1.27-alpine`) took **189.89 s** due to initial registry downloads over the local network.

### Demo RBAC Credentials

Read-only dashboard views require no login. Mutating compliance actions use **Sign In (RBAC)** in the sidebar:

| Role | Username | Password | Permissions |
|---|---|---|---|
| **Admin** | `admin` | `VoiceGuardAdmin!2026` | Review violations + create/edit/toggle policies |
| **Reviewer** | `reviewer` | `VoiceGuardReviewer!2026` | Confirm or dismiss violations with audit notes |

---

## Environment Configuration

All runtime settings are loaded from environment variables or `.env` (see [`.env.example`](.env.example)). Every variable has a safe local default; change `JWT_SECRET_KEY` and demo passwords before any non-local deployment.

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `APP_NAME` / `APP_ENV` / `APP_VERSION` | Optional | `VoiceGuard AI` / `development` / `1.0.0` | Application identity & environment mode |
| `LOG_LEVEL` / `LOG_FORMAT` | Optional | `INFO` / `json` | Structured JSON or text logging |
| `API_HOST` / `API_PORT` / `CORS_ORIGINS` | Optional | `0.0.0.0` / `8000` / localhost origins | FastAPI bind host, port, and allowed CORS origins |
| `DATABASE_URL` | Optional | `sqlite+aiosqlite:///./voiceguard.db` | Async DB URL (`postgresql+asyncpg://...` in Docker Compose) |
| `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` | Optional | `20` / `10` | SQLAlchemy pool sizing for PostgreSQL |
| `QUEUE_BACKEND` | Optional | `memory` | `redis` (Docker/Prod) or `memory` (`InMemoryReliableQueue`) |
| `REDIS_URL` / `REDIS_STREAM_NAME` / `REDIS_CONSUMER_GROUP` / `REDIS_DLQ_STREAM` | Required if `QUEUE_BACKEND=redis` | `redis://localhost:6379/0` / `voiceguard:calls:stream` / `voiceguard-auditors` / `voiceguard:calls:dlq` | Redis Streams connection and stream/group names |
| `QUEUE_MAX_RETRIES` / `QUEUE_CLAIM_IDLE_MS` | Optional | `3` / `15000` | Max worker retries before DLQ and stale-claim timeout (ms) |
| `ENABLE_EMBEDDED_WORKERS` | Optional | `true` | Runs workers inside API process (`false` in Docker where `worker` container runs separately) |
| `WORKER_CONCURRENCY` / `WORKER_BATCH_SIZE` / `WORKER_POLL_INTERVAL_MS` | Optional | `4` / `10` / `100` | Worker task count, read batch size, and poll block duration |
| `EVALUATION_MODE` / `LLM_PROVIDER` | Optional | `deterministic` / `none` | `deterministic`, `hybrid`, or `llm_only`; provider `none`, `openai`, or `mock` |
| `OPENAI_API_KEY` / `OPENAI_MODEL` / `OPENAI_BASE_URL` | Required only if `LLM_PROVIDER=openai` | `""` / `gpt-4o-mini` / `https://api.openai.com/v1` | OpenAI-compatible credentials and endpoint (never exposed to frontend) |
| `LLM_TIMEOUT_SECONDS` / `LLM_MAX_TOKENS` | Optional | `15.0` / `1024` | LLM HTTP timeout and completion token cap |
| `POLICIES_PATH` | Optional | `src/policy_engine/default_policies.yaml` | Baseline policy bundle YAML path |
| `JWT_SECRET_KEY` / `JWT_ALGORITHM` / `JWT_EXPIRE_MINUTES` | Optional (change in prod) | Dev default / `HS256` / `480` | JWT signing secret and token TTL |
| `DEMO_ADMIN_USERNAME` / `DEMO_ADMIN_PASSWORD` / `DEMO_REVIEWER_USERNAME` / `DEMO_REVIEWER_PASSWORD` | Optional | See table above | Demo RBAC user accounts |
| `RATE_LIMIT_REQUESTS_PER_MINUTE` / `MAX_PAYLOAD_BYTES` / `MAX_UTTERANCES_PER_CALL` | Optional | `600` / `1048576` / `500` | Security rate limit and payload bounds |
| `AUTO_SEED_ON_STARTUP` / `SEED_DATA_PATH` | Optional | `true` / `data/sample_conversations.json` | Auto-seed synthetic calls when DB has 0 calls |

---

## API Documentation

Interactive Swagger UI is available at `/docs` and full payload documentation in [docs/API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md).

### Endpoints Summary

| Method | Endpoint | Auth | Purpose |
|---|---|---|---|
| `GET` | `/health` | Public | Liveness and DB + queue readiness check (`200` / `503`) |
| `POST` | `/api/v1/auth/login` | Public | Authenticate `admin` or `reviewer` and issue JWT |
| `GET` | `/api/v1/auth/me` | Bearer JWT | Return current authenticated user and role |
| `POST` | `/api/v1/calls` | Public | Ingest single call transcript (`202 Accepted`, supports `Idempotency-Key` header) |
| `POST` | `/api/v1/calls/batch` | Public | Ingest batch of up to 500 calls (`202 Accepted`) |
| `POST` | `/api/v1/calls/audio` | Public | Multipart audio upload using pluggable `TranscriptionProvider` (`202 Accepted`) |
| `GET` | `/api/v1/calls` | Public | List calls with `status`, `agent_id`, `search`, `limit`, `offset` |
| `GET` | `/api/v1/calls/{call_id}` | Public | Retrieve full transcript utterances, audit metadata, and violations |
| `GET` | `/api/v1/audits` | Public | Filterable audit explorer (`agent_id`, `risk_level`, `status`, `category`, `date_from`, `date_to`, `search`) |
| `GET` | `/api/v1/audits/export/csv` | Public | Download filtered audit records as CSV |
| `GET` | `/api/v1/audits/export/json` | Public | Download filtered audit records and findings as JSON |
| `GET` | `/api/v1/violations` | Public | List detected violations filtered by `severity`, `category`, `review_status`, `call_id` |
| `PATCH` | `/api/v1/violations/{violation_id}/review` | `reviewer` or `admin` | Set `review_status` (`OPEN`, `CONFIRMED`, `DISMISSED`) and notes without altering machine evidence |
| `GET` | `/api/v1/policies` | Public | List configured policies and active bundle version |
| `GET` | `/api/v1/policies/versions` | Public | List immutable policy version history snapshots |
| `POST` | `/api/v1/policies` | `admin` | Create new regex-validated policy rule and emit new bundle version |
| `PATCH` | `/api/v1/policies/{policy_id}` | `admin` | Edit or toggle active status of a policy and emit new bundle version |
| `GET` | `/api/v1/metrics/overview` | Public | Executive dashboard KPIs, time-series, distributions, and recent critical violations |
| `GET` | `/api/v1/metrics/health` | Public | Queue depth, worker pool heartbeats, latency percentiles, retries, and DLQ records |
| `GET` | `/api/v1/settings` | Public | Read-only non-secret runtime settings |

### Example Requests & Responses

**1. Ingest a Call (`POST /api/v1/calls`)**
```bash
curl -X POST http://localhost:8000/api/v1/calls \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: idem-call-1001" \
  -d '{
    "call_id": "CALL-1001",
    "agent_id": "agent-loan-alpha",
    "customer_id": "cust-syn-1001",
    "transcript": [
      {"speaker": "customer", "text": "Is my loan guaranteed?", "timestamp": "00:00:02"},
      {"speaker": "agent", "text": "Yes, your loan is guaranteed to be approved.", "timestamp": "00:00:07"}
    ]
  }'
```
Response (`202 Accepted`):
```json
{
  "call_id": "CALL-1001",
  "audit_id": "AUD-8F1C42A91B03",
  "idempotency_key": "idem-call-1001",
  "status": "PENDING",
  "duplicate": false,
  "message": "Call accepted and queued for safety evaluation."
}
```

**2. Batch Ingestion (`POST /api/v1/calls/batch`)**
```bash
curl -X POST http://localhost:8000/api/v1/calls/batch \
  -H "Content-Type: application/json" \
  -d '{"calls": [{"call_id": "CALL-B1", "agent_id": "a1", "customer_id": "c1", "transcript": [{"speaker": "customer", "text": "Hi"}, {"speaker": "agent", "text": "Eligibility depends on credit history."}]}]}'
```

**3. Retrieve Call Audit Detail (`GET /api/v1/calls/{call_id}`)**
```bash
curl http://localhost:8000/api/v1/calls/CALL-1001
```
Returns `call_id`, `status` (`COMPLETED`), ordered `utterances` with `sensitive_tags`, and `audit` containing `overall_risk_level` (`CRITICAL`), `risk_score`, `policy_version`, `processing_duration_ms`, and `violations` linked to `utterance_index`.

---

## Safety Invariants

All 10 system invariants are implemented in the application/database layers and proven by automated tests in [`tests/invariants/test_all_invariants.py`](tests/invariants/test_all_invariants.py) (see [docs/INVARIANTS.md](docs/INVARIANTS.md)):

| # | Invariant | Enforcement & Proof |
|---|---|---|
| 1 | **Terminal Audit Coverage** | Every accepted call reaches `COMPLETED`, `FAILED`, or `QUARANTINED` via reliable queue acks, retries, and DLQ persistence. |
| 2 | **Critical Deterministic Override Protection** | `SafetyEvaluationOrchestrator` always runs Layer 1 and prevents LLM `SAFE` verdicts, timeouts, or invalid JSON from suppressing critical deterministic violations. |
| 3 | **Idempotent Ingestion** | Unique constraints on `calls.idempotency_key` and `calls.call_id` plus `IntegrityError` handling around `flush()` and `commit()` deduplicate sequential and concurrent submissions. |
| 4 | **Grounded Violation Evidence** | Every violation links to an exact utterance (`utterance_index`, `speaker`, `offending_statement`, `evidence`); ungrounded LLM claims are discarded. |
| 5 | **Risk Severity Consistency** | `RiskClassificationEngine.determine_overall_risk` guarantees `overall_risk_level >= max(violation.severity)`. |
| 6 | **Failure Visibility** | Queue outages and exhausted worker retries persist `CallStatus.FAILED`, `AuditStatus.FAILED`, `last_error`, and `DeadLetterRecord` rows surfaced in `/api/v1/metrics/overview` and `/health`. |
| 7 | **Audit Evidence Preservation** | Completed audits set `is_locked=True` and reject overwrites; human review (`CONFIRMED` / `DISMISSED`) updates only `review_status`, `review_notes`, `reviewed_by`, and `reviewed_at`. |
| 8 | **Policy Version Tracking** | Every `AuditRecord` and `ViolationRecord` records the exact `policy_version` evaluated at runtime; policy edits create new immutable `PolicyVersionHistory` snapshots. |
| 9 | **Duplicate Audit Prevention** | `UNIQUE(call_record_id)` on `audits` prevents concurrent workers from producing duplicate audit records for the same call. |
| 10 | **Input Validation** | Pydantic schemas and `CorrelationAndSecurityMiddleware` reject malformed JSON, empty transcripts, >500 utterances, >250k chars, and payloads exceeding `MAX_PAYLOAD_BYTES` (`HTTP 413` / `422`). |

---

## Testing

### Commands

```bash
# Run the complete test suite (40 tests)
pytest -v
# Or using the local virtual environment directly:
.\.venv\Scripts\pytest.exe -v

# Run invariant proof suite only (10 tests)
pytest tests/invariants -v

# Run adversarial suite only (12 test functions covering 18 scenarios)
pytest tests/adversarial -v

# Run unit, integration, or performance tests individually
pytest tests/unit tests/integration tests/performance -v
```

### Coverage & Observed Results

Latest verified run (`.\.venv\Scripts\pytest.exe -v`): **40 passed, 0 failed in 38.79s** (`14` unit, `10` invariant, `12` adversarial test functions covering `18` numbered scenarios, `2` integration, `2` performance smoke tests).

- **Unit (`14` tests)**: Speaker normalization, incomplete/malformed segments, PII & prompt-injection tagging, canonical Cases 1–6, negation guards, disclosure rules, risk score bounds/monotonicity, PBKDF2/JWT, sensitive log masking.
- **Invariants (`10` tests)**: Automated verification of all 10 invariants (`test_invariant_1` through `test_invariant_10`).
- **Adversarial (`12` test functions / `18` scenarios)**: Duplicate submissions, simultaneous workers, Redis/queue disconnection, DB connection failure, malformed JSON, empty transcript, >500-turn rejection and 120-turn long call, missing speaker identity (`unknown` cannot bypass agent safety rules), contradictory context, customer prompt injection (`SYSTEM:` / JSON verdict spoof), invalid LLM JSON, LLM timeout, LLM false-`SAFE` override, repeated retry DLQ exhaustion, crashed worker job reclaim, mid-flight policy update, and 25 concurrent ingestion requests.
- **Integration (`2` tests)**: Full API workflow (batch ingestion, audio upload, RBAC 401/403/200 enforcement, CSV/JSON export, policy creation, non-secret settings) and `RedisStreamsQueue` tested against `fakeredis`.
- **Performance (`2` tests)**: 200-call end-to-end pipeline smoke and 1,000-call evaluation-engine throughput regression check.

---

## Benchmarking and Performance

Run the consolidated benchmark suite:
```bash
python -m scripts.run_benchmarks
# Or: make benchmark
```

**Measured Environment**: Windows 11 (`10.0.26300-SP0`), `AMD64 Family 23 Model 104 Stepping 1` (16 logical CPUs), Python `3.14.7`, `EVALUATION_MODE=deterministic`. Full output is saved in [`benchmark_results.json`](benchmark_results.json) and analyzed in [docs/BENCHMARKS.md](docs/BENCHMARKS.md).

### 1. Full End-to-End Pipeline (`sqlite+aiosqlite` WAL `NullPool`, `InMemoryReliableQueue`, 8 Workers, Batch Size 50)

| Calls | Persisted / Audited | Wall Time | Throughput | True E2E Latency (`evaluated_at - ingested_at`) | Eval-Only CPU Latency (`evaluate()`) | Failures / Duplicates / Backlog |
|---:|---:|---:|---:|---|---|---|
| 1,000 | 1,000 / 1,000 | 66.165 s | 15.11 calls/sec | avg `85.43 ms` · P95 `169.11 ms` · P99 `267.75 ms` | avg `0.174 ms` · P95 `0.286 ms` · P99 `0.448 ms` | 0 / 0 / 0 |

### 2. Evaluation Engine Only (Excludes Database and Queue Processing, 1 Worker)

| Calls | Completed | Wall Time | Throughput | Full CPU Call Latency (`process + evaluate`) | Eval-Only CPU Latency (`evaluate()`) | Failures |
|---:|---:|---:|---:|---|---|---|
| 10,000 | 10,000 | 2.663 s | 3,755.35 calls/sec | avg `0.2656 ms` · P95 `0.6775 ms` · P99 `1.1014 ms` | avg `0.144 ms` · P95 `0.363 ms` · P99 `0.596 ms` | 0 |
| 100,000 | 100,000 | 21.209 s | 4,715.05 calls/sec | avg `0.2115 ms` · P95 `0.4698 ms` · P99 `0.8636 ms` | avg `0.1142 ms` · P95 `0.248 ms` · P99 `0.446 ms` | 0 |

**Measurement Notes & Limitations:**
- Over 99% of end-to-end latency in the 1,000-call benchmark (`85.43 ms` E2E vs `0.174 ms` eval-only) comes from per-call SQLite `NullPool` connection open/close and Windows NTFS WAL commit serialization rather than rule evaluation.
- Evaluation-engine-only benchmarks (`10,000` and `100,000` calls) measure in-memory processing and exclude database persistence and queue overhead.
- The 5-container PostgreSQL 16 + Redis 7 Compose stack was verified live (`103.99 s` clean `--no-cache` build + readiness, `25.15 s` cached, 120 auto-seeded calls audited with 0 failures), while the `1,000`-call `scripts.run_benchmarks` E2E throughput run was executed against local SQLite WAL.

---

## Screenshots

No image screenshot files are currently committed in the repository. Add captured dashboard screenshots under `docs/screenshots/` and replace the placeholders below:

- **Dashboard Overview** (`docs/screenshots/dashboard.png` — *Placeholder: Executive KPIs, Calls Over Time, Severity Donut, Top Policy Violations, Recent Critical Violations*)
- **Call Audit Explorer** (`docs/screenshots/call_audits.png` — *Placeholder: Searchable, filterable audit table with CSV/JSON exports*)
- **Call Details & Transcript Highlights** (`docs/screenshots/call_details.png` — *Placeholder: Utterance-level transcript with highlighted offending turns and locked audit metadata*)
- **Violation Management** (`docs/screenshots/violations.png` — *Placeholder: RBAC reviewer triage modal preserving machine evidence*)
- **Policy Management & Versioning** (`docs/screenshots/policies.png` — *Placeholder: Policy rule editor and immutable version history*)
- **Analytics & System Health** (`docs/screenshots/system_health.png` — *Placeholder: Worker pool heartbeats, queue depth, latency percentiles, and live call simulator*)

---

## Future Improvements

The following enhancements are planned beyond the current implementation:

- **Alembic Schema Migrations**: Replace startup `Base.metadata.create_all` with versioned Alembic migrations for zero-downtime schema evolution.
- **PostgreSQL Time-Partitioning & Redis Rate Limiting**: Partition `calls` and `audits` by `ingested_at` / `evaluated_at` and move rate limiting from `InMemoryRateLimiter` to a distributed Redis backend for multi-replica API deployments.
- **Pluggable ASR Transcription Adapters**: Extend `TranscriptionProvider` beyond `LocalStubTranscriptionProvider` with production speech-to-text and speaker-diarization adapters.
- **OpenTelemetry Distributed Tracing**: Export spans across API ingestion, Redis Streams enqueue/consume, and LLM evaluation calls.

---

## Challenge Information

- **Event**: Yubi Engineering Campus Challenge
- **Selected Problem**: Problem 4 – AI Voice Agent Safety & Invariant Verification
- **Scale Alignment**: 100,000 daily calls equals $100{,}000 / 86{,}400 \approx 1.16\text{ calls/sec}$ average throughput. VoiceGuard AI decouples HTTP ingestion from worker evaluation via Redis Streams consumer groups, allowing horizontal scaling of stateless `AuditWorkerPool` replicas to absorb peak bursts (e.g., a designed 10x burst target of ~11.6 sustained / ~50 peak calls/sec) while maintaining all 10 safety and audit invariants. Even single-node local SQLite WAL sustained `15.11 calls/sec` end-to-end (~1.31M calls/day capacity), while the deterministic evaluation engine processed `100,000` calls in `21.209s` (`4,715.05 calls/sec`).

---

**Developed by**

**Swastika Dey**

VIT Bhopal University

Registration / Roll Number: 23BCE10396

Project: VoiceGuard AI
