"""The notifier says whether the status actually reached Notion.

It used to log "Notion updated" whenever the tool had the method, whether or
not Notion accepted the change, and skipped the update silently when the method
was missing. The task title, which is the user's own text, no longer goes to
the log either.
"""
import asyncio
import logging

import agents.services.task_runner.notifier as notifier
import agents.tools.notion as notion_pkg

TITLE = "the user's own task title"


class _Tool:
    accepted = True

    def __init__(self):
        self.calls = []

    def update_status(self, page_id, status, config=None):
        self.calls.append((page_id, status))
        return self.accepted


class _Refusing(_Tool):
    accepted = False


class _NoMethod:
    pass


def _notify(monkeypatch, tool_class, caplog):
    monkeypatch.setattr(notion_pkg, "NotionTool", tool_class)
    task = {
        "id": "page-1",
        "title": TITLE,
        "source": ["notion"],
        "notion_url": "https://notion.so/page-1",
    }
    with caplog.at_level(logging.DEBUG):
        asyncio.run(notifier.TaskNotifier().notify_all(task, "done"))
    return " | ".join(r.getMessage() for r in caplog.records)


def test_an_accepted_update_is_reported_as_updated(monkeypatch, caplog):
    logged = _notify(monkeypatch, _Tool, caplog)
    assert "Notion status updated" in logged
    assert TITLE not in logged


def test_a_refused_update_is_not_reported_as_updated(monkeypatch, caplog):
    logged = _notify(monkeypatch, _Refusing, caplog)
    assert "Notion status updated" not in logged
    assert "not accepted" in logged
    assert TITLE not in logged


def test_a_tool_without_the_method_is_reported_as_not_synced(monkeypatch, caplog):
    logged = _notify(monkeypatch, _NoMethod, caplog)
    assert "not synced" in logged
    assert "Notion status updated" not in logged
