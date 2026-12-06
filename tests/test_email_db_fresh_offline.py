"""Fresh-install email DB behavior: read paths must not 500 before db_init ran."""
import importlib
import sys

import pytest


def _fresh_core(tmp_path, monkeypatch):
    monkeypatch.setenv("SQLITE_DB_PATH", str(tmp_path / "state.db"))
    for name in [m for m in list(sys.modules) if m.startswith("agents.email_agent")]:
        monkeypatch.delitem(sys.modules, name)
    import agents.email_agent.core as core

    return importlib.reload(core)


def test_pending_drafts_empty_on_fresh_db(tmp_path, monkeypatch):
    core = _fresh_core(tmp_path, monkeypatch)
    assert core.db_get_pending_drafts() == []


def test_save_then_fetch_draft_roundtrip(tmp_path, monkeypatch):
    core = _fresh_core(tmp_path, monkeypatch)
    core.db_mark_processed(
        message_id="m1", thread_id="t1", subject="hi",
        sender="a@example.com", category="work", urgency=1,
    )
    draft_id = core.db_save_draft(
        message_id="m1",
        thread_id="t1",
        subject="hi",
        recipient="a@example.com",
        draft_body="hello",
    )
    drafts = core.db_get_pending_drafts()
    assert len(drafts) == 1
    assert drafts[0]["id"] == draft_id
    assert drafts[0]["recipient"] == "a@example.com"


def test_db_dir_created_when_missing(tmp_path, monkeypatch):
    nested = tmp_path / "missing" / "nested" / "state.db"
    monkeypatch.setenv("SQLITE_DB_PATH", str(nested))
    for name in [m for m in list(sys.modules) if m.startswith("agents.email_agent")]:
        monkeypatch.delitem(sys.modules, name)
    import agents.email_agent.core as core

    core = importlib.reload(core)
    assert core.db_get_pending_drafts() == []
    assert nested.exists()
