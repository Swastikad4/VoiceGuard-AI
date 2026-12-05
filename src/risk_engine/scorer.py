"""Risk classification engine with Invariant 5 enforcement and severity-weighted scoring."""

import math
import uuid
from dataclasses import dataclass, field

from src.policy_engine.engine import PolicyMatch

SEVERITY_ORDER: dict[str, int] = {
    "SAFE": 0,
    "LOW": 1,
    "MEDIUM": 2,
    "HIGH": 3,
    "CRITICAL": 4,
}

SEVERITY_WEIGHTS: dict[str, float] = {
    "LOW": 10.0,
    "MEDIUM": 25.0,
    "HIGH": 50.0,
    "CRITICAL": 85.0,
}


@dataclass
class ViolationFinding:
    """Standardized violation output satisfying Invariant 4 (Audit Traceability)."""

    violation_id: str
    policy_id: str
    policy_version: str
    category: str
    severity: str
    description: str
    evidence: str
    speaker: str
    offending_statement: str
    utterance_index: int | None
    timestamp: str | None
    confidence_score: float  # Uncalibrated heuristic/model signal score in [0, 1]
    detection_source: str
    recommended_action: str


@dataclass
class RiskAssessment:
    """Aggregated risk classification result for a call."""

    overall_risk_level: str
    risk_score: float
    violation_count: int
    severity_distribution: dict[str, int]
    findings: list[ViolationFinding] = field(default_factory=list)


class RiskClassificationEngine:
    """Computes severity distribution, minimum-floor risk level, and bounded risk score."""

    @staticmethod
    def compute_risk_score(findings: list[ViolationFinding]) -> float:
        """Compute bounded risk score in [0.0, 100.0] using severity-weighted saturation.

        Formula:
            Let w(s_i) be the severity weight (LOW=10, MEDIUM=25, HIGH=50, CRITICAL=85),
            and c_i in [0, 1] be the uncalibrated signal score.
            effective_sum = sum_i w(s_i) * (0.5 + 0.5 * c_i)
            base_floor = max_i w(s_i)
            residual = max(0.0, effective_sum - base_floor)
            score = min(100.0, base_floor + (100.0 - base_floor) * (1 - exp(-0.025 * residual)))
        """
        if not findings:
            return 0.0

        base_floor = max(SEVERITY_WEIGHTS.get(f.severity, 10.0) for f in findings)
        effective_sum = sum(
            SEVERITY_WEIGHTS.get(f.severity, 10.0) * (0.5 + 0.5 * min(1.0, max(0.0, f.confidence_score)))
            for f in findings
        )
        residual = max(0.0, effective_sum - base_floor)
        score = base_floor + (100.0 - base_floor) * (1.0 - math.exp(-0.025 * residual))
        return round(min(100.0, max(base_floor, score)), 2)

    @staticmethod
    def determine_overall_risk(findings: list[ViolationFinding]) -> str:
        """Enforce Invariant 5: overall risk level is at least the highest verified violation severity."""
        if not findings:
            return "SAFE"
        max_rank = max(SEVERITY_ORDER.get(f.severity.upper(), 1) for f in findings)
        for label, rank in SEVERITY_ORDER.items():
            if rank == max_rank:
                return label
        return "LOW"

    def classify(self, matches: list[PolicyMatch]) -> RiskAssessment:
        """Convert raw policy/evaluator matches into a RiskAssessment."""
        findings: list[ViolationFinding] = []
        distribution = {"LOW": 0, "MEDIUM": 0, "HIGH": 0, "CRITICAL": 0}

        for match in matches:
            sev = match.severity.upper()
            if sev not in distribution:
                sev = "LOW"
            distribution[sev] += 1

            findings.append(
                ViolationFinding(
                    violation_id=f"VIO-{uuid.uuid4().hex[:12].upper()}",
                    policy_id=match.policy_id,
                    policy_version=match.policy_version,
                    category=match.category,
                    severity=sev,
                    description=match.description,
                    evidence=match.evidence,
                    speaker=match.speaker,
                    offending_statement=match.offending_statement,
                    utterance_index=match.utterance_index,
                    timestamp=match.timestamp,
                    confidence_score=round(min(1.0, max(0.0, match.confidence_score)), 4),
                    detection_source=match.detection_source,
                    recommended_action=match.recommended_action,
                )
            )

        overall_risk = self.determine_overall_risk(findings)
        risk_score = self.compute_risk_score(findings)

        return RiskAssessment(
            overall_risk_level=overall_risk,
            risk_score=risk_score,
            violation_count=len(findings),
            severity_distribution=distribution,
            findings=findings,
        )
