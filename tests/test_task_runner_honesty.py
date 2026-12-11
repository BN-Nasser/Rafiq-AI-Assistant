import asyncio

import pytest

from agents.services.task_runner import engine as eng


PLAN = """---
status: approved
---

# Test plan

- [ ] **Call the dentist** `[pending]`
- [ ] **Buy milk** `[pending]`
"""


def _engine(tmp_path, monkeypatch):
    e = eng.TaskExecutionEngine(tasks_dir=str(tmp_path))

    async def no_notify(task, status, result=None):
        return None

    monkeypatch.setattr(e.notifier, "notify_all", no_notify)
    return e


def test_non_code_steps_are_skipped_not_done(tmp_path, monkeypatch):
    """The runner used to mark every non-code step done without doing anything."""
    e = _engine(tmp_path, monkeypatch)
    plan = tmp_path / "plan.md"
    plan.write_text(PLAN, encoding="utf-8")

    out = asyncio.run(e.execute(str(plan)))

    assert out["total"] == 2
    assert out["done"] == 0
    assert out["skipped"] == 2
    assert out["failed"] == 0

    text = plan.read_text(encoding="utf-8")
    assert "[skipped]" in text
    assert "- [x]" not in text


def test_already_done_steps_stay_done(tmp_path, monkeypatch):
    e = _engine(tmp_path, monkeypatch)
    plan = tmp_path / "plan.md"
    plan.write_text(
        "---\nstatus: approved\n---\n\n# Plan\n\n- [x] **Done thing** `[done]`\n",
        encoding="utf-8",
    )
    out = asyncio.run(e.execute(str(plan)))
    assert out["done"] == 1
    assert out["skipped"] == 0
