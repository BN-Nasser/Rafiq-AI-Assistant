"""Offline agent checks: no network, no API keys, fake models only.

Run:  python -m pytest tests/test_agent_evals.py
"""
import pytest

pytest.importorskip("tenacity")
from tenacity import wait_none  # noqa: E402
import utils.model_router as mr  # noqa: E402
from utils.trace import new_run_id, trace_step  # noqa: E402


class FakeLLM:
    """Fails `fail_times` times with `error`, then answers."""

    def __init__(self, fail_times=0, error=RuntimeError("temporary glitch"), answer="ok"):
        self.calls = 0
        self.fail_times = fail_times
        self.error = error
        self.answer = answer

    def invoke(self, *args, **kwargs):
        self.calls += 1
        if self.calls <= self.fail_times:
            raise self.error
        return self.answer


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(mr, "wait_exponential", lambda **kw: wait_none())


def test_golden_answer_passes_through():
    assert mr.SafeLLMWrapper(FakeLLM(answer="hello")).invoke("hi") == "hello"


def test_forbidden_kwargs_are_stripped():
    w = mr.SafeLLMWrapper(FakeLLM())
    assert w._sanitize_kwargs({"logprobs": 1, "temperature": 0.2}) == {"temperature": 0.2}


def test_transient_error_is_retried():
    llm = FakeLLM(fail_times=2)
    assert mr.SafeLLMWrapper(llm).invoke("hi") == "ok"
    assert llm.calls == 3


def test_bad_key_is_not_retried():
    llm = FakeLLM(fail_times=5, error=RuntimeError("401 Unauthorized: invalid_api_key"))
    with pytest.raises(RuntimeError):
        mr.SafeLLMWrapper(llm).invoke("hi")
    assert llm.calls == 1


def test_rate_limit_gives_friendly_message():
    llm = FakeLLM(fail_times=9, error=RuntimeError("429 rate_limit"))
    with pytest.raises(Exception, match="Quota Exceeded"):
        mr.SafeLLMWrapper(llm, provider="groq").invoke("hi")


def test_fallback_model_used_when_main_keeps_failing():
    main, backup = FakeLLM(fail_times=9), FakeLLM(answer="from backup")
    assert mr.SafeLLMWrapper(main, fallback=backup).invoke("hi") == "from backup"
    assert main.calls == 3 and backup.calls == 1


def test_no_fallback_means_same_error_as_before():
    with pytest.raises(RuntimeError, match="temporary glitch"):
        mr.SafeLLMWrapper(FakeLLM(fail_times=9)).invoke("hi")


def test_trace_logs_step_and_error(caplog):
    caplog.set_level("INFO", logger="Rafiq.Trace")
    with trace_step("demo", run_id=new_run_id(), k="v"):
        pass
    with pytest.raises(ValueError):
        with trace_step("boom"):
            raise ValueError("x")
    text = caplog.text
    assert "step=demo status=ok" in text and "step=boom status=error:ValueError" in text
