"""Structured logging with secret and private-content redaction.

Mirai-Q must never log passwords, bearer tokens, private prompts or document
contents. This module installs a filter that redacts common secret-bearing
patterns before records reach any handler.
"""

from __future__ import annotations

import logging
import re
from typing import Any

_REDACTED = "***"
_SENSITIVE_KEYS = {
    "password",
    "password_hash",
    "passwd",
    "secret",
    "token",
    "access_token",
    "refresh_token",
    "authorization",
    "api_key",
    "apikey",
    "private_key",
    "prompt",
    "document_text",
    "content",
    "answer",
}

_PATTERNS = (
    re.compile(
        r"(?i)\b(password|passwd|secret|token|access_token|refresh_token|api[_-]?key|authorization)"
        r"\s*[:=]\s*(\"[^\"]*\"|'[^']*'|[^\s,;&]+)"
    ),
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._\-]+"),
)


def redact_text(value: str) -> str:
    """Redact secret-bearing substrings from a free-form string."""
    if not value:
        return value
    redacted = _PATTERNS[0].sub(lambda m: f"{m.group(1)}={_REDACTED}", value)
    redacted = _PATTERNS[1].sub(f"Bearer {_REDACTED}", redacted)
    return redacted


def redact_mapping(value: dict[str, Any]) -> dict[str, Any]:
    """Recursively redact sensitive keys from a mapping."""
    result: dict[str, Any] = {}
    for key, item in value.items():
        if str(key).lower() in _SENSITIVE_KEYS:
            result[key] = _REDACTED
        elif isinstance(item, dict):
            result[key] = redact_mapping(item)
        elif isinstance(item, (list, tuple)):
            result[key] = [
                redact_mapping(entry) if isinstance(entry, dict) else redact_text(str(entry))
                for entry in item
            ]
        elif isinstance(item, str):
            result[key] = redact_text(item)
        else:
            result[key] = item
    return result


class RedactionFilter(logging.Filter):
    """Filter that redacts secrets from log records in place."""

    def filter(self, record: logging.LogRecord) -> bool:  # noqa: A003
        try:
            if isinstance(record.msg, str):
                record.msg = redact_text(record.msg)
            if isinstance(record.args, dict):
                record.args = redact_mapping(record.args)
            elif isinstance(record.args, tuple):
                record.args = tuple(
                    redact_text(arg) if isinstance(arg, str) else arg for arg in record.args
                )
        except Exception:  # pragma: no cover - logging must never crash the app
            pass
        return True


class KeyValueFormatter(logging.Formatter):
    """Compact key/value formatter suitable for container log collection."""

    def format(self, record: logging.LogRecord) -> str:
        base = f"ts={self.formatTime(record, '%Y-%m-%dT%H:%M:%S%z')} level={record.levelname}"
        base += f" logger={record.name} msg={record.getMessage()}"
        if record.exc_info:
            base += f" exc={self.formatException(record.exc_info)}"
        return base


def configure_logging(app) -> None:
    """Attach the redaction filter and formatter to application loggers."""
    level = logging.DEBUG if app.config.get("DEBUG") else logging.INFO
    handler = logging.StreamHandler()
    handler.setFormatter(KeyValueFormatter())
    handler.addFilter(RedactionFilter())

    root = logging.getLogger()
    if not root.handlers:
        root.addHandler(handler)
    root.setLevel(level)

    app.logger.handlers = [handler]
    app.logger.setLevel(level)
    app.logger.propagate = False

    for name in ("werkzeug", "sqlalchemy.engine"):
        logging.getLogger(name).addFilter(RedactionFilter())
