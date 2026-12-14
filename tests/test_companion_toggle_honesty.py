"""Companion toggle: runs off the event loop and reports what actually happened."""
import threading
import types

from fastapi import FastAPI
from fastapi.testclient import TestClient

import api.routes.system as system_api


def _client():
    app = FastAPI()
    app.include_router(system_api.router)
    return TestClient(app)


def test_start_runs_off_the_event_loop(monkeypatch):
    seen = {}
    calls = {"n": 0}

    def fake_pids():
        seen["thread"] = threading.current_thread()
        calls["n"] += 1
        # First call (the "is it running?" check) sees nothing; the wait loop then sees it.
        return [] if calls["n"] == 1 else [4242]

    spawned = {}

    def fake_popen(args, **kwargs):
        spawned["args"] = args
        return types.SimpleNamespace(pid=4242)

    monkeypatch.setattr(system_api, "_companion_pids", fake_pids)
    monkeypatch.setattr(system_api.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(system_api.time, "sleep", lambda s: None)

    r = _client().post("/api/system/companion/toggle")

    assert r.status_code == 200
    assert r.json()["status"] == "success"
    assert "electron" in spawned["args"]
    assert seen["thread"] is not threading.main_thread()


def test_stop_reports_failure_when_process_survives(monkeypatch):
    monkeypatch.setattr(system_api, "_companion_pids", lambda: [999])
    monkeypatch.setattr(
        system_api.subprocess,
        "run",
        lambda *a, **k: types.SimpleNamespace(returncode=0, stdout="", stderr=""),
    )
    monkeypatch.setattr(system_api.time, "sleep", lambda s: None)

    body = _client().post("/api/system/companion/toggle").json()

    assert body["status"] == "error"
    assert "still running" in body["message"]


def test_stop_succeeds_only_after_process_is_gone(monkeypatch):
    state = {"pids": [999]}

    def fake_pids():
        return state["pids"]

    def fake_run(*a, **k):
        state["pids"] = []  # pkill worked
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(system_api, "_companion_pids", fake_pids)
    monkeypatch.setattr(system_api.subprocess, "run", fake_run)
    monkeypatch.setattr(system_api.time, "sleep", lambda s: None)

    body = _client().post("/api/system/companion/toggle").json()

    assert body["status"] == "success"
    assert "stopped" in body["message"]
