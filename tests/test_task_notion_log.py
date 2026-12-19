"""A connected Notion account must not make the runner claim it synced.

_sync_to_notion used to log "Syncing task ... to Notion..." and then send
nothing. It now says the sync is not implemented instead.
"""
import logging

from agents.services.task_runner import engine as eng


def _engine(tmp_path):
    return eng.TaskExecutionEngine(tasks_dir=str(tmp_path))


def test_no_claim_of_a_notion_sync(tmp_path, monkeypatch, caplog):
    import utils.capabilities as caps

    monkeypatch.setattr(caps, "is_capable", lambda name: True)

    e = _engine(tmp_path)
    with caplog.at_level(logging.DEBUG):
        e._sync_to_notion(str(tmp_path / "plan.md"), "1", "done")

    text = "\n".join(r.getMessage() for r in caplog.records)
    assert "Syncing task" not in text, "the runner must not report a sync it did not do"
    assert "not implemented" in text
    assert "was not sent to Notion" in text


def test_nothing_is_logged_when_notion_is_not_connected(tmp_path, monkeypatch, caplog):
    import utils.capabilities as caps

    monkeypatch.setattr(caps, "is_capable", lambda name: False)

    e = _engine(tmp_path)
    with caplog.at_level(logging.DEBUG):
        e._sync_to_notion(str(tmp_path / "plan.md"), "1", "done")

    assert "Notion" not in "\n".join(r.getMessage() for r in caplog.records)
