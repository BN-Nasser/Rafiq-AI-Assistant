"""An empty scout result is not a success when the sources were down.

scout_now always answered status "success", so a day when every source failed
looked exactly like a quiet news day. It now says which sources did not answer,
and the source failures are logged by category rather than by their text.
"""
import logging

import agents.scout_agent.core as scout
import agents.scout_agent.tools.duckduckgo_tool as ddg_module

SECRET = "provider said: the user's topic text"


class _Tool:
    def __init__(self, results=None, raises=False):
        self.results = results or []
        self.raises = raises

    def _answer(self, *args, **kwargs):
        if self.raises:
            raise RuntimeError(SECRET)
        return self.results

    def search(self, *args, **kwargs):
        # DailyDev answers {"results": [...]}
        return {"results": self._answer()}

    def get_by_tag(self, *args, **kwargs):
        return self._answer()

    def search_by_keyword(self, *args, **kwargs):
        return self._answer()

    def search_news(self, *args, **kwargs):
        return self._answer()


class _Ddg:
    def __init__(self, *args, **kwargs):
        pass

    def search_news(self, *args, **kwargs):
        raise RuntimeError(SECRET)

    def search(self, *args, **kwargs):
        raise RuntimeError(SECRET)


class _DdgOk(_Ddg):
    def search_news(self, *args, **kwargs):
        return []

    def search(self, *args, **kwargs):
        return []


def _core(monkeypatch, *, failing, working=False):
    core = scout.ScoutCore.__new__(scout.ScoutCore)
    monkeypatch.setattr(ddg_module, "DuckDuckGoTool", _Ddg if failing else _DdgOk)
    monkeypatch.setattr(core, "enrich_articles", lambda articles, *a, **k: articles)
    monkeypatch.setattr(core, "expand_topic", lambda topic: topic)
    if working:
        good = [{"url": "https://example.com/a", "title": "A story", "source": "Example"}]
        core.dailydev_tool = _Tool(good)
        core.devto_tool = _Tool(raises=failing)
        core.hn_tool = _Tool(raises=failing)
    else:
        core.dailydev_tool = _Tool(raises=True)
        core.devto_tool = _Tool(raises=True)
        core.hn_tool = _Tool(raises=True)
    return core


def test_every_source_failing_is_not_a_success(monkeypatch, caplog):
    core = _core(monkeypatch, failing=True)
    with caplog.at_level(logging.WARNING):
        result = core.scout_now("ai", max_results=5)
    assert result["articles"] == []
    assert result["status"] == "no_articles"
    assert "DailyDev" in result["sources_failed"]
    assert "DuckDuckGo" in result["sources_failed"]
    logged = " ".join(r.getMessage() for r in caplog.records)
    assert SECRET not in logged
    assert "RuntimeError" in logged


def test_one_working_source_is_reported_as_partial(monkeypatch):
    core = _core(monkeypatch, failing=True, working=True)
    result = core.scout_now("ai", max_results=5)
    assert result["articles"]
    assert result["status"] == "partial"
    assert result["sources_failed"]


def test_all_sources_answering_is_a_success(monkeypatch):
    core = _core(monkeypatch, failing=False, working=True)
    result = core.scout_now("ai", max_results=5)
    assert result["articles"]
    assert result["status"] == "success"
    assert result["sources_failed"] == []
