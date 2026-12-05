"""HTTP middleware for correlation IDs, payload size limits, rate limiting, and error handling."""

import uuid

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from src.monitoring.logger import clear_correlation_id, get_logger, set_correlation_id
from src.security.rate_limiter import InMemoryRateLimiter

logger = get_logger("api.middleware")


class CorrelationAndSecurityMiddleware(BaseHTTPMiddleware):
    """Attaches correlation IDs, enforces max body size, and applies per-IP rate limiting."""

    def __init__(self, app, max_payload_bytes: int, rate_limiter: InMemoryRateLimiter) -> None:
        super().__init__(app)
        self.max_payload_bytes = max_payload_bytes
        self.rate_limiter = rate_limiter

    async def dispatch(self, request: Request, call_next):
        correlation_id = request.headers.get("X-Correlation-ID") or f"req-{uuid.uuid4().hex[:12]}"
        set_correlation_id(correlation_id)

        try:
            # Enforce payload size cap (Invariant 10)
            content_length = request.headers.get("content-length")
            if content_length is not None:
                try:
                    if int(content_length) > self.max_payload_bytes:
                        return JSONResponse(
                            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                            content={
                                "error": "payload_too_large",
                                "detail": f"Request payload exceeds {self.max_payload_bytes} byte limit",
                                "correlation_id": correlation_id,
                            },
                        )
                except ValueError:
                    return JSONResponse(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        content={
                            "error": "invalid_content_length",
                            "detail": "Malformed Content-Length header",
                            "correlation_id": correlation_id,
                        },
                    )

            client_ip = request.client.host if request.client else "unknown"
            allowed, remaining = await self.rate_limiter.is_allowed(client_ip)
            if not allowed:
                return JSONResponse(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    content={
                        "error": "rate_limit_exceeded",
                        "detail": "Too many requests; please retry shortly.",
                        "correlation_id": correlation_id,
                    },
                )

            response = await call_next(request)
            response.headers["X-Correlation-ID"] = correlation_id
            response.headers["X-RateLimit-Remaining"] = str(remaining)
            return response
        finally:
            clear_correlation_id()


def register_exception_handlers(app: FastAPI) -> None:
    """Register centralized exception handlers for uniform JSON error responses."""

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(_request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={
                "error": "validation_error",
                "detail": "Input payload validation failed",
                "errors": exc.errors(),
            },
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception):
        logger.exception("Unhandled server exception: %s", exc)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error": "internal_server_error",
                "detail": "An unexpected internal error occurred.",
            },
        )
