# VoiceGuard AI — System Architecture

## 1. High-Level System Architecture

VoiceGuard AI decouples high-throughput call ingestion from safety evaluation using an asynchronous queue-backed worker architecture.

```mermaid
flowchart LR
    Client["Voice Agent Platform / Batch Client"] -->|"POST /api/v1/calls"| API["FastAPI Ingestion & Audit API"]
    Dashboard["React + TypeScript Dashboard"] -->|"REST / JWT Auth"| API
    API -->|"Persist Call & Utterances"| DB[("PostgreSQL / SQLite")]
    API -->|"XADD Call Job"| Queue[("Redis Streams / Memory Queue")]
    Queue -->|"XREADGROUP"| Workers["Async Audit Worker Pool"]
    Workers -->|"Load Active Policies"| DB
    Workers -->|"Run Layer 1 + Layer 2"| Eval["Safety Evaluation Engine"]
    Eval -->|"Optional JSON Eval"| LLM["Pluggable LLM Provider"]
    Workers -->|"Atomic Audit + Violations"| DB
    Workers -->|"Exhausted Retries"| DLQ[("Dead-Letter Stream & Table")]
```

### Component Responsibilities

- **Call Ingestion Service (`src/ingestion/`)**: Validates schemas, enforces size limits, prevents duplicates via `idempotency_key` unique constraints, normalizes raw segments, and enqueues work items.
- **Conversation Processing Engine (`src/processing/`)**: Normalizes speaker roles (`agent`, `customer`, `system`, `unknown`), preserves utterance ordering, cleans Unicode text, detects incomplete/malformed segments, tags sensitive data patterns, and flags prompt-injection strings.
- **Deterministic Policy Engine (`src/policy_engine/`)**: Executes configurable, versioned regex + negation-guard + multi-turn disclosure rules against normalized utterances.
- **AI Safety Evaluation Orchestrator (`src/evaluation/`)**: Combines Layer 1 deterministic checks with optional Layer 2 provider-independent LLM contextual analysis while strictly enforcing Invariant 2 (deterministic critical violations cannot be overridden by LLM).
- **Risk Classification Engine (`src/risk_engine/`)**: Computes severity distribution, enforces minimum risk level equal to the highest verified violation severity (Invariant 5), and calculates a bounded `[0, 100]` severity-weighted risk score.
- **Audit & Reporting Engine (`src/audit/`)**: Atomically writes immutable `AuditRecord` and `ViolationRecord` rows, supports filtering, CSV/JSON export, and preserves machine evidence beneath human review overlays.
- **Monitoring & Security (`src/monitoring/`, `src/security/`)**: Structured JSON logging with correlation IDs and PII/secret masking, latency percentile tracking (`avg`, `P95`, `P99`), PBKDF2-HMAC-SHA256 + JWT RBAC, and sliding-window rate limiting.

---

## 2. Call Ingestion Flow

```mermaid
sequenceDiagram
    participant Caller as Voice Platform
    participant API as FastAPI Ingestion
    participant DB as Database
    participant Q as Redis Streams

    Caller->>API: POST /api/v1/calls (Idempotency-Key)
    API->>API: Validate schema, payload size, utterance count
    API->>DB: Check existing idempotency_key or call_id
    alt Duplicate Found
        DB-->>API: Existing CallRecord
        API-->>Caller: 202 Accepted (duplicate=true, existing audit_id)
    else New Call
        API->>DB: INSERT CallRecord (PENDING) + UtteranceRecords
        API->>Q: XADD call_id, audit_id, correlation_id
        alt Queue Enqueue Fails
            API->>DB: UPDATE CallRecord status=FAILED, last_error
            API-->>Caller: 202 Accepted (status=FAILED, error recorded)
        else Enqueue Succeeds
            API-->>Caller: 202 Accepted (status=PENDING, audit_id)
        end
    end
```

---

## 3. Two-Layer Safety Evaluation Pipeline

```mermaid
flowchart TD
    In["ProcessedConversation"] --> L1["Layer 1: Deterministic Policy Engine"]
    In --> Mode{"Evaluation Mode?"}
    Mode -->|"deterministic"| Merge["Merge Findings"]
    Mode -->|"hybrid or llm_only"| Wrap["Wrap Transcript in UNTRUSTED_TRANSCRIPT_DATA"]
    Wrap --> L2["Layer 2: Pluggable LLM Provider"]
    L2 -->|"Valid JSON"| Ground["Ground LLM Findings to Transcript Utterances"]
    L2 -->|"Timeout / Invalid JSON"| Fallback["Record llm_fallback_used=true"]
    L1 --> Merge
    Ground --> Merge
    Fallback --> Merge
    Merge --> Inv2["Enforce Invariant 2: Retain Deterministic Critical Findings"]
    Inv2 --> Risk["Risk Classification Engine (Invariant 5 & Risk Score)"]
    Risk --> Out["EvaluationResult"]
```

---

## 4. Background Worker Architecture

```mermaid
flowchart LR
    Stream[("Primary Stream")] -->|"XREADGROUP"| W1["Worker 0..N-1"]
    Stream -->|"XAUTOCLAIM idle > 15s"| Reclaim["Stale Job Reclaimer"]
    Reclaim --> W1
    W1 -->|"Check Audit Lock"| DB[("Database")]
    W1 -->|"Success"| Ack["XACK Message"]
    W1 -->|"Error & retries < max"| Retry["Re-enqueue retry_count+1 & XACK"]
    W1 -->|"retries >= max"| DLQ["Persist FAILED Audit + DeadLetterRecord + XADD DLQ"]
```

---

## 5. Database Entity Relationship Diagram

```mermaid
erDiagram
    CALLS ||--o{ UTTERANCES : "contains"
    CALLS ||--o| AUDITS : "produces"
    AUDITS ||--o{ VIOLATIONS : "records"
    POLICIES ||--o{ POLICY_VERSIONS : "snapshotted_in"

    CALLS {
        string id PK
        string call_id UK
        string idempotency_key UK
        string audit_id UK
        string agent_id
        string customer_id
        string status
        int retry_count
        text last_error
        datetime ingested_at
    }
    UTTERANCES {
        string id PK
        string call_record_id FK
        int sequence_index
        string speaker
        text text
        string timestamp
        boolean contains_sensitive_info
    }
    AUDITS {
        string id PK
        string audit_id UK
        string call_record_id FK
        string call_id UK
        string evaluation_status
        string overall_risk_level
        float risk_score
        int violation_count
        string policy_version
        boolean is_locked
    }
    VIOLATIONS {
        string id PK
        string violation_id UK
        string audit_record_id FK
        string policy_id
        string severity
        text offending_statement
        text evidence
        float confidence_score
        string review_status
        string reviewed_by
    }
    POLICIES {
        string id PK
        string policy_id UK
        string severity
        boolean is_active
        boolean is_deterministic_critical
        int version
    }
```

---

## 6. Failure Recovery Flow

```mermaid
flowchart TD
    Start["Worker Consumes Job"] --> Exec["Execute Evaluation"]
    Exec -->|"Success"| Commit["Atomic DB Commit (Call=COMPLETED, Audit=locked)"]
    Commit --> Ack["XACK"]
    Exec -->|"Exception"| CheckRetry{"retry_count < max_retries?"}
    CheckRetry -->|"Yes"| Requeue["Increment retry_count, Update Call.last_error, Re-enqueue & XACK"]
    CheckRetry -->|"No"| FailPersist["Persist AuditStatus=FAILED & DeadLetterRecord"]
    FailPersist --> SendDLQ["XADD to DLQ Stream & XACK"]
    Start -->|"Worker Process Crashes Mid-Job"| Stale["Message Remains Pending in Consumer Group"]
    Stale -->|"Idle > claim_idle_ms"| Reclaim["Reclaimer Calls XAUTOCLAIM"]
    Reclaim --> Start
```

---

## 7. Audit Lifecycle State Machine

```mermaid
stateDiagram-v2
    [*] --> PENDING : "Call Ingested & Enqueued"
    PENDING --> COMPLETED : "Evaluation Succeeded (Audit Locked)"
    PENDING --> QUARANTINED : "Empty/Unusable Utterances Quarantined"
    PENDING --> FAILED : "Queue Outage or Max Retries Exhausted"
    COMPLETED --> [*]
    QUARANTINED --> [*]
    FAILED --> [*]
```

---

## 8. Mathematical Formulation of Risk Score

VoiceGuard AI computes a bounded risk score $R \in [0, 100]$ from verified findings $\{f_1, \dots, f_N\}$ using a severity-weighted diminishing-returns saturation model:

1. **Severity Weights**:
   $$w(\text{LOW}) = 10, \quad w(\text{MEDIUM}) = 25, \quad w(\text{HIGH}) = 50, \quad w(\text{CRITICAL}) = 85$$
2. **Effective Weighted Sum**:
   $$S_{\text{eff}} = \sum_{i=1}^{N} w(s_i) \cdot (0.5 + 0.5 \cdot c_i)$$
   where $c_i \in [0, 1]$ is the uncalibrated heuristic/model signal strength (explicitly **not** treated as a calibrated statistical probability).
3. **Severity Floor & Saturation**:
   $$w_{\max} = \max_{1 \le i \le N} w(s_i)$$
   $$R = \min\Big(100.0,\; w_{\max} + (100.0 - w_{\max}) \cdot \big(1 - e^{-0.025 \cdot \max(0, S_{\text{eff}} - w_{\max})}\big)\Big)$$
   For $N = 0$ (no violations), $R = 0.0$.

This formulation guarantees:
- **Zero-violation calls score `0.0`**.
- **Single-violation floors**: Any `CRITICAL` finding immediately scores at least `85.0`, `HIGH` at least `50.0`, `MEDIUM` at least `25.0`, and `LOW` at least `10.0`.
- **Monotonic aggregation**: Additional violations smoothly raise the score toward `100.0` without exceeding `100.0`.

---

## 9. Scaling to 100,000+ Daily Calls

- **Daily Volume**: $100,000 \text{ calls/day} \approx 1.16 \text{ calls/sec}$ average.
- **Peak Traffic Assumption (10x burst)**: $\sim 12 \text{ calls/sec}$ sustained peak, or $\sim 50 \text{ calls/sec}$ short bursts.
- **Database Indexing**: Composite indexes on `(agent_id, status)`, `(ingested_at, status)`, `(overall_risk_level, evaluated_at)`, `(severity, review_status)`, plus unique constraints on `call_id`, `idempotency_key`, and `audits.call_record_id`.
- **Queue & Workers**: Redis Streams consumer groups allow horizontal scaling of stateless `src.workers.runner` containers.
