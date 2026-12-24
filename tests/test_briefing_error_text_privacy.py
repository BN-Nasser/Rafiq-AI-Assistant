"""The briefing's error section shows fixed sentences, not exception text.

"Could not check:" is read by the user, and the exception text can quote what a
source was reading. Each step now names what could not be checked; the log keeps
the error type.
"""
import asyncio
import logging
from contextlib import asynccontextmanager

import agents.briefing_agent.core as briefing
import agents.email_agent.core as email_core
import agents.scout_agent.core as scout_core
import agents.tools.tasks.aggregator as aggregator_module

SECRET = "provider said: the user's private draft"


class _Raising:
    def __init__(self, *args, **kwargs):
        pass

    def __getattr__(self, name):
        def boom(*a, **k):
            raise RuntimeError(SECRET)
        return boom


def _state():
    return {"briefing_tasks_structured": [], "briefing_emails": [], "briefing_news": []}


@asynccontextmanager
async def _no_timeout(*args, **kwargs):
    yield


def test_task_aggregator_failure_names_the_sources(monkeypatch, caplog):
    monkeypatch.setattr(aggregator_module, "TaskAggregator", _Raising)
    monkeypatch.setattr(briefing.asyncio, "timeout", _no_timeout, raising=False)
    with caplog.at_level(logging.ERROR):
        state = asyncio.run(briefing.BriefingCore().run_task_aggregator(_state()))
    assert state["errors"] == [
        "[task_aggregator] Could not read tasks from Notion/Calendar."
    ]
    logged = " ".join(r.getMessage() for r in caplog.records)
    assert SECRET not in logged
    assert "RuntimeError" in logged


def test_email_failure_is_a_fixed_sentence(monkeypatch, caplog):
    monkeypatch.setattr(email_core, "EmailAgent", _Raising)
    monkeypatch.setattr(
        briefing, "get_config", lambda: {"integrations": {"email": {"enabled": True}}}
    )
    with caplog.at_level(logging.ERROR):
        state = asyncio.run(briefing.BriefingCore().run_email(_state()))
    assert state["errors"] == ["[email] Could not fetch emails."]
    assert SECRET not in " ".join(r.getMessage() for r in caplog.records)


def test_scout_failure_is_a_fixed_sentence(monkeypatch):
    monkeypatch.setattr(scout_core, "ScoutCore", _Raising)
    state = asyncio.run(briefing.BriefingCore().run_scout(_state()))
    assert state["errors"] == ["[scout] Could not search the news sources."]
    assert state["briefing_news"] == []


def test_report_failure_is_a_fixed_sentence(monkeypatch):
    state = _state()
    state["briefing_news"] = [{"title": "a", "url": "https://example.com/a"}]
    monkeypatch.setattr(scout_core, "ScoutCore", _Raising)
    state = asyncio.run(briefing.BriefingCore().run_report(state))
    assert state["errors"] == ["[report] Could not build the report."]


def test_the_sentences_are_rendered_in_the_error_section():
    state = _state()
    state["errors"] = ["[email] Could not fetch emails."]
    text = briefing.BriefingCore().assemble(state)["chat_reply"]
    assert "Could not check" in text
    assert "- [email] Could not fetch emails." in text
