"""Tiny run tracing: one log line per step with a run id and timing."""
import contextlib
import logging
import time
import uuid

_logger = logging.getLogger("Rafiq.Trace")


def new_run_id() -> str:
    """Short id that ties together the log lines of one request."""
    return uuid.uuid4().hex[:8]


@contextlib.contextmanager
def trace_step(name: str, run_id: str | None = None, **info):
    """Log how long a step took and whether it failed.

    Usage:  with trace_step("llm.invoke", provider="groq"): ...
    """
    rid = run_id or "-"
    start = time.perf_counter()
    status = "ok"
    try:
        yield
    except Exception as exc:
        status = f"error:{type(exc).__name__}"
        raise
    finally:
        ms = int((time.perf_counter() - start) * 1000)
        extra = " ".join(f"{k}={v}" for k, v in info.items())
        _logger.info("trace run=%s step=%s status=%s ms=%d %s", rid, name, status, ms, extra)
