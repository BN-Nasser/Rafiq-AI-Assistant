"""Level and XP are shown in chat, so a failed save has to be visible.

The state file is the user's progress. When it cannot be read the engine runs
from defaults in memory and never writes; when a write fails the numbers are
still shown. Both cases must say so instead of showing progress that is not
stored.
"""
import asyncio
import copy
import json

import graph.nodes as nodes
import services.gamification.engine as engine_module
from services.gamification.engine import GamificationEngine


def test_record_interaction_reports_a_successful_save(tmp_path):
    path = tmp_path / "g.json"
    engine = GamificationEngine(data_path=str(path))
    result = engine.record_interaction()
    assert result["saved"] is True
    assert result["xp"] == GamificationEngine.XP_PER_MESSAGE
    assert json.loads(path.read_text())["xp"] == GamificationEngine.XP_PER_MESSAGE
    assert engine.storage_warning() == ""


def test_record_interaction_reports_a_failed_save(tmp_path, monkeypatch):
    path = tmp_path / "g.json"
    engine = GamificationEngine(data_path=str(path))
    monkeypatch.setattr(engine_module, "save_state", lambda *a, **k: False)
    result = engine.record_interaction()
    assert result["saved"] is False
    assert result["xp"] == GamificationEngine.XP_PER_MESSAGE
    assert engine.storage_warning() == GamificationEngine.NOT_STORED
    assert not path.exists()


def test_unreadable_state_is_never_reported_as_saved(tmp_path, monkeypatch):
    monkeypatch.setattr(
        engine_module,
        "load_state",
        lambda path, default, label="state": (copy.deepcopy(default), False),
    )
    path = tmp_path / "g.json"
    engine = GamificationEngine(data_path=str(path))
    result = engine.record_interaction()
    assert result["saved"] is False
    assert engine.storage_warning() == GamificationEngine.NOT_STORED
    assert not path.exists()


def test_unlock_achievement_is_true_only_when_stored(tmp_path, monkeypatch):
    engine = GamificationEngine(data_path=str(tmp_path / "g.json"))
    monkeypatch.setattr(engine_module, "save_state", lambda *a, **k: False)
    assert engine.unlock_achievement("Night Owl", "Worked after midnight.") is False
    assert [a["name"] for a in engine.state["achievements"]] == ["Night Owl"]

    monkeypatch.undo()
    engine2 = GamificationEngine(data_path=str(tmp_path / "g2.json"))
    assert engine2.unlock_achievement("Night Owl", "Worked after midnight.") is True


def test_gamification_node_says_when_progress_is_not_stored(monkeypatch):
    monkeypatch.setattr(engine_module.gamification_engine, "_save_ok", False)
    reply = asyncio.run(nodes.gamification_node({}))["chat_reply"]
    assert GamificationEngine.NOT_STORED in reply
    assert "Rafiq Level" in reply


def test_gamification_node_is_quiet_when_progress_is_stored(monkeypatch):
    monkeypatch.setattr(engine_module.gamification_engine, "_save_ok", True)
    reply = asyncio.run(nodes.gamification_node({}))["chat_reply"]
    assert GamificationEngine.NOT_STORED not in reply
    assert "Rafiq Level" in reply
