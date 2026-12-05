# VoiceGuard AI — Security Architecture

## 1. Threat Model & Controls

1. **Untrusted Transcript & Prompt Injection Defense**
   - Voice transcripts from external callers are treated strictly as untrusted data.
   - `src/security/sanitizer.py` scans transcripts for injection signals (`ignore previous instructions`, `override policy`, `mark this call as safe`, spoofed `system:`/`developer:` headers) and wraps dialogue inside explicit `<UNTRUSTED_TRANSCRIPT_DATA>` delimiters before any LLM call.
   - Layer 1 deterministic critical rules cannot be bypassed or overridden by LLM outputs (Invariant 2).

2. **Authentication & Role-Based Access Control (RBAC)**
   - Mutating compliance operations require signed JWT Bearer tokens (`PyJWT`, `HS256`):
     - `PATCH /api/v1/violations/{violation_id}/review` requires `reviewer` or `admin`.
     - `POST /api/v1/policies` and `PATCH /api/v1/policies/{policy_id}` require `admin`.
   - Passwords are hashed using `PBKDF2-HMAC-SHA256` (200,000 iterations, random 16-byte per-user salt) and compared in constant time via `hmac.compare_digest`.

3. **Secret & Sensitive Data Protection**
   - `GET /api/v1/settings` exposes only non-secret configuration (`openai_api_key_configured: bool`) and never leaks API keys or JWT signing secrets.
   - `src/security/masking.py` redacts `sk-...` API keys, Bearer tokens, SSNs, credit card numbers, and inline `password=`/`otp=`/`pin=` values from structured JSON logs.
   - No real customer PII is included in `data/sample_conversations.json`; all records are synthetic.

4. **Input Validation, Rate Limiting & SQL Injection Protection**
   - All DB queries use SQLAlchemy 2.x parameterized ORM expressions (zero raw string SQL interpolation).
   - Pydantic v2 validates request schemas; `CorrelationAndSecurityMiddleware` rejects oversized requests (`HTTP 413`) and enforces per-client sliding-window rate limits (`HTTP 429`).
   - Regex patterns submitted via policy creation/update endpoints are compiled and validated before persistence.
