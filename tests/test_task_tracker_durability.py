"""The task tracker keeps the user's history instead of replacing it.

A tracker file that could not be read used to be replaced with empty stats on
the next write, and a write that failed was dropped after a log line. Both are
tested here with a tracker file pointed at a temporary path.
"""
import json
import os

import pytest

from agents.services.task_runner import tracker as tr


@pytest.fixture()
def tracker_path(tmp_path, monkeypatch):
    path = tmp_path / "data" / "tasks" / ".tracker.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(tr, "TRACKER_FILE", str(path))
    return path


def _record(tracker):
    return tracker.record_step(
        task_id="task_1",
        task_title="Test step",
        task_type="code",
        status="done",
        elapsed=1.5,
    )


def test_a_normal_step_is_saved_and_returns_true(tracker_path):
    t = tr.TaskTracker()
    assert _record(t) is True
    saved = json.loads(tracker_path.read_text(encoding="utf-8"))
    assert saved["totals"]["done"] == 1
    assert saved["sessions"][0]["title"] == "Test step"


def test_unreadable_file_is_kept_beside_it_before_new_stats(tracker_path):
    garbage = '{"sessions": [{"title": "old"'
    tracker_path.write_text(garbage, encoding="utf-8")

    t = tr.TaskTracker()
    assert t._data["sessions"] == []

    backups = [p for p in os.listdir(tracker_path.parent) if ".corrupt-" in p]
    assert len(backups) == 1, "the unreadable file must be kept"
    kept = (tracker_path.parent / backups[0]).read_text(encoding="utf-8")
    assert kept == garbage, "the kept copy must be the original bytes"

    assert _record(t) is True
    assert json.loads(tracker_path.read_text(encoding="utf-8"))["totals"]["done"] == 1
    assert (tracker_path.parent / backups[0]).read_text(encoding="utf-8") == garbage


def test_json_that_is_not_an_object_is_treated_as_unreadable(tracker_path):
    tracker_path.write_text("[1, 2, 3]", encoding="utf-8")
    t = tr.TaskTracker()
    assert t._data["sessions"] == []
    assert [p for p in os.listdir(tracker_path.parent) if ".corrupt-" in p]


def test_no_backup_means_no_write(tracker_path, monkeypatch):
    original = "not json at all"
    tracker_path.write_text(original, encoding="utf-8")

    def cannot_copy(src, dst):
        raise OSError("no space left on device")

    monkeypatch.setattr(tr.shutil, "copy2", cannot_copy)

    t = tr.TaskTracker()
    assert _record(t) is False, "nothing may be written when the original could not be kept"
    assert tracker_path.read_text(encoding="utf-8") == original


def test_a_failed_write_is_reported_not_swallowed(tracker_path, monkeypatch):
    t = tr.TaskTracker()
    _record(t)
    before = tracker_path.read_text(encoding="utf-8")

    def refuse(src, dst):
        raise OSError("read-only file system")

    monkeypatch.setattr(tr.os, "replace", refuse)

    assert _record(t) is False
    assert tracker_path.read_text(encoding="utf-8") == before, "the saved history must be intact"
    leftovers = [p for p in os.listdir(tracker_path.parent) if p.endswith(".tmp")]
    assert leftovers == []
