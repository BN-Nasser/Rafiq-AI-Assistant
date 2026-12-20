"""Saving the scout interests either writes them or says it did not.

SourceManagerTool._save already returned False when the file could not be
written, but every setter threw that away and /api/interests answered
"success" regardless, so the settings page could report saved interests that
were never written.
"""
import asyncio
import json
import os

import pytest

from agents.scout_agent.tools import source_manager_tool as smt
from config.routes import interests as interests_route


class FakeRequest:
    def __init__(self, payload):
        self._payload = payload

    async def json(self):
        return self._payload


@pytest.fixture()
def sources_file(tmp_path, monkeypatch):
    path = tmp_path / "scout" / "sources.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(smt, "SOURCES_FILE", str(path))
    return path


def test_a_normal_save_returns_true_and_persists(sources_file):
    tool = smt.SourceManagerTool()
    assert tool.set_interests_config(["AI", "Design"], 5) is True

    saved = json.loads(sources_file.read_text(encoding="utf-8"))
    assert saved["interests"] == ["AI", "Design"]
    assert saved["max_topics"] == 5


def test_a_failed_save_returns_false_and_leaves_the_file_alone(sources_file, monkeypatch):
    tool = smt.SourceManagerTool()
    tool.set_interests_config(["AI"], 5)
    before = sources_file.read_text(encoding="utf-8")

    def refuse(src, dst):
        raise OSError("read-only file system")

    monkeypatch.setattr(smt.os, "replace", refuse)
    assert tool.set_interests_config(["Cooking"], 7) is False
    assert sources_file.read_text(encoding="utf-8") == before


def test_trusted_and_blocked_do_not_claim_a_save_that_failed(sources_file, monkeypatch):
    tool = smt.SourceManagerTool()
    tool._save()

    def refuse(src, dst):
        raise OSError("read-only file system")

    monkeypatch.setattr(smt.os, "replace", refuse)
    message = tool.add_trusted("example.com")
    assert "Could not save" in message
    assert not message.startswith("Added")

    message = tool.add_blocked("spam.example")
    assert "Could not save" in message
    assert not message.startswith("Added")


def test_the_route_reports_a_failed_save(sources_file, monkeypatch):
    def refuse(self, interests, max_topics=20):
        return False

    monkeypatch.setattr(smt.SourceManagerTool, "set_interests_config", refuse)
    response = asyncio.run(
        interests_route.save_interests(FakeRequest({"interests": ["AI"], "max_topics": 3}))
    )
    assert response.status_code == 500
    body = json.loads(response.body)
    assert body["status"] == "error"
    assert "not saved" in body["error"]


def test_the_route_reports_success_only_after_a_write(sources_file):
    response = asyncio.run(
        interests_route.save_interests(FakeRequest({"interests": ["AI", "Space"], "max_topics": 4}))
    )
    assert response == {"status": "success", "interests": ["AI", "Space"], "max_topics": 4}
    saved = json.loads(sources_file.read_text(encoding="utf-8"))
    assert saved["interests"] == ["AI", "Space"]
    assert saved["max_topics"] == 4
