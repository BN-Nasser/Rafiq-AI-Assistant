"""Structured logging + trace context.

One JSON line per event with a trace id, so a request can be followed
across agents/services. Secrets are redacted by key name before emit;
message bodies should never be logged (existing Rafiq rule).
"""
from __future__ import annotations

import json
import logging
import time
import uuid
from contextvars import ContextVar
from typing import Any

_trace_id: ContextVar[str] = ContextVar("rafiq_trace_id", default="")
_SENSITIVE = ("token", "secret", "password", "api_key", "authorization",
              "cookie", "credential")


def new_trace_id() -> str:
    tid = uuid.uuid4().hex[:16]
    _trace_id.set(tid)
    return tid


def current_trace_id() -> str:
    return _trace_id.get()


def redact(fields: dict[str, Any]) -> dict[str, Any]:
    out = {}
    for key, value in fields.items():
        if any(s in key.lower() for s in _SENSITIVE):
            out[key] = "[redacted]"
        elif isinstance(value, dict):
            out[key] = redact(value)
        else:
            out[key] = value
    return out


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z",
                                time.localtime(record.created)),
            "level": record.levelname,
            "logger": record.name,
            "trace_id": current_trace_id() or None,
            "event": record.getMessage(),
        }
        fields = getattr(record, "fields", None)
        if isinstance(fields, dict):
            payload.update(redact(fields))
        return json.dumps(payload, ensure_ascii=False, default=str)


def get_logger(name: str = "rafiq") -> logging.Logger:
    logger = logging.getLogger(name)
    if not any(isinstance(h.formatter, JsonFormatter)
               for h in logger.handlers):
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
        logger.propagate = False
    return logger


def log_event(logger: logging.Logger, event: str, **fields: Any) -> None:
    logger.info(event, extra={"fields": fields})
