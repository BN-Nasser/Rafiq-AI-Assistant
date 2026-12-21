"""One unreadable plan must not hide every plan.

/api/tasks/list parsed each file with no guard: an unreadable file raised and
took the whole response with it, so a single bad file made the plan list empty
for the user.
"""
import asyncio
import logging
import os

import pytest

from agents.services.task_runner import engine as eng
from config.routes import tasks as tasks_route


@pytest.fixture()
def tasks_dir(tmp_path, monkeypatch):
    d = tmp_path / "tasks"
    d.mkdir()
    e = eng.TaskExecutionEngine(tasks_dir=str(d))
    e.generate_md("First plan", [{"title": "one"}], "web")
    e.generate_md("Second plan", [{"title": "two"}], "web")
    monkeypatch.setattr(
        tasks_route, "TaskExecutionEngine",
        lambda: eng.TaskExecutionEngine(tasks_dir=str(d)),
    )
    return d


def _list():
    return asyncio.run(tasks_route.list_task_plans())


def test_all_plans_are_listed(tasks_dir):
    result = _list()
    assert len(result["plans"]) == 2
    assert result["unreadable"] == 0


def test_an_unreadable_plan_is_skipped_and_counted(tasks_dir, caplog):
    bad = tasks_dir / "zzz_broken.md"
    bad.write_text("---\nid: x\n---\n", encoding="utf-8")
    os.chmod(bad, 0o000)

    try:
        with caplog.at_level(logging.DEBUG, logger="Rafiq.Server"):
            result = _list()
    finally:
        os.chmod(bad, 0o600)

    assert len(result["plans"]) == 2, "the readable plans must still be listed"
    assert result["unreadable"] == 1
    records = [r for r in caplog.records if "task plan" in r.getMessage()]
    assert records, "the skipped file must be logged"
    for record in records:
        assert record.exc_info is None
        assert "zzz_broken" not in record.getMessage(), "the plan file name is not logged"


def test_a_missing_tasks_directory_answers_an_empty_list(tmp_path, monkeypatch):
    missing = tmp_path / "gone"

    class BrokenEngine:
        tasks_dir = str(missing)

    monkeypatch.setattr(tasks_route, "TaskExecutionEngine", BrokenEngine)
    result = asyncio.run(tasks_route.list_task_plans())
    assert result == {"plans": [], "unreadable": 0}
