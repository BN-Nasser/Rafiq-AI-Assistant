import json
import logging

import pytest

from core.health import aggregate
from core.observability import JsonFormatter, new_trace_id, redact
from core.retry import CircuitBreaker, retry_call


def test_retry_recovers():
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        if calls["n"] < 3:
            raise ConnectionError("boom")
        return "ok"

    assert retry_call(flaky, sleep=lambda _: None) == "ok"
    assert calls["n"] == 3


def test_retry_never_repeats_non_idempotent():
    calls = {"n": 0}

    def destructive():
        calls["n"] += 1
        raise RuntimeError("failed")

    with pytest.raises(RuntimeError):
        retry_call(destructive, idempotent=False, sleep=lambda _: None)
    assert calls["n"] == 1


def test_circuit_breaker_opens_and_recovers():
    now = [0.0]
    breaker = CircuitBreaker(failures=2, cooldown=10, clock=lambda: now[0])

    def fail():
        raise RuntimeError("down")

    for _ in range(2):
        with pytest.raises(RuntimeError):
            breaker.call(fail)
    assert breaker.is_open
    with pytest.raises(RuntimeError, match="circuit breaker open"):
        breaker.call(lambda: "ok")
    now[0] = 11.0
    assert breaker.call(lambda: "ok") == "ok"


def test_redact_hides_secrets():
    out = redact({"api_key": "x", "nested": {"token": "y"}, "count": 2})
    assert out == {"api_key": "[redacted]",
                   "nested": {"token": "[redacted]"}, "count": 2}


def test_json_formatter_includes_trace_and_redacts():
    new_trace_id()
    record = logging.LogRecord("rafiq", logging.INFO, __file__, 1,
                               "tool_run", (), None)
    record.fields = {"tool": "search", "password": "hunter2"}
    payload = json.loads(JsonFormatter().format(record))
    assert payload["event"] == "tool_run"
    assert payload["trace_id"]
    assert payload["password"] == "[redacted]"


def test_health_aggregation_is_honest():
    assert aggregate({"a": "ready"})["status"] == "healthy"
    assert aggregate({"a": "ready", "b": "unknown"})["status"] == "unknown"
    assert aggregate({"a": "ready", "b": "error"})["status"] == "error"
    assert aggregate({})["status"] == "unknown"
