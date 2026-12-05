"""Authentication and RBAC identity routes."""

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from src.api.dependencies import get_app_settings
from src.config import Settings
from src.security.auth import (
    AuthenticatedUser,
    authenticate_user,
    create_access_token,
    get_current_user,
)

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=256)


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str
    role: str


@router.post("/login", response_model=LoginResponse)
async def login(
    payload: LoginRequest,
    settings: Settings = Depends(get_app_settings),
) -> LoginResponse:
    """Authenticate reviewer or admin user and issue JWT token."""
    user = authenticate_user(payload.username, payload.password, settings=settings)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )
    token = create_access_token(user.username, user.role, settings=settings)
    return LoginResponse(
        access_token=token,
        username=user.username,
        role=user.role.value,
    )


@router.get("/me", response_model=AuthenticatedUser)
async def me(user: AuthenticatedUser = Depends(get_current_user)) -> AuthenticatedUser:
    """Return current authenticated user profile and role."""
    return user
