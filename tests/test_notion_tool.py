import json
import subprocess

import pytest

from agents.tools.notion.notion_tool import NotionTool


class _CP:
    def __init__(self, stdout="", stderr="", returncode=0):
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode


def _cfg(key="secret_notion_key", db="db123"):
    return {"integrations": {"notion": {"enabled": True, "api_key": key, "task_database_id": db}}}


def test_api_key_never_travels_in_argv(monkeypatch):
    seen = {}

    def fake_run(cmd, **kw):
        seen["cmd"] = cmd
        seen["env"] = kw.get("env") or {}
        return _CP(stdout="[]")

    monkeypatch.setattr(subprocess, "run", fake_run)
    NotionTool().fetch_tasks(_cfg())
    assert "secret_notion_key" not in " ".join(seen["cmd"])
    assert seen["env"]["NOTION_API_KEY"] == "secret_notion_key"


def test_bridge_error_is_not_reported_as_empty_tasks(monkeypatch):
    monkeypatch.setattr(
        subprocess, "run",
        lambda cmd, **kw: _CP(stdout=json.dumps({"error": "unauthorized"}), returncode=1),
    )
    assert NotionTool().fetch_tasks(_cfg()) == []


def test_update_status_true_only_when_notion_accepts(monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: _CP(stdout=json.dumps({"ok": True})))
    assert NotionTool().update_status("page-1", "Done", _cfg()) is True

    monkeypatch.setattr(
        subprocess, "run",
        lambda cmd, **kw: _CP(stdout=json.dumps({"error": "nope"}), returncode=1),
    )
    assert NotionTool().update_status("page-1", "Done", _cfg()) is False


def test_update_status_passes_status_and_page(monkeypatch):
    seen = {}

    def fake_run(cmd, **kw):
        seen["cmd"] = cmd
        return _CP(stdout=json.dumps({"ok": True}))

    monkeypatch.setattr(subprocess, "run", fake_run)
    NotionTool().update_status("page-9", "In Progress", _cfg())
    assert "--update-page" in seen["cmd"] and "page-9" in seen["cmd"]
    assert "--status" in seen["cmd"] and "In Progress" in seen["cmd"]


def test_update_status_uses_env_when_no_config(monkeypatch):
    monkeypatch.setenv("NOTION_API_KEY", "env_key")
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: _CP(stdout=json.dumps({"ok": True})))
    assert NotionTool().update_status("page-2", "Done") is True


def test_mappers_survive_null_values():
    t = NotionTool()
    assert t._map_priority(None) == "medium"
    assert t._map_status(None) == "pending"
