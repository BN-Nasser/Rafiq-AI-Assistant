"""The briefing's "Could not check:" reasons name the source, never the error.

These reasons reach the user through BriefingCore.run_task_aggregator, so the
exception text must not ride along: a Notion or Google error can quote a page
title, a calendar name or a token. The log keeps the error type instead.
"""
import logging

import agents.tools.google.calendar_tool as cal_module
import agents.tools.tasks.aggregator as agg_module

SECRET = "page 'salary review' calendar 'Dina' token ya29.secret"


class _FakeCalendar:
    def __init__(self, result=None, raise_error=None):
        self._result = result
        self._raise = raise_error

    def get_upcoming_events_result(self, limit=10):
        if self._raise:
            raise self._raise
        return self._result


def _run(monkeypatch, notion=None, schedule=None, local_md=None, calendar=None):
    agg = agg_module.TaskAggregator()
    monkeypatch.setattr(agg, "_save_cache", lambda tasks: None)
    monkeypatch.setattr(
        agg, "_fetch_notion", notion if notion else (lambda config: [])
    )
    monkeypatch.setattr(
        agg, "_fetch_schedule", schedule if schedule else (lambda config: [])
    )
    monkeypatch.setattr(
        agg, "_fetch_local_md", local_md if local_md else (lambda: [])
    )
    if calendar is not None:
        monkeypatch.setattr(cal_module, "CalendarTool", lambda: calendar)
    return agg.fetch_all({}, force_refresh=True), agg


def test_notion_failure_names_the_source(monkeypatch, caplog):
    def boom(config):
        raise RuntimeError(SECRET)

    with caplog.at_level(logging.WARNING):
        _, agg = _run(monkeypatch, notion=boom)
    assert agg.last_errors == ["Notion could not be read."]
    logged = " ".join(r.getMessage() for r in caplog.records)
    assert SECRET not in logged
    assert "RuntimeError" in logged


def test_local_task_files_failure_names_the_source(monkeypatch, caplog):
    def boom():
        raise ValueError(SECRET)

    with caplog.at_level(logging.WARNING):
        _, agg = _run(monkeypatch, local_md=boom)
    assert agg.last_errors == ["Local task files could not be read."]
    assert SECRET not in " ".join(r.getMessage() for r in caplog.records)


def test_schedule_failure_names_the_source(monkeypatch, caplog):
    def boom(config):
        raise RuntimeError(SECRET)

    with caplog.at_level(logging.WARNING):
        _, agg = _run(monkeypatch, schedule=boom)
    assert agg.last_errors == ["The schedule could not be read."]
    assert SECRET not in " ".join(r.getMessage() for r in caplog.records)


def test_calendar_tool_error_text_stays_out_of_the_reason(monkeypatch, caplog):
    calendar = _FakeCalendar(
        result={
            "ok": False,
            "events": [],
            "error": f"Google Calendar request failed: {SECRET}",
            "configured": True,
        }
    )
    with caplog.at_level(logging.WARNING):
        _, agg = _run(monkeypatch, calendar=calendar)
    assert agg.last_errors == ["Google Calendar could not be read."]
    assert SECRET not in " ".join(r.getMessage() for r in caplog.records)


def test_partial_calendar_read_says_partial(monkeypatch):
    calendar = _FakeCalendar(
        result={
            "ok": True,
            "events": [{"title": "Standup"}],
            "error": f"some calendars could not be read: {SECRET}",
            "configured": True,
        }
    )
    tasks, agg = _run(monkeypatch, calendar=calendar)
    assert agg.last_errors == ["Some Google calendars could not be read."]
    assert [t["title"] for t in tasks] == ["Standup"]


def test_calendar_exception_names_the_source(monkeypatch, caplog):
    calendar = _FakeCalendar(raise_error=RuntimeError(SECRET))
    with caplog.at_level(logging.WARNING):
        _, agg = _run(monkeypatch, calendar=calendar)
    assert agg.last_errors == ["Google Calendar could not be read."]
    assert SECRET not in " ".join(r.getMessage() for r in caplog.records)


def test_a_clean_read_reports_nothing(monkeypatch):
    calendar = _FakeCalendar(result={"ok": True, "events": [], "error": None,
                                     "configured": True})
    _, agg = _run(monkeypatch, calendar=calendar)
    assert agg.last_errors == []


def test_the_reasons_are_what_the_briefing_shows(monkeypatch):
    import agents.briefing_agent.core as briefing

    def boom(config):
        raise RuntimeError(SECRET)

    state = {
        "briefing_tasks_structured": [],
        "briefing_emails": [],
        "briefing_news": [],
    }
    agg = agg_module.TaskAggregator()
    monkeypatch.setattr(agg, "_save_cache", lambda tasks: None)
    monkeypatch.setattr(agg, "_fetch_notion", boom)
    monkeypatch.setattr(agg, "_fetch_schedule", lambda config: [])
    monkeypatch.setattr(agg, "_fetch_local_md", lambda: [])
    agg.fetch_all({}, force_refresh=True)
    monkeypatch.setattr(agg_module, "TaskAggregator", lambda: agg)

    import asyncio
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def _no_timeout(*args, **kwargs):
        yield

    monkeypatch.setattr(briefing.asyncio, "timeout", _no_timeout, raising=False)
    state = asyncio.run(briefing.BriefingCore().run_task_aggregator(state))
    assert state["errors"] == ["[task_aggregator] Notion could not be read."]
    assert SECRET not in briefing.BriefingCore().assemble(state)["chat_reply"]
