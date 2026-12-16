"""A failed Notion bridge run must not be parsed as its answer.

_run_bridge logged a non-zero exit and then parsed stdout anyway, so a crashed
run that had printed an empty or partial array was returned as data. fetch_tasks
then reported zero tasks and the briefing said the day was clear. The reason is
now kept on last_error, and the aggregator turns it into a reported failure.

No network and no node bridge here: subprocess is stubbed.
"""
import json
import types

import pytest

import agents.tools.notion as notion_package
import agents.tools.notion.notion_tool as notion_module
import agents.tools.tasks.aggregator as agg_module


def _run(monkeypatch, returncode=0, stdout="[]", stderr=""):
    def fake_run(*args, **kwargs):
        return types.SimpleNamespace(returncode=returncode, stdout=stdout, stderr=stderr)

    monkeypatch.setattr(notion_module.subprocess, "run", fake_run)


def test_a_failed_run_is_not_parsed_as_data(monkeypatch):
    _run(monkeypatch, returncode=1, stdout="[]", stderr="boom")
    tool = notion_module.NotionTool()

    out = tool._run_bridge("key", ["--database-id", "db"])

    assert out is None
    assert "exited 1" in tool.last_error


def test_a_failed_run_reports_no_tasks_and_keeps_the_reason(monkeypatch):
    _run(monkeypatch, returncode=1, stdout='[{"title": "partial"}]', stderr="boom")
    tool = notion_module.NotionTool()

    tasks = tool.fetch_tasks({"integrations": {"notion": {"enabled": True, "api_key": "k", "task_database_id": "d"}}})

    assert tasks == []
    assert tool.last_error


def test_a_good_run_returns_tasks_and_no_error(monkeypatch):
    _run(monkeypatch, stdout=json.dumps([{"id": "1", "properties": {}}]))
    tool = notion_module.NotionTool()

    tasks = tool.fetch_tasks({"integrations": {"notion": {"enabled": True, "api_key": "k", "task_database_id": "d"}}})

    assert len(tasks) == 1
    assert tool.last_error == ""


def test_a_disabled_integration_is_not_an_error(monkeypatch):
    _run(monkeypatch, returncode=1)
    tool = notion_module.NotionTool()

    assert tool.fetch_tasks({"integrations": {"notion": {"enabled": False}}}) == []
    assert tool.last_error == ""


def test_the_aggregator_turns_a_notion_failure_into_a_reported_error(monkeypatch):
    class _Failing:
        last_error = "Notion bridge exited 1: boom"

        def fetch_tasks(self, config):
            return []

    # _fetch_notion imports from the package, so that is what gets replaced.
    monkeypatch.setattr(notion_package, "NotionTool", _Failing)
    agg = agg_module.TaskAggregator()

    with pytest.raises(RuntimeError) as err:
        agg._fetch_notion({})

    assert "Notion bridge exited 1" in str(err.value)


def test_the_aggregator_passes_a_clean_notion_read_through(monkeypatch):
    class _Clean:
        last_error = ""

        def fetch_tasks(self, config):
            return [{"title": "task"}]

    monkeypatch.setattr(notion_package, "NotionTool", _Clean)

    assert agg_module.TaskAggregator()._fetch_notion({}) == [{"title": "task"}]
