"""Structured JSON logging with Correlation-ID propagation and PII/secret scrubbing."""

from __future__ import annotations

import contextvars
import json
import logging
import re
from datetime import UTC, datetime
from typing import Any

correlation_id_ctx: contextvars.ContextVar[str] = contextvars.ContextVar(
    "correlation_id", default=""
)

_SENSITIVE_KEYS = frozenset(
    {
        "password",
        "password_hash",
        "authorization",
        "token",
        "access_token",
        "refresh_token",
        "jwt",
        "secret",
        "hmac_secret",
        "x-signature",
    }
)
_BEARER_PATTERN = re.compile(r"(Bearer\s+)[A-Za-z0-9\-_]+\.[A-Za-z0-9\-_]+\.[A-Za-z0-9\-_]+")
_ARGON_PATTERN = re.compile(r"\$argon2[a-z]+\$[^\s\"']+")


def scrub_sensitive_data(value: Any) -> Any:
    """Recursively scrub passwords, hashes, and JWT tokens before logging or error emission."""
    if isinstance(value, dict):
        return {
            k: "[REDACTED]" if str(k).lower() in _SENSITIVE_KEYS else scrub_sensitive_data(v)
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [scrub_sensitive_data(item) for item in value]
    if isinstance(value, str):
        cleaned = _BEARER_PATTERN.sub(r"\1[REDACTED]", value)
        cleaned = _ARGON_PATTERN.sub("[REDACTED_HASH]", cleaned)
        return cleaned
    return value


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "correlation_id": correlation_id_ctx.get() or None,
            "message": scrub_sensitive_data(record.getMessage()),
        }
        if hasattr(record, "extra_data") and isinstance(record.extra_data, dict):
            payload["data"] = scrub_sensitive_data(record.extra_data)
        return json.dumps(payload, default=str)


def configure_logging() -> logging.Logger:
    logger = logging.getLogger("paylink")
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    return logger
