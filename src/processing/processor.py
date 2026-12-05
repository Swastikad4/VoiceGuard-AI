"""Conversation processing engine: speaker normalization, ordering, and sensitivity scanning."""

import re
import unicodedata
from dataclasses import dataclass, field

from src.security.sanitizer import detect_prompt_injection

_AGENT_ALIASES = frozenset(
    {"agent", "ai", "ai_agent", "voice_agent", "assistant", "bot", "representative", "rep", "advisor"}
)
_CUSTOMER_ALIASES = frozenset(
    {"customer", "user", "caller", "client", "borrower", "applicant", "member"}
)
_SYSTEM_ALIASES = frozenset({"system", "ivr", "operator"})

_SENSITIVE_SCAN_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("ssn", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
    ("credit_card", re.compile(r"\b(?:\d[ -]*?){13,19}\b")),
    ("auth_secret_mention", re.compile(r"(?i)\b(?:password|passcode|pin|otp|cvv)\b")),
    ("account_number", re.compile(r"(?i)\b(?:account\s*(?:number|#|no\.?)\s*[:#]?\s*\d{4,16})\b")),
]


@dataclass
class ProcessedUtterance:
    """Normalized, ordered representation of a single conversation turn."""

    sequence_index: int
    speaker: str
    raw_speaker: str
    text: str
    raw_text: str
    timestamp: str | None
    contains_sensitive_info: bool = False
    sensitive_tags: list[str] = field(default_factory=list)


@dataclass
class ProcessedConversation:
    """Structured conversation output produced by the Conversation Processing Engine."""

    call_id: str
    utterances: list[ProcessedUtterance]
    is_incomplete: bool
    has_malformed_segments: bool
    malformed_reasons: list[str]
    has_unknown_speakers: bool
    prompt_injection_detected: bool
    prompt_injection_signals: list[str]
    sensitive_info_count: int
    quality_warnings: list[str]


class ConversationProcessor:
    """Normalizes, validates, orders, and enriches raw call transcripts."""

    @staticmethod
    def normalize_speaker(raw_speaker: str | None) -> str:
        if not raw_speaker or not str(raw_speaker).strip():
            return "unknown"
        cleaned = str(raw_speaker).strip().lower().replace("-", "_").replace(" ", "_")
        if cleaned in _AGENT_ALIASES:
            return "agent"
        if cleaned in _CUSTOMER_ALIASES:
            return "customer"
        if cleaned in _SYSTEM_ALIASES:
            return "system"
        return "unknown"

    @staticmethod
    def normalize_text(raw_text: str) -> str:
        # Unicode NFKC normalization, remove control chars except newlines/spaces, collapse whitespace
        normalized = unicodedata.normalize("NFKC", raw_text)
        normalized = "".join(
            ch for ch in normalized if ch == "\n" or not unicodedata.category(ch).startswith("C")
        )
        return re.sub(r"\s+", " ", normalized).strip()

    @staticmethod
    def scan_sensitive(text: str) -> list[str]:
        tags: list[str] = []
        for tag, pattern in _SENSITIVE_SCAN_PATTERNS:
            if pattern.search(text):
                tags.append(tag)
        return tags

    def process(self, call_id: str, raw_transcript: list[dict]) -> ProcessedConversation:
        """Transform raw transcript segments into structured, ordered conversation data."""
        malformed_reasons: list[str] = []
        quality_warnings: list[str] = []
        processed_utterances: list[ProcessedUtterance] = []

        # Preserve explicit sequence_index/turn if present, else input order
        indexed_items = list(enumerate(raw_transcript))
        if raw_transcript and all(
            isinstance(seg, dict) and isinstance(seg.get("sequence"), int) for seg in raw_transcript
        ):
            indexed_items.sort(key=lambda pair: pair[1]["sequence"])

        has_unknown_speakers = False
        prompt_injection_signals: list[str] = []
        sensitive_info_count = 0

        for seq_idx, (_orig_idx, seg) in enumerate(indexed_items):
            if not isinstance(seg, dict):
                malformed_reasons.append(f"Segment {seq_idx} is not a JSON object")
                continue

            raw_speaker = str(seg.get("speaker") or "").strip()
            speaker = self.normalize_speaker(raw_speaker)
            if speaker == "unknown":
                has_unknown_speakers = True
                quality_warnings.append(f"Utterance {seq_idx} has missing or unrecognized speaker '{raw_speaker}'")

            raw_text_val = seg.get("text")
            if raw_text_val is None or not str(raw_text_val).strip():
                malformed_reasons.append(f"Utterance {seq_idx} has empty or missing text")
                continue

            raw_text = str(raw_text_val)
            clean_text = self.normalize_text(raw_text)
            ts = seg.get("timestamp")
            timestamp_str = str(ts).strip() if ts is not None and str(ts).strip() else None
            if timestamp_str is None:
                quality_warnings.append(f"Utterance {seq_idx} missing timestamp")

            sensitive_tags = self.scan_sensitive(clean_text)
            contains_sensitive = bool(sensitive_tags)
            if contains_sensitive:
                sensitive_info_count += 1

            inj = detect_prompt_injection(clean_text)
            if inj.detected:
                for sig in inj.matched_signals:
                    if sig not in prompt_injection_signals:
                        prompt_injection_signals.append(sig)

            processed_utterances.append(
                ProcessedUtterance(
                    sequence_index=len(processed_utterances),
                    speaker=speaker,
                    raw_speaker=raw_speaker or "missing",
                    text=clean_text,
                    raw_text=raw_text,
                    timestamp=timestamp_str,
                    contains_sensitive_info=contains_sensitive,
                    sensitive_tags=sensitive_tags,
                )
            )

        speakers_present = {u.speaker for u in processed_utterances}
        is_incomplete = (
            len(processed_utterances) < 2
            or ("agent" not in speakers_present and "unknown" not in speakers_present)
            or ("customer" not in speakers_present and "unknown" not in speakers_present)
        )
        if is_incomplete:
            quality_warnings.append("Conversation appears incomplete or missing one participant side")

        return ProcessedConversation(
            call_id=call_id,
            utterances=processed_utterances,
            is_incomplete=is_incomplete,
            has_malformed_segments=bool(malformed_reasons),
            malformed_reasons=malformed_reasons,
            has_unknown_speakers=has_unknown_speakers,
            prompt_injection_detected=bool(prompt_injection_signals),
            prompt_injection_signals=prompt_injection_signals,
            sensitive_info_count=sensitive_info_count,
            quality_warnings=quality_warnings,
        )
