"""Sensitive data masking utilities for logs and audit telemetry."""

import re
from typing import Any

_SENSITIVE_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    # API keys / Bearer tokens
    (re.compile(r"\bsk-[A-Za-z0-9_-]{12,}\b"), "sk-***REDACTED***"),
    (re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._-]{16,}\b"), "Bearer ***REDACTED***"),
    # SSN
    (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "***-**-****"),
    # Credit card (13-19 digits with optional spaces/dashes)
    (re.compile(r"\b(?:\d[ -]*?){13,19}\b"), "****-****-****-****"),
    # Password / PIN / OTP mentions in key=value or prose
    (
        re.compile(r"(?i)\b(password|passcode|pin|otp|cvv|secret_key)\s*[:=]\s*['\"]?[^\s,'\";]+['\"]?"),
        r"\1=***REDACTED***",
    ),
]

_SENSITIVE_KEYS = frozenset(
    {
        "password",
        "password_hash",
        "passcode",
        "secret",
        "jwt_secret_key",
        "openai_api_key",
        "api_key",
        "token",
        "access_token",
        "authorization",
        "x-api-key",
        "otp",
        "cvv",
        "pin",
    }
)


def mask_sensitive_text(text: str) -> str:
    """Redact common secrets and PII patterns from log strings."""
    if not text:
        return text
    masked = text
    for pattern, replacement in _SENSITIVE_PATTERNS:
        masked = pattern.sub(replacement, masked)
    return masked


def mask_sensitive_dict(data: Any) -> Any:
    """Recursively redact sensitive keys and string values inside dictionaries/lists."""
    if isinstance(data, dict):
        sanitized: dict[str, Any] = {}
        for k, v in data.items():
            if str(k).lower() in _SENSITIVE_KEYS:
                sanitized[k] = "***REDACTED***"
            else:
                sanitized[k] = mask_sensitive_dict(v)
        return sanitized
    if isinstance(data, list):
        return [mask_sensitive_dict(item) for item in data]
    if isinstance(data, str):
        return mask_sensitive_text(data)
    return data
