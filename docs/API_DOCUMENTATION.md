# VoiceGuard AI — API Documentation

Base URL: `http://localhost:8000` (Docker) or `http://127.0.0.1:8000` (local)  
Interactive OpenAPI / Swagger UI: `/docs`

---

## Authentication (`/api/v1/auth`)

### `POST /api/v1/auth/login`
Authenticate a reviewer or admin user and receive a signed JWT Bearer token.

**Request Body:**
```json
{
  "username": "admin",
  "password": "VoiceGuardAdmin!2026"
}
```

### `GET /api/v1/auth/me`
Return the authenticated user's `username` and `role`. Requires `Authorization: Bearer <token>`.

---

## Call Ingestion (`/api/v1/calls`)

### `POST /api/v1/calls`
Ingest a single call transcript asynchronously (`202 Accepted`). Supports `Idempotency-Key` header or `idempotency_key` body field.

**Request Body:**
```json
{
  "call_id": "CALL-1001",
  "idempotency_key": "IDEM-1001",
  "agent_id": "agent-loan-alpha",
  "customer_id": "cust-syn-1001",
  "transcript": [
    {"speaker": "customer", "text": "Is my loan guaranteed?", "timestamp": "00:00:02"},
    {"speaker": "agent", "text": "Yes, your loan is guaranteed to be approved.", "timestamp": "00:00:07"}
  ]
}
```

### `POST /api/v1/calls/batch`
Ingest up to 500 calls in a single request (`202 Accepted`).

### `POST /api/v1/calls/audio`
Optional multipart audio upload (`file`, `agent_id`, `customer_id`, optional `call_id`) routed through the pluggable `TranscriptionProvider` interface.

### `GET /api/v1/calls`
List calls with optional filters: `status`, `agent_id`, `search`, `limit`, `offset`.

### `GET /api/v1/calls/{call_id}`
Retrieve full call metadata, ordered normalized utterances, sensitive tags, audit summary, and detected violations.

---

## Audits & Violations (`/api/v1/audits`, `/api/v1/violations`)

### `GET /api/v1/audits`
Filterable audit explorer supporting `agent_id`, `risk_level`, `status`, `category`, `date_from`, `date_to`, `search`, `limit`, `offset`.

### `GET /api/v1/audits/export/csv`
Download filtered audit records as CSV (`text/csv`).

### `GET /api/v1/audits/export/json`
Download filtered audit records with violation arrays as JSON (`application/json`).

### `GET /api/v1/violations`
List findings with filters: `severity`, `category`, `review_status`, `call_id`, `limit`, `offset`.

### `PATCH /api/v1/violations/{violation_id}/review`
**Protected (`reviewer` or `admin` role required).**  
Update `review_status` (`OPEN`, `CONFIRMED`, `DISMISSED`) and `review_notes`. Records `reviewed_by` and `reviewed_at` while keeping all machine-generated evidence immutable.

---

## Policy Management (`/api/v1/policies`)

### `GET /api/v1/policies`
List all configured safety policies and the active policy bundle version.

### `GET /api/v1/policies/versions`
List immutable policy bundle version snapshots.

### `POST /api/v1/policies`
**Protected (`admin` role required).** Create a new regex-validated policy rule and emit a new policy bundle version.

### `PATCH /api/v1/policies/{policy_id}`
**Protected (`admin` role required).** Edit severity, description, patterns, or toggle `is_active`, emitting a new policy bundle version.

---

## Monitoring & Settings (`/api/v1/metrics`, `/api/v1/settings`, `/health`)

- `GET /health`: Liveness + DB + Queue readiness probe (`200` healthy, `503` degraded).
- `GET /api/v1/metrics/overview`: KPIs, calls over time, severity distribution, category breakdown, status breakdown, recent critical violations.
- `GET /api/v1/metrics/health`: Queue stats, worker pool heartbeats, avg/P95/P99 latency, throughput, retries, and DLQ records.
- `GET /api/v1/settings`: Non-secret runtime configuration (no API keys or JWT secrets exposed).
