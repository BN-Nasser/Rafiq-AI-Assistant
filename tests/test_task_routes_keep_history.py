"""The task routes keep the plan's history and never leave a run hanging.

/api/tasks/update used to rebuild the whole plan file: created_at became "now",
approved_at went back to null, every step went back to pending and the execution
log was emptied. /api/tasks/approve used to leave its job on "running" for ever
when the run raised, so the UI polled a job that would never finish.
"""
import asyncio
import json

import pytest

from agents.services.task_runner import engine as eng
from config.routes import runtime as runtime_mod
from config.routes import tasks as tasks_route


class FakeRequest:
    def __init__(self, payload):
        self._payload = payload

    async def json(self):
        return self._payload


class FakeBackground:
    def __init__(self):
        self.added = []

    def add_task(self, func, *args, **kwargs):
        self.added.append((func, args, kwargs))


@pytest.fixture()
def plan(tmp_path, monkeypatch):
    e = eng.TaskExecutionEngine(tasks_dir=str(tmp_path))
    path = e.generate_md(
        "Plan",
        [{"title": "First", "subtasks": [{"title": "A"}]},
         {"title": "Second"}],
        "test",
    )
    # an approved plan that has already run its first step
    e.approve(path)
    e.update_step_status(path, "1", "done")
    e._append_log(path, "First", "done")
    return e, path


def _run_update(payload):
    return asyncio.run(tasks_route.update_task_plan(FakeRequest(payload)))


def test_update_keeps_created_at_and_approval(plan):
    e, path = plan
    before = open(path, encoding="utf-8").read()
    created = [l for l in before.splitlines() if l.startswith("created_at:")][0]

    payload = {
        "filepath": path,
        "tasks": [{"title": "1. First", "subtasks": [{"title": "A"}]},
                  {"title": "Second"}],
    }
    _run_update(payload)

    after = open(path, encoding="utf-8").read()
    assert created in after, "created_at must not be replaced"
    assert "status: approved" in after
    assert "approved_at: null" not in after


def test_update_keeps_the_execution_log(plan):
    e, path = plan
    _run_update({"filepath": path, "tasks": [{"title": "1. First"}]})

    after = open(path, encoding="utf-8").read()
    assert "| Done" in after, "the run's log rows must survive an edit"
    assert "## Execution Log" in after


def test_update_keeps_the_status_of_a_step_that_is_still_there(plan):
    e, path = plan
    _run_update({
        "filepath": path,
        "tasks": [{"title": "1. First", "subtasks": [{"title": "A"}]},
                  {"title": "Brand new"}],
    })

    after = open(path, encoding="utf-8").read()
    assert "- [x] **1. First** `[done]`" in after, "a done step stays done"
    assert "- [ ] **Brand new** `[pending]`" in after, "a new step starts pending"
    assert "- [ ] A `[pending]`" in after


def test_update_keeps_attachments(plan):
    e, path = plan
    _run_update({
        "filepath": path,
        "tasks": [{"title": "1. First", "attachments": [{"name": "draft.pdf"}]}],
    })
    assert '"name": "draft.pdf"' in open(path, encoding="utf-8").read()


def test_update_leaves_no_temp_file(plan):
    e, path = plan
    _run_update({"filepath": path, "tasks": [{"title": "1. First"}]})
    import os
    assert [n for n in os.listdir(os.path.dirname(path)) if n.endswith(".tmp")] == []


def test_a_run_that_raises_ends_the_job_as_failed(plan, monkeypatch):
    e, path = plan

    async def boom(self, filepath, on_step_done=None):
        raise RuntimeError("model offline")

    monkeypatch.setattr(eng.TaskExecutionEngine, "execute", boom)
    monkeypatch.setattr(tasks_route, "TaskExecutionEngine", eng.TaskExecutionEngine)

    bg = FakeBackground()
    response = asyncio.run(
        tasks_route.approve_task_plan(FakeRequest({"filepath": path}), bg)
    )
    jid = response["job_id"]
    assert len(bg.added) == 1

    func, args, kwargs = bg.added[0]
    asyncio.run(func(*args, **kwargs))

    job = runtime_mod.jobs[jid]
    assert job["status"] == "failed", "a failed run must not stay on running"
    assert "model offline" in job["reply"]
    assert job["state"]["error"] == "model offline"


def test_a_finished_run_ends_the_job_as_completed(plan, monkeypatch):
    e, path = plan

    async def ok(self, filepath, on_step_done=None):
        return {"total": 2, "done": 2, "failed": 0, "skipped": 0}

    monkeypatch.setattr(eng.TaskExecutionEngine, "execute", ok)
    monkeypatch.setattr(tasks_route, "TaskExecutionEngine", eng.TaskExecutionEngine)

    bg = FakeBackground()
    response = asyncio.run(
        tasks_route.approve_task_plan(FakeRequest({"filepath": path}), bg)
    )
    jid = response["job_id"]
    func, args, kwargs = bg.added[0]
    asyncio.run(func(*args, **kwargs))

    job = runtime_mod.jobs[jid]
    assert job["status"] == "completed"
    assert "Complete" in job["reply"]
