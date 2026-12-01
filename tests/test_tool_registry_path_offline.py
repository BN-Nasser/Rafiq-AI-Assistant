"""Offline: the web search node with the tool registry switch off and on (fake search tool)."""
import asyncio
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _install_fake(monkeypatch, behaviour):
    calls = []

    class FakeWebSearch:
        def search(self, query, max_results=5):
            calls.append((query, max_results))
            if behaviour == "boom":
                raise RuntimeError("search backend down")
            return [{"title": "T", "url": "http://x", "content": "C"}]

    mod = types.ModuleType("agents.tools.web_search")
    mod.WebSearch = FakeWebSearch
    for name in ("agents", "agents.tools"):
        monkeypatch.setitem(sys.modules, name, sys.modules.get(name) or types.ModuleType(name))
    monkeypatch.setitem(sys.modules, "agents.tools.web_search", mod)
    from utils import tool_registry as tr
    monkeypatch.setattr(tr, "_default", None)
    monkeypatch.setattr(tr, "_web_search_tool", None)
    return calls


def _run(state):
    from graph.nodes import web_search_node
    return asyncio.run(web_search_node(state))


def test_off_by_default_calls_tool_directly(monkeypatch):
    monkeypatch.delenv("RAFIQ_TOOL_REGISTRY", raising=False)
    calls = _install_fake(monkeypatch, "ok")
    out = _run({"user_input": "weather cairo"})
    assert calls == [("weather cairo", 5)]
    assert out["current_action"] == "Search completed." and "1. T" in out["search_context"]
    from utils import tool_registry as tr
    assert tr._default is None  # registry never built when off


def test_on_goes_through_registry_same_result(monkeypatch):
    monkeypatch.setenv("RAFIQ_TOOL_REGISTRY", "1")
    calls = _install_fake(monkeypatch, "ok")
    out = _run({"user_input": "weather cairo"})
    assert calls == [("weather cairo", 5)]
    assert out["current_action"] == "Search completed." and "1. T" in out["search_context"]
    assert out["search_results"][0]["title"] == "T"
    from utils import tool_registry as tr
    assert "web_search" in tr.get_default_registry().names()


def test_on_failure_is_graceful(monkeypatch):
    monkeypatch.setenv("RAFIQ_TOOL_REGISTRY", "1")
    _install_fake(monkeypatch, "boom")
    out = _run({"user_input": "x"})
    assert out["search_results"] == [] and out["current_action"] == "Search failed."
    assert "failed" in out["search_context"].lower()


def test_off_failure_still_raises_like_before(monkeypatch):
    monkeypatch.delenv("RAFIQ_TOOL_REGISTRY", raising=False)
    _install_fake(monkeypatch, "boom")
    try:
        _run({"user_input": "x"})
        assert False, "expected the old behaviour (raise)"
    except RuntimeError:
        pass
