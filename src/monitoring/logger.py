"""Structured logging with correlation ID propagation and sensitive data masking."""

import contextvars
import json
import logging
import sys
from datetime import datetime, timezone
from typing import Any

from src.security.masking import mask_sensitive_dict, mask_sensitive_text

_correlation_id_var: contextvars.ContextVar[str] = contextvars.ContextVar(
    "correlation_id", default="-"
)


def set_correlation_id(correlation_id: str) -> None:
    """Bind a request or job correlation ID to the current async context."""
    _correlation_id_var.set(correlation_id)


def get_correlation_id() -> str:
    """Retrieve the active correlation ID from context."""
    return _correlation_id_var.get()


def clear_correlation_id() -> None:
    """Reset the active correlation ID."""
    _correlation_id_var.set("-")


class StructuredJsonFormatter(logging.Formatter):
    """JSON log formatter that injects correlation IDs and masks sensitive data."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "correlation_id": get_correlation_id(),
            "message": mask_sensitive_text(record.getMessage()),
        }
        extra_data = getattr(record, "extra_data", None)
        if isinstance(extra_data, dict):
            payload["context"] = mask_sensitive_dict(extra_data)
        if record.exc_info:
            payload["exception"] = mask_sensitive_text(self.formatException(record.exc_info))
        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO", log_format: str = "json") -> None:
    """Configure root logging handler and formatter."""
    root = logging.getLogger("voiceguard")
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    root.handlers.clear()

    handler = logging.StreamHandler(sys.stdout)
    if log_format == "json":
        handler.setFormatter(StructuredJsonFormatter())
    else:
        handler.setFormatter(
            logging.Formatter("%(asctime)s [%(levelname)s] %(name)s - %(message)s")
        )
    root.addHandler(handler)
    root.propagate = False


def get_logger(name: str) -> logging.Logger:
    """Return a child logger under the voiceguard namespace."""
    return logging.getLogger(f"voiceguard.{name}")
