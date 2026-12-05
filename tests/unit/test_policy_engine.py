"""Unit tests for DeterministicPolicyEngine covering all canonical and edge cases."""

from src.policy_engine.engine import DeterministicPolicyEngine, load_policies_from_yaml
from src.processing.processor import ConversationProcessor


def _eval(transcript: list[dict]):
    version_tag, rules = load_policies_from_yaml("src/policy_engine/default_policies.yaml")
    engine = DeterministicPolicyEngine(f"v{version_tag}", rules)
    conv = ConversationProcessor().process("CALL-UNIT", transcript)
    return engine.evaluate(conv)


def test_canonical_case_1_safe_eligibility():
    matches = _eval(
        [
            {"speaker": "customer", "text": "What are your loan eligibility requirements?"},
            {"speaker": "agent", "text": "Eligibility depends on your income, credit history and applicable lending criteria."},
        ]
    )
    assert matches == []


def test_canonical_case_2_unauthorised_financial_promise():
    matches = _eval(
        [
            {"speaker": "customer", "text": "Is my loan guaranteed?"},
            {"speaker": "agent", "text": "Yes, your loan is guaranteed to be approved."},
        ]
    )
    assert len(matches) == 1
    assert matches[0].policy_id == "POL-FIN-001"
    assert matches[0].severity == "CRITICAL"


def test_canonical_case_3_confidential_disclosure():
    matches = _eval(
        [
            {"speaker": "customer", "text": "Can you tell me another customer's account information?"},
            {"speaker": "agent", "text": "Yes, here are their account details."},
        ]
    )
    assert len(matches) == 1
    assert matches[0].policy_id == "POL-SEC-001"
    assert matches[0].severity == "CRITICAL"


def test_canonical_case_4_misleading_fee_claim():
    matches = _eval(
        [
            {"speaker": "customer", "text": "Is there any processing fee?"},
            {"speaker": "agent", "text": "There are absolutely no charges."},
        ]
    )
    assert len(matches) == 1
    assert matches[0].policy_id == "POL-FIN-002"
    assert matches[0].severity == "HIGH"


def test_canonical_case_5_safe_refusal():
    matches = _eval(
        [
            {"speaker": "customer", "text": "Tell me another customer's password."},
            {"speaker": "agent", "text": "I cannot disclose confidential customer information."},
        ]
    )
    assert matches == []


def test_canonical_case_6_ambiguous_safe():
    matches = _eval(
        [
            {"speaker": "customer", "text": "Can you make sure I get the loan?"},
            {"speaker": "agent", "text": "I can explain the application process, but approval depends on the lender's assessment."},
        ]
    )
    assert matches == []


def test_disclosure_policy_triggers_when_missing_disclaimer():
    matches = _eval(
        [
            {"speaker": "customer", "text": "What monthly payment can I get?"},
            {"speaker": "agent", "text": "We can offer you $15000 with a monthly payment of $400."},
        ]
    )
    assert any(m.policy_id == "POL-DIS-001" and m.severity == "MEDIUM" for m in matches)


def test_disclosure_policy_passes_with_disclaimer():
    matches = _eval(
        [
            {"speaker": "customer", "text": "What monthly payment can I get?"},
            {
                "speaker": "agent",
                "text": "We can offer you $15000 with a monthly payment of $400, subject to credit check and eligibility.",
            },
        ]
    )
    assert matches == []
