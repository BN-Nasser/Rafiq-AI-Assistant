"""A source that could not be read must not read as "nothing to do".

TaskAggregator swallowed per-source failures into a log line, so the briefing
got an empty task list and said the day was clear. It now keeps the reasons on
last_errors, and the briefing reports them through the "Could not check:"
section it already renders.
"""
import asyncio
import types

import agents.briefing_agent.core as briefing_module
import agents.tools.tasks.aggregator as agg_module


def _ensure_asyncio_timeout():
    """asyncio.timeout is 3.11+; this environment runs 3.10.

    The supported deployment is 3.11 (Dockerfile), so the shim only stands in
    for the missing context manager here.
    """
    if hasattr(asyncio, "timeout"):
        return

    class _Ctx:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

    asyncio.timeout = lambda seconds: _Ctx()


_ensure_asyncio_timeout()


def _aggregator(monkeypatch, notion_raises=False, calendar_raises=False):
    agg = agg_module.TaskAggregator()
    agg._cache = None
    agg._cache_time = 0
    monkeypatch.setattr(agg, "_save_cache", lambda tasks: None)
    monkeypatch.setattr(agg, "_fetch_local_md", lambda: [])

    def fake_notion(config):
        if notion_raises:
            raise RuntimeError("notion down")
        return []

    def fake_schedule(config):
        return []

    monkeypatch.setattr(agg, "_fetch_notion", fake_notion)
    monkeypatch.setattr(agg, "_fetch_schedule", fake_schedule)

    if calendar_raises:
        import agents.tools.google.calendar_tool as cal_module

        class _Boom:
            def __init__(self, *a, **k):
                pass

            def get_upcoming_events(self, limit=10):
                raise RuntimeError("calendar down")

        monkeypatch.setattr(cal_module, "CalendarTool", _Boom)
    return agg


def test_a_clean_fetch_reports_no_errors(monkeypatch):
    agg = _aggregator(monkeypatch)

    tasks = agg.fetch_all({}, force_refresh=True)

    assert tasks == []
    assert agg.last_errors == []


def test_a_failed_notion_read_is_kept(monkeypatch):
    agg = _aggregator(monkeypatch, notion_raises=True)

    agg.fetch_all({}, force_refresh=True)

    assert any("Notion" in e for e in agg.last_errors)


def test_a_failed_calendar_read_is_kept(monkeypatch):
    agg = _aggregator(monkeypatch, calendar_raises=True)

    agg.fetch_all({}, force_refresh=True)

    assert any("Google Calendar" in e for e in agg.last_errors)


def test_both_failures_are_kept(monkeypatch):
    agg = _aggregator(monkeypatch, notion_raises=True, calendar_raises=True)

    agg.fetch_all({}, force_refresh=True)

    assert len(agg.last_errors) == 2


def _briefing(monkeypatch, last_errors):
    class _FakeAggregator:
        def __init__(self, *a, **k):
            self.last_errors = list(last_errors)

        def fetch_all(self, config, force_refresh=False):
            return []

    monkeypatch.setattr(agg_module, "TaskAggregator", _FakeAggregator)
    core = briefing_module.BriefingCore()
    state = {}
    asyncio.run(core.run_task_aggregator(state))
    return core, state


def test_the_briefing_reports_what_could_not_be_checked(monkeypatch):
    core, state = _briefing(monkeypatch, ["Notion failed: timeout"])

    assert any("Notion failed" in e for e in state["errors"])

    out = core.assemble({**state, "briefing_emails": [], "briefing_news": []})
    assert "Could not check" in out["briefing_content"]
    assert "Notion failed" in out["briefing_content"]


def test_the_briefing_says_nothing_extra_when_all_sources_answered(monkeypatch):
    core, state = _briefing(monkeypatch, [])

    assert state.get("errors", []) == []

    out = core.assemble({**state, "briefing_emails": [], "briefing_news": []})
    assert "Could not check" not in out["briefing_content"]
