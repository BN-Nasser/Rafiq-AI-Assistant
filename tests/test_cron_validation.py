import json

import pytest

from agents.services.cron_scheduler import CronManager
from agents.tools import cronjob_tool


@pytest.fixture()
def mgr(tmp_path, monkeypatch):
    m = CronManager(data_file=str(tmp_path / "jobs.json"))
    monkeypatch.setattr("agents.services.cron_scheduler.get_cron_manager", lambda: m, raising=False)
    return m


def test_invalid_schedule_rejected_and_not_saved(mgr):
    out = cronjob_tool.cronjob("create", prompt="hi", schedule="not a cron", chat_id="c1")
    assert out.startswith("Error")
    assert mgr.list_jobs() == []


def test_valid_schedule_created(mgr):
    out = json.loads(cronjob_tool.cronjob("create", prompt="hi", schedule="0 9 * * *", chat_id="c1"))
    assert out["success"] and len(mgr.list_jobs()) == 1


def test_cannot_remove_another_chats_job(mgr):
    jid = mgr.add_job("p", "0 9 * * *", "n", "telegram", "owner")
    res = json.loads(cronjob_tool.cronjob("remove", job_id=jid, chat_id="intruder"))
    assert res["success"] is False and len(mgr.list_jobs()) == 1
    res = json.loads(cronjob_tool.cronjob("remove", job_id=jid, chat_id="owner"))
    assert res["success"] is True
