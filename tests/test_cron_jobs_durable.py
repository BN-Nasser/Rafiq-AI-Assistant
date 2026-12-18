"""Scheduled reminders were saved in place, and a failed save still said yes.

CronManager wrote data/cronjobs.json in place and swallowed write errors, so a
failed save left the user told "job created" for a reminder that existed only
in memory, and a failed delete reported "removed" for a job that would run
again after a restart. An unreadable file was replaced by an empty list on the
next save, losing every reminder it held.
"""
import json

import pytest

import agents.services.cron_scheduler as cron_module
from agents.tools.cronjob_tool import cronjob


def _manager(tmp_path, monkeypatch, name="cronjobs.json"):
    monkeypatch.setattr(cron_module, "AsyncIOScheduler", lambda: _Scheduler())
    manager = cron_module.CronManager(data_file=str(tmp_path / name))
    # Scheduling a real job is not what these tests are about.
    monkeypatch.setattr(manager, "_schedule_apscheduler_job", lambda *a, **k: None)
    return manager


class _Scheduler:
    def start(self):
        pass

    def add_job(self, *a, **k):
        pass

    def remove_job(self, *a, **k):
        pass


def test_a_created_job_is_on_disk(tmp_path, monkeypatch):
    manager = _manager(tmp_path, monkeypatch)

    job_id = manager.add_job("drink water", "0 9 * * *", "Water", "telegram", "chat-1")

    saved = json.loads((tmp_path / "cronjobs.json").read_text(encoding="utf-8"))
    assert job_id in saved
    assert saved[job_id]["prompt"] == "drink water"
    # no temp file left behind
    assert [p.name for p in tmp_path.iterdir()] == ["cronjobs.json"]


def test_a_failed_save_does_not_claim_the_job_was_created(tmp_path, monkeypatch):
    manager = _manager(tmp_path, monkeypatch)

    def _boom(*a, **k):
        raise OSError("disk full")

    monkeypatch.setattr(cron_module.os, "replace", _boom)

    with pytest.raises(RuntimeError) as err:
        manager.add_job("drink water", "0 9 * * *", "Water", "telegram", "chat-1")
    assert "could not be saved" in str(err.value)
    # memory no longer holds a job that was never written
    assert manager.jobs == {}


def test_a_failed_delete_keeps_the_job_and_says_so(tmp_path, monkeypatch):
    manager = _manager(tmp_path, monkeypatch)
    job_id = manager.add_job("drink water", "0 9 * * *", "Water", "telegram", "chat-1")

    def _boom(*a, **k):
        raise OSError("disk full")

    monkeypatch.setattr(cron_module.os, "replace", _boom)

    assert manager.remove_job(job_id) is False
    # The file still lists it, so memory must list it too.
    assert job_id in manager.jobs
    assert job_id in json.loads((tmp_path / "cronjobs.json").read_text(encoding="utf-8"))


def test_the_tool_reports_a_failed_delete(tmp_path, monkeypatch):
    manager = _manager(tmp_path, monkeypatch)
    job_id = manager.add_job("drink water", "0 9 * * *", "Water", "telegram", "chat-1")
    monkeypatch.setattr(cron_module, "get_cron_manager", lambda: manager)
    monkeypatch.setattr(cron_module.os, "replace", lambda *a, **k: (_ for _ in ()).throw(OSError("disk full")))

    out = json.loads(cronjob("remove", job_id=job_id, channel="telegram", chat_id="chat-1"))

    assert out["success"] is False
    assert "still scheduled" in out["error"]


def test_the_tool_reports_a_failed_create(tmp_path, monkeypatch):
    manager = _manager(tmp_path, monkeypatch)
    monkeypatch.setattr(cron_module, "get_cron_manager", lambda: manager)
    monkeypatch.setattr(cron_module.os, "replace", lambda *a, **k: (_ for _ in ()).throw(OSError("disk full")))

    out = cronjob("create", prompt="drink water", schedule="0 9 * * *",
                  channel="telegram", chat_id="chat-1")

    assert out.startswith("Error:")
    assert "not scheduled" in out


def test_an_unreadable_file_is_kept_and_reported(tmp_path, monkeypatch):
    path = tmp_path / "cronjobs.json"
    path.write_text("{broken", encoding="utf-8")

    manager = _manager(tmp_path, monkeypatch)

    assert manager.jobs == {}
    assert manager.load_error
    backups = [p.name for p in tmp_path.iterdir() if ".corrupt-" in p.name]
    assert len(backups) == 1
    assert (tmp_path / backups[0]).read_text(encoding="utf-8") == "{broken"


def test_an_unreadable_file_that_cannot_be_copied_is_not_overwritten(tmp_path, monkeypatch):
    path = tmp_path / "cronjobs.json"
    path.write_text("{broken", encoding="utf-8")
    monkeypatch.setattr(cron_module.shutil, "copy2",
                        lambda *a, **k: (_ for _ in ()).throw(OSError("no space")))

    manager = _manager(tmp_path, monkeypatch)

    assert manager._save_jobs() is False
    assert path.read_text(encoding="utf-8") == "{broken"
    with pytest.raises(RuntimeError):
        manager.add_job("drink water", "0 9 * * *", "Water", "telegram", "chat-1")


def test_a_good_file_still_loads(tmp_path, monkeypatch):
    path = tmp_path / "cronjobs.json"
    path.write_text(json.dumps({"abc": {"id": "abc", "prompt": "p", "schedule": "0 9 * * *",
                                        "enabled": True, "chat_id": "c"}}), encoding="utf-8")

    manager = _manager(tmp_path, monkeypatch)

    assert list(manager.jobs) == ["abc"]
    assert manager.load_error == ""
