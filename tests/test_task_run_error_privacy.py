"""A plan run that raises shows a fixed sentence, not the exception text.

The reply, the job state and the error event all reach the page, and the
exception text can quote a step's prompt or a provider's error body. The log
keeps the error type; the page gets a fixed sentence plus the honest count of
what ran before the error.
"""
import asyncio
import json
import logging

from fastapi import BackgroundTasks

import config.routes.tasks as tasks_route
from config.routes.runtime import jobs

SECRET = "provider said: the user's secret step text"


class _Request:
    def __init__(self, payload):
        self._payload = payload

    async def json(self):
        return self._payload


class _Engine:
    def approve(self, filepath):
        pass

    async def execute(self, filepath, on_step_done):
        raise RuntimeError(SECRET)


def _run(monkeypatch, tmp_path):
    plan = tmp_path / "plan.md"
    plan.write_text("# plan\n", encoding="utf-8")
    monkeypatch.setattr(tasks_route, "TaskExecutionEngine", lambda: _Engine())
    background = BackgroundTasks()
    response = asyncio.run(
        tasks_route.approve_task_plan(_Request({"filepath": str(plan)}), background)
    )
    job_id = response["job_id"]
    asyncio.run(background())
    return jobs[job_id]


def test_a_crashed_run_reports_a_fixed_sentence(monkeypatch, tmp_path, caplog):
    jobs.clear()
    with caplog.at_level(logging.ERROR):
        job = _run(monkeypatch, tmp_path)

    assert job["status"] == "failed"
    assert job["state"]["error"] == tasks_route.RUN_FAILED_MESSAGE
    event = json.loads(job["events"][-1]["data"])
    assert event["error"] == tasks_route.RUN_FAILED_MESSAGE
    assert SECRET not in job["reply"]
    assert SECRET not in json.dumps(job["state"])
    assert SECRET not in json.dumps(job["events"])
    assert "after 0 step(s)" in job["reply"]
    assert "The details are in the server log." in job["reply"]

    logged = " ".join(r.getMessage() for r in caplog.records)
    assert SECRET not in logged
    assert "RuntimeError" in logged
