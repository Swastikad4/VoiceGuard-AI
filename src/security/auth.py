"""Authentication, password hashing, and Role-Based Access Control (RBAC)."""

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from enum import StrEnum
from typing import Callable

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from src.config import Settings, get_settings


class Role(StrEnum):
    """Authorized user roles for VoiceGuard AI."""

    ADMIN = "admin"
    REVIEWER = "reviewer"
    VIEWER = "viewer"


class TokenPayload(BaseModel):
    """Decoded JWT identity payload."""

    sub: str
    role: Role
    exp: int


class AuthenticatedUser(BaseModel):
    """Authenticated principal attached to protected requests."""

    username: str
    role: Role


_bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str, salt: str | None = None) -> str:
    """Hash a password using PBKDF2-HMAC-SHA256 with a per-user random salt."""
    actual_salt = salt or secrets.token_hex(16)
    derived = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        actual_salt.encode("utf-8"),
        200_000,
    ).hex()
    return f"pbkdf2_sha256$200000${actual_salt}${derived}"


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a password against a stored PBKDF2-HMAC-SHA256 hash in constant time."""
    try:
        scheme, iterations_str, salt, expected_hex = password_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        iterations = int(iterations_str)
    except ValueError:
        return False

    derived = hashlib.pbkdf2_hmac(
        "sha256",
        plain_password.encode("utf-8"),
        salt.encode("utf-8"),
        iterations,
    ).hex()
    return hmac.compare_digest(derived, expected_hex)


def _get_demo_user_store(settings: Settings) -> dict[str, tuple[str, Role]]:
    """Build in-memory credential store from environment configuration."""
    return {
        settings.demo_admin_username: (
            hash_password(settings.demo_admin_password),
            Role.ADMIN,
        ),
        settings.demo_reviewer_username: (
            hash_password(settings.demo_reviewer_password),
            Role.REVIEWER,
        ),
    }


def authenticate_user(
    username: str, password: str, settings: Settings | None = None
) -> AuthenticatedUser | None:
    """Authenticate username/password against configured users."""
    cfg = settings or get_settings()
    store = _get_demo_user_store(cfg)
    entry = store.get(username)
    if entry is None:
        return None
    pw_hash, role = entry
    if not verify_password(password, pw_hash):
        return None
    return AuthenticatedUser(username=username, role=role)


def create_access_token(
    username: str, role: Role, settings: Settings | None = None
) -> str:
    """Issue a signed JWT access token."""
    cfg = settings or get_settings()
    expire = datetime.now(timezone.utc) + timedelta(minutes=cfg.jwt_expire_minutes)
    payload = {
        "sub": username,
        "role": role.value,
        "exp": int(expire.timestamp()),
    }
    return jwt.encode(payload, cfg.jwt_secret_key, algorithm=cfg.jwt_algorithm)


def decode_access_token(token: str, settings: Settings | None = None) -> TokenPayload:
    """Decode and validate a signed JWT token."""
    cfg = settings or get_settings()
    try:
        raw = jwt.decode(token, cfg.jwt_secret_key, algorithms=[cfg.jwt_algorithm])
        return TokenPayload(**raw)
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    settings: Settings = Depends(get_settings),
) -> AuthenticatedUser:
    """Extract and validate authenticated user from Bearer JWT."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required for this operation",
            headers={"WWW-Authenticate": "Bearer"},
        )
    payload = decode_access_token(credentials.credentials, settings)
    return AuthenticatedUser(username=payload.sub, role=payload.role)


def require_roles(*allowed_roles: Role) -> Callable[..., AuthenticatedUser]:
    """FastAPI dependency enforcing RBAC roles."""

    async def _role_guard(
        user: AuthenticatedUser = Depends(get_current_user),
    ) -> AuthenticatedUser:
        if user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{user.role.value}' lacks permission for this action",
            )
        return user

    return _role_guard
