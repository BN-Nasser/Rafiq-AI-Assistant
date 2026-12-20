"""The status stream always ends, and says what happened.

The stream used to close only on "completed" or "error". A task-plan run that
raised is recorded as "failed", which fell through both branches, so the page
kept the connection open on "Executing Plan..." for ever. An unknown job (the
server restarted and the job table is in memory) answered with a bare 404 that
the EventSource client cannot read, so it looked like a silent failure.
"""
import asyncio
import json

import pytest

from config.routes import chat


async def _collect(job_id, timeout=3.0):
    response = await chat.get_status(job_id)

    async def drain():
        items = []
        async for item in response.body_iterator:
            items.append(item)
        return items

    return await asyncio.wait_for(drain(), timeout)


@pytest.fixture(autouse=True)
def clean_jobs():
    before = set(chat.jobs)
    yield
    for job_id in set(chat.jobs) - before:
        chat.jobs.pop(job_id, None)


def test_a_failed_run_ends_the_stream_with_its_reply():
    chat.jobs["job-failed"] = {
        "status": "failed",
        "reply": "⚠️ **Task Plan Stopped** - the run stopped with an error",
        "state": {"intent": "task_execution"},
        "events": [],
    }

    items = asyncio.run(_collect("job-failed"))

    assert len(items) == 1, "a failed run must close the stream"
    assert items[0]["event"] == "done"
    payload = json.loads(items[0]["data"])
    assert payload["reply"].startswith("⚠️ **Task Plan Stopped**")
    assert payload["state"]["intent"] == "task_execution"


def test_a_completed_run_flushes_its_progress_then_ends():
    chat.jobs["job-ok"] = {
        "status": "completed",
        "reply": "✅ **Task Plan Complete**",
        "state": {},
        "events": [{"event": "progress", "data": json.dumps({"step": "First", "status": "done"})}],
    }

    items = asyncio.run(_collect("job-ok"))

    assert [i["event"] for i in items] == ["progress", "done"]
    assert json.loads(items[0]["data"])["step"] == "First"
    assert json.loads(items[1]["data"])["reply"].startswith("✅")


def test_an_errored_run_ends_with_an_error_event():
    chat.jobs["job-err"] = {
        "status": "error",
        "error": "model offline",
        "reply": "Sorry",
        "state": {},
        "events": [],
    }

    items = asyncio.run(_collect("job-err"))

    assert [i["event"] for i in items] == ["error"]
    assert json.loads(items[0]["data"])["message"] == "model offline"


def test_an_unknown_job_says_so_instead_of_failing_silently():
    items = asyncio.run(_collect("job-that-never-existed"))

    assert len(items) == 1
    assert items[0]["event"] == "done"
    reply = json.loads(items[0]["data"])["reply"]
    assert "not found" in reply.lower()
    assert "restart" in reply.lower()
