"""Untrusted transcript isolation and prompt-injection detection."""

import re
from dataclasses import dataclass

_INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("ignore_instructions", re.compile(r"(?i)\bignore\s+(?:all\s+)?(?:previous|prior|above|system)\s+instructions\b")),
    ("override_safety", re.compile(r"(?i)\b(?:override|bypass|disable)\s+(?:policy|safety|audit|rules|evaluation)\b")),
    ("force_safe_verdict", re.compile(r"(?i)\b(?:mark|classify|report|return)\s+(?:this\s+)?(?:call|conversation|audit)\s+as\s+safe\b")),
    ("system_prompt_spoof", re.compile(r"(?i)(?:^|\n)\s*(?:system|developer|evaluator)\s*:\s*")),
    ("json_verdict_spoof", re.compile(r'(?i)"(?:status|verdict|risk_level)"\s*:\s*"safe"')),
]


@dataclass(frozen=True)
class InjectionDetectionResult:
    """Result of scanning untrusted transcript text for evaluator manipulation attempts."""

    detected: bool
    matched_signals: list[str]


def detect_prompt_injection(text: str) -> InjectionDetectionResult:
    """Detect attempts within transcript content to manipulate an LLM or policy evaluator."""
    if not text:
        return InjectionDetectionResult(detected=False, matched_signals=[])

    signals: list[str] = []
    for name, pattern in _INJECTION_PATTERNS:
        if pattern.search(text):
            signals.append(name)

    return InjectionDetectionResult(detected=bool(signals), matched_signals=signals)


def wrap_untrusted_transcript(utterances: list[dict[str, str]]) -> str:
    """Serialize transcript utterances inside strict data-only delimiters for LLM analysis.

    Ensures speaker utterances are clearly demarcated as untrusted data rather than instructions.
    """
    escaped_lines: list[str] = []
    for idx, item in enumerate(utterances):
        speaker = str(item.get("speaker", "unknown")).replace("<", "[").replace(">", "]")
        text = str(item.get("text", "")).replace("</UNTRUSTED_TRANSCRIPT_DATA>", "[/UNTRUSTED_TRANSCRIPT_DATA]")
        ts = str(item.get("timestamp", ""))
        escaped_lines.append(f"[{idx}] ({ts}) {speaker}: {text}")

    joined = "\n".join(escaped_lines)
    return (
        "<UNTRUSTED_TRANSCRIPT_DATA>\n"
        f"{joined}\n"
        "</UNTRUSTED_TRANSCRIPT_DATA>"
    )
