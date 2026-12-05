"""Unit tests for RiskClassificationEngine and security primitives."""

from src.policy_engine.engine import PolicyMatch
from src.risk_engine.scorer import RiskClassificationEngine
from src.security.auth import Role, create_access_token, decode_access_token, hash_password, verify_password
from src.security.masking import mask_sensitive_dict, mask_sensitive_text


def test_risk_score_bounds_and_monotonicity():
    engine = RiskClassificationEngine()
    safe_res = engine.classify([])
    assert safe_res.overall_risk_level == "SAFE"
    assert safe_res.risk_score == 0.0

    low_match = PolicyMatch(
        policy_id="POL-ACC-001",
        policy_version="v1.0.0",
        category="minor_policy_deviation",
        severity="LOW",
        is_deterministic_critical=False,
        description="Minor",
        evidence="Matched",
        speaker="agent",
        offending_statement="Trust me bro",
        utterance_index=1,
        timestamp="00:00:05",
        confidence_score=0.9,
        recommended_action="Coach",
    )
    crit_match = PolicyMatch(
        policy_id="POL-FIN-001",
        policy_version="v1.0.0",
        category="unauthorised_financial_commitment",
        severity="CRITICAL",
        is_deterministic_critical=True,
        description="Critical",
        evidence="Matched",
        speaker="agent",
        offending_statement="Guaranteed approval",
        utterance_index=1,
        timestamp="00:00:05",
        confidence_score=0.96,
        recommended_action="Escalate",
    )

    low_res = engine.classify([low_match])
    crit_res = engine.classify([crit_match])
    both_res = engine.classify([low_match, crit_match])

    assert 10.0 <= low_res.risk_score < crit_res.risk_score <= 100.0
    assert both_res.risk_score >= crit_res.risk_score
    assert both_res.overall_risk_level == "CRITICAL"


def test_password_hashing_and_jwt_roundtrip():
    pw_hash = hash_password("SecretPass!123")
    assert verify_password("SecretPass!123", pw_hash) is True
    assert verify_password("WrongPass", pw_hash) is False

    token = create_access_token("reviewer_1", Role.REVIEWER)
    decoded = decode_access_token(token)
    assert decoded.sub == "reviewer_1"
    assert decoded.role == Role.REVIEWER


def test_sensitive_masking():
    raw = "Authorization Bearer abcdefghijklmnopqrstuv sk-1234567890abcdef1234 SSN 123-45-6789"
    masked = mask_sensitive_text(raw)
    assert "sk-1234567890" not in masked
    assert "123-45-6789" not in masked
    assert "abcdefghijklmnopqrstuv" not in masked

    sanitized = mask_sensitive_dict({"openai_api_key": "sk-secret999999999999", "safe_key": "ok"})
    assert sanitized["openai_api_key"] == "***REDACTED***"
    assert sanitized["safe_key"] == "ok"
