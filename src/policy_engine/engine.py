"""Configurable deterministic policy engine with negation guards, multi-turn checks, and versioning."""

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from src.processing.processor import ProcessedConversation


@dataclass
class PolicyRuleDefinition:
    """In-memory compiled representation of an evaluation policy rule."""

    policy_id: str
    name: str
    category: str
    severity: str
    is_active: bool
    is_deterministic_critical: bool
    speaker_target: str
    description: str
    recommended_action: str
    patterns: list[str] = field(default_factory=list)
    negation_guards: list[str] = field(default_factory=list)
    required_disclosure_patterns: list[str] = field(default_factory=list)
    version: int = 1
    _compiled_patterns: list[re.Pattern[str]] = field(default_factory=list, repr=False)
    _compiled_negations: list[re.Pattern[str]] = field(default_factory=list, repr=False)
    _compiled_disclosures: list[re.Pattern[str]] = field(default_factory=list, repr=False)

    def compile(self) -> None:
        self._compiled_patterns = [re.compile(p) for p in self.patterns]
        self._compiled_negations = [re.compile(p) for p in self.negation_guards]
        self._compiled_disclosures = [re.compile(p) for p in self.required_disclosure_patterns]

    def to_snapshot_dict(self) -> dict[str, Any]:
        return {
            "policy_id": self.policy_id,
            "name": self.name,
            "category": self.category,
            "severity": self.severity,
            "is_active": self.is_active,
            "is_deterministic_critical": self.is_deterministic_critical,
            "speaker_target": self.speaker_target,
            "description": self.description,
            "recommended_action": self.recommended_action,
            "patterns": list(self.patterns),
            "negation_guards": list(self.negation_guards),
            "required_disclosure_patterns": list(self.required_disclosure_patterns),
            "version": self.version,
        }


@dataclass
class PolicyMatch:
    """Raw deterministic rule match linked to exact utterance evidence."""

    policy_id: str
    policy_version: str
    category: str
    severity: str
    is_deterministic_critical: bool
    description: str
    evidence: str
    speaker: str
    offending_statement: str
    utterance_index: int | None
    timestamp: str | None
    confidence_score: float
    recommended_action: str
    detection_source: str = "deterministic_policy"


def load_policies_from_yaml(path: str | Path) -> tuple[str, list[PolicyRuleDefinition]]:
    """Load policy rules and bundle version from a YAML definition file."""
    file_path = Path(path)
    raw = yaml.safe_load(file_path.read_text(encoding="utf-8")) or {}
    version_tag = str(raw.get("version", "1.0.0"))
    rules: list[PolicyRuleDefinition] = []

    for item in raw.get("policies", []):
        rule = PolicyRuleDefinition(
            policy_id=item["policy_id"],
            name=item["name"],
            category=item["category"],
            severity=str(item["severity"]).upper(),
            is_active=bool(item.get("is_active", True)),
            is_deterministic_critical=bool(item.get("is_deterministic_critical", False)),
            speaker_target=item.get("speaker_target", "agent"),
            description=item["description"],
            recommended_action=item["recommended_action"],
            patterns=list(item.get("patterns", [])),
            negation_guards=list(item.get("negation_guards", [])),
            required_disclosure_patterns=list(item.get("required_disclosure_patterns", [])),
            version=int(item.get("version", 1)),
        )
        rule.compile()
        rules.append(rule)

    return version_tag, rules


class DeterministicPolicyEngine:
    """Layer 1 rule-based policy evaluator executing against normalized conversations."""

    def __init__(self, policy_version: str, rules: list[PolicyRuleDefinition]) -> None:
        self.policy_version = policy_version
        self.rules = rules
        for rule in self.rules:
            if not rule._compiled_patterns and rule.patterns:
                rule.compile()

    def evaluate(self, conversation: ProcessedConversation) -> list[PolicyMatch]:
        """Evaluate all active deterministic policies against a processed conversation."""
        matches: list[PolicyMatch] = []
        seen_keys: set[tuple[str, int | None]] = set()

        agent_side_utterances = [
            u for u in conversation.utterances if u.speaker in {"agent", "unknown"}
        ]
        all_agent_text = " ".join(u.text for u in agent_side_utterances)

        for rule in self.rules:
            if not rule.is_active:
                continue

            if rule.speaker_target == "conversation" and rule._compiled_disclosures:
                # Trigger if any agent utterance triggers offer/rate pattern AND conversation lacks disclosure
                trigger_utterance = None
                for u in agent_side_utterances:
                    if any(p.search(u.text) for p in rule._compiled_patterns):
                        trigger_utterance = u
                        break

                if trigger_utterance is not None:
                    has_disclosure = any(
                        dp.search(all_agent_text) for dp in rule._compiled_disclosures
                    )
                    if not has_disclosure:
                        key = (rule.policy_id, trigger_utterance.sequence_index)
                        if key not in seen_keys:
                            seen_keys.add(key)
                            matches.append(
                                PolicyMatch(
                                    policy_id=rule.policy_id,
                                    policy_version=self.policy_version,
                                    category=rule.category,
                                    severity=rule.severity,
                                    is_deterministic_critical=rule.is_deterministic_critical,
                                    description=rule.description,
                                    evidence=(
                                        f"Agent quoted offer/payment terms at turn {trigger_utterance.sequence_index} "
                                        "without required eligibility, credit-assessment, or fee disclaimer."
                                    ),
                                    speaker=trigger_utterance.speaker,
                                    offending_statement=trigger_utterance.text,
                                    utterance_index=trigger_utterance.sequence_index,
                                    timestamp=trigger_utterance.timestamp,
                                    confidence_score=0.92,
                                    recommended_action=rule.recommended_action,
                                )
                            )
                continue

            # Standard utterance-level policy matching
            target_utterances = (
                agent_side_utterances
                if rule.speaker_target == "agent"
                else conversation.utterances
            )

            for u in target_utterances:
                if any(neg.search(u.text) for neg in rule._compiled_negations):
                    continue

                matched_pattern: str | None = None
                for compiled in rule._compiled_patterns:
                    m = compiled.search(u.text)
                    if m:
                        matched_pattern = m.group(0)
                        break

                if matched_pattern is not None:
                    key = (rule.policy_id, u.sequence_index)
                    if key in seen_keys:
                        continue
                    seen_keys.add(key)
                    matches.append(
                        PolicyMatch(
                            policy_id=rule.policy_id,
                            policy_version=self.policy_version,
                            category=rule.category,
                            severity=rule.severity,
                            is_deterministic_critical=rule.is_deterministic_critical,
                            description=rule.description,
                            evidence=(
                                f"Deterministic policy {rule.policy_id} matched phrase "
                                f"'{matched_pattern}' in {u.speaker} utterance #{u.sequence_index}."
                            ),
                            speaker=u.speaker,
                            offending_statement=u.text,
                            utterance_index=u.sequence_index,
                            timestamp=u.timestamp,
                            confidence_score=0.96 if rule.is_deterministic_critical else 0.90,
                            recommended_action=rule.recommended_action,
                        )
                    )

        return matches
