"""Security utilities: RBAC authentication, password hashing, PII masking, prompt-injection isolation, and rate limiting."""

from src.security.auth import (
    Role,
    TokenPayload,
    authenticate_user,
    create_access_token,
    get_current_user,
    hash_password,
    require_roles,
    verify_password,
)
from src.security.masking import mask_sensitive_dict, mask_sensitive_text
from src.security.rate_limiter import InMemoryRateLimiter
from src.security.sanitizer import (
    detect_prompt_injection,
    wrap_untrusted_transcript,
)

__all__ = [
    "InMemoryRateLimiter",
    "Role",
    "TokenPayload",
    "authenticate_user",
    "create_access_token",
    "detect_prompt_injection",
    "get_current_user",
    "hash_password",
    "mask_sensitive_dict",
    "mask_sensitive_text",
    "require_roles",
    "verify_password",
    "wrap_untrusted_transcript",
]
