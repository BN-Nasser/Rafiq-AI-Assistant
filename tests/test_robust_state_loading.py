"""Offline tests: corrupt JSON state must not crash loaders."""
import json
import os
import sys
import types


def test_kanban_loads_defaults_on_corrupt_file(tmp_path):
    from services.projects.kanban import KanbanBoard
    f = tmp_path / "board.json"
    f.write_text("{not valid json", encoding="utf-8")
    board = KanbanBoard(str(f))
    assert board.board == {"TODO": [], "DOING": [], "DONE": []}


def test_gamification_loads_defaults_on_corrupt_file(tmp_path):
    from services.gamification.engine import GamificationEngine
    f = tmp_path / "xp.json"
    f.write_text("not json at all", encoding="utf-8")
    eng = GamificationEngine(str(f))
    assert eng.state["xp"] == 0
    assert eng.state["level"] == 1


def test_task_manager_returns_none_on_corrupt_redis_value():
    from services.file.task_manager import TaskManager

    class _FakeRedis:
        def get(self, key):
            return b"{corrupt"

    tm = TaskManager.__new__(TaskManager)
    tm.redis = _FakeRedis()
    tm.prefix = "task:"
    assert tm.get_task("abc") is None


def test_wallet_handles_unexpected_explorer_response(monkeypatch):
    import asyncio
    monkeypatch.setenv("ETHERSCAN_API_KEY", "test-key")
    from services.wallet import manager as wm

    class _Resp:
        def json(self):
            return {"message": "NOTOK", "result": "Invalid API Key"}

    class _Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def get(self, url, params=None):
            return _Resp()

    orig = wm.httpx.AsyncClient
    wm.httpx.AsyncClient = lambda *a, **k: _Client()
    try:
        w = wm.AIWallet()
        out = asyncio.run(w.get_balance("0xabc"))
        assert out == {"error": "Explorer API returned no balance for this address"}
    finally:
        wm.httpx.AsyncClient = orig
