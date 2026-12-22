"""A crashed chat run shows a fixed sentence, not the raw exception.

The exception text can quote the message, a document or a provider's own error
body, and it used to be handed to the browser and printed with a traceback. The
log keeps the error type; the page gets a fixed sentence. A quota message is
already written for a person, so it still reaches them.
"""
import asyncio
import logging

import config.routes.runtime as runtime


def _run(monkeypatch, exc_text):
    class Boom:
        async def astream(self, state, config):
            raise RuntimeError(exc_text)
            yield {}  # pragma: no cover

    monkeypatch.setattr(runtime, "pipeline", Boom())
    runtime.jobs.clear()
    runtime.jobs["job-1"] = {"status": "pending", "state": {}, "reply": ""}
    asyncio.run(runtime.run_pipeline_task("job-1", {}))
    return runtime.jobs["job-1"]


def test_a_crashed_run_reports_a_fixed_sentence(monkeypatch, caplog):
    secret = "provider said: the user's secret draft text"
    with caplog.at_level(logging.ERROR):
        job = _run(monkeypatch, secret)
    assert job["status"] == "error"
    assert job["error"] == runtime.FAILED_MESSAGE
    assert secret not in job["error"]
    assert secret not in job["reply"]
    assert "something went wrong" in job["reply"]
    logged = " ".join(r.getMessage() for r in caplog.records)
    assert secret not in logged
    assert "RuntimeError" in logged


def test_a_quota_message_still_reaches_the_user(monkeypatch):
    quota = "Quota Exceeded: the daily limit is used up"
    job = _run(monkeypatch, quota)
    assert job["status"] == "error"
    assert job["error"] == quota
    assert job["reply"] == quota
