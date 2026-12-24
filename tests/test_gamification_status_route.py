"""GET /api/gamification/status reports the engine's own numbers.

The Growth tab used to show fixed values. The bar is drawn from xp within the
level and the level threshold, so it cannot drift from the level, and the
achievement figure is a count of what the engine holds, with no target implied.
"""
import asyncio

import api.routes.gamification as gamification_routes
import services.gamification.engine as engine_module


class _FakeEngine:
    def __init__(self, state, warning=""):
        self.state = state
        self._warning = warning

    def storage_warning(self):
        return self._warning


def _call(monkeypatch, state, warning=""):
    monkeypatch.setattr(
        engine_module, "gamification_engine", _FakeEngine(state, warning)
    )
    return asyncio.run(gamification_routes.api_gamification_status())


def test_level_and_bar_come_from_xp(monkeypatch):
    body = _call(monkeypatch, {
        "xp": 2240, "level": 3,
        "achievements": [{"name": "First Conversation"}, {"name": "Regular"}],
        "stats": {"messages": 448},
    })
    assert body["xp"] == 2240
    assert body["level"] == 3
    assert body["xp_into_level"] == 240
    assert body["xp_per_level"] == 1000
    assert body["messages"] == 448
    assert body["achievements"] == {"count": 2, "names": ["First Conversation", "Regular"]}
    assert body["stored"] is True
    assert body["storage_warning"] == ""


def test_a_stale_stored_level_follows_the_xp(monkeypatch):
    body = _call(monkeypatch, {"xp": 2240, "level": 1, "achievements": [], "stats": {}})
    assert body["level"] == 3
    assert body["xp_into_level"] == 240


def test_a_failed_save_passes_the_engines_sentence(monkeypatch):
    warning = "Your progress could not be saved this time, so these numbers may not survive a restart."
    body = _call(monkeypatch, {"xp": 5, "level": 1, "achievements": [], "stats": {"messages": 1}}, warning)
    assert body["stored"] is False
    assert body["storage_warning"] == warning


def test_a_fresh_engine_reports_zero_and_no_target(monkeypatch):
    body = _call(monkeypatch, {"xp": 0, "level": 1, "achievements": [], "stats": {}})
    assert body["level"] == 1
    assert body["xp_into_level"] == 0
    assert body["achievements"]["count"] == 0
    assert "total" not in body["achievements"]
    assert body["messages"] == 0


def test_junk_in_the_state_file_does_not_break_the_route(monkeypatch):
    body = _call(monkeypatch, {"xp": "not a number", "level": None,
                               "achievements": ["junk", {"no_name": True}],
                               "stats": {"messages": "?"}})
    assert body["xp"] == 0
    assert body["level"] == 1
    assert body["achievements"]["count"] == 0
    assert body["messages"] == 0
