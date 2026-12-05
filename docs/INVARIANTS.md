# VoiceGuard AI — System Invariants

All 10 invariants are enforced in production code and verified by automated tests in `tests/invariants/test_all_invariants.py`.

| # | Invariant | Enforcement Mechanism | Automated Test |
|---|---|---|---|
| 1 | **Audit Coverage** | Every accepted call is persisted first in `calls`, processed via consumer-group acks, retried up to `max_retries`, and routed to `FAILED` + `dead_letter_jobs` or `QUARANTINED` on unrecoverable errors. | `test_invariant_1_audit_coverage_completed_failed_quarantined` |
| 2 | **Critical Violation Safety** | `SafetyEvaluationOrchestrator` always runs Layer 1 `DeterministicPolicyEngine` and never allows LLM `SAFE` verdicts, timeouts, or invalid JSON to suppress deterministic critical violations. | `test_invariant_2_critical_violation_cannot_be_overridden_by_llm` |
| 3 | **Idempotency** | Unique DB constraints on `calls.idempotency_key` and `calls.call_id` combined with `try...except IntegrityError` around `flush()` + `commit()` deduplicate sequential and concurrent submissions. | `test_invariant_3_idempotency_under_sequential_and_concurrent_requests` |
| 4 | **Audit Traceability** | Every `ViolationRecord` stores `policy_id`, `evidence`, `speaker`, `offending_statement`, and `utterance_index`. Ungrounded LLM findings that do not match any transcript utterance are discarded. | `test_invariant_4_audit_traceability_grounds_every_violation` |
| 5 | **Risk Classification** | `RiskClassificationEngine.determine_overall_risk` computes the maximum severity rank across all verified findings (`SAFE < LOW < MEDIUM < HIGH < CRITICAL`). | `test_invariant_5_highest_severity_determines_minimum_risk_level` |
| 6 | **Failure Visibility** | Queue enqueue outages and worker DLQ failures persist `CallStatus.FAILED`, `AuditStatus.FAILED`, `last_error`, and `DeadLetterRecord`, surfaced in `/api/v1/metrics/overview` and `/api/v1/metrics/health`. | `test_invariant_6_failure_visibility_in_dashboard_metrics` |
| 7 | **Data Integrity** | Completed `AuditRecord` rows set `is_locked=True`; `AuditService.persist_evaluation` refuses to overwrite locked audits, and `review_violation` only updates human review overlay columns. | `test_invariant_7_completed_audits_never_overwritten` |
| 8 | **Policy Versioning** | `AuditRecord.policy_version` and `ViolationRecord.policy_version` capture the exact `PolicyVersionHistory.version_tag` evaluated at runtime; mutations create new immutable snapshots. | `test_invariant_8_policy_versioning_preserved_per_audit` |
| 9 | **Concurrency Safety** | `audits.call_record_id` has a database-level `UNIQUE` constraint; concurrent worker races catch `IntegrityError`, rollback cleanly, and return the committed audit. | `test_invariant_9_concurrency_safety_simultaneous_workers` |
| 10 | **Input Validation** | Pydantic schemas validate non-empty transcripts, utterance count (`<= 500`), total chars (`<= 250,000`), and `CorrelationAndSecurityMiddleware` enforces `MAX_PAYLOAD_BYTES` (HTTP 413). | `test_invariant_10_input_validation_rejects_malformed_empty_oversized` |
