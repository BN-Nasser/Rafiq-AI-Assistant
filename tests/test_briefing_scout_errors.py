"""Scout sources that did not answer appear in the briefing's error section.

The briefing already renders "Could not check:" for email, Notion and calendar
failures. Scout failures now use the same section and the same shape, so a quiet
news day and a day when every source was down read differently.
"""
import asyncio

import agents.briefing_agent.core as briefing
import agents.scout_agent.core as scout_core
import agents.scout_agent.tools.source_manager_tool as source_manager


class _Scout:
    def __init__(self, result):
        self._result = result

    def scout_now(self, topic, max_results=10):
        return self._result


class _Sources:
    def get_interests_config(self):
        return {"interests": ["AI"], "max_topics": 5}


def _run(monkeypatch, result, state=None):
    monkeypatch.setattr(scout_core, "ScoutCore", lambda: _Scout(result))
    monkeypatch.setattr(source_manager, "SourceManagerTool", _Sources)
    state = state or {}
    return asyncio.run(briefing.BriefingCore().run_scout(state))


def test_scout_sources_that_did_not_answer_reach_the_error_section(monkeypatch):
    state = _run(
        monkeypatch,
        {
            "articles": [],
            "topics": ["AI"],
            "status": "no_articles",
            "sources_failed": ["DailyDev", "DuckDuckGo"],
        },
    )
    assert state["errors"] == ["[scout] DailyDev, DuckDuckGo did not answer."]

    text = briefing.BriefingCore().assemble(state)["chat_reply"]
    assert "Could not check" in text
    assert "- [scout] DailyDev, DuckDuckGo did not answer." in text


def test_a_quiet_day_has_no_scout_error(monkeypatch):
    state = _run(
        monkeypatch,
        {"articles": [], "topics": ["AI"], "status": "success", "sources_failed": []},
    )
    assert state.get("errors") in (None, [])
    text = briefing.BriefingCore().assemble(state)["chat_reply"]
    assert "Could not check" not in text
