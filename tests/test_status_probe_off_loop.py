"""The integration status probe runs off the event loop.

_companion_state() shells out to pgrep. Running it directly inside an async
handler blocks every other request for as long as the subprocess takes, and the
UI polls this endpoint.
"""
import threading
import types

from fastapi import FastAPI
from fastapi.testclient import TestClient

import api.routes.integration as integration_api


def _client():
    app = FastAPI()
    app.include_router(integration_api.router)
    return TestClient(app)


def test_status_probe_does_not_block_the_event_loop(monkeypatch):
    seen = {}

    async def fake_flat():
        seen["loop_thread"] = threading.get_ident()
        return {"whatsapp": "connected"}

    def slow_companion_state():
        seen["probe_thread"] = threading.get_ident()
        return {"connected": True, "autostart": False}

    monkeypatch.setattr(integration_api, "integ_svc", types.SimpleNamespace(get_all_status=fake_flat))
    monkeypatch.setattr(integration_api, "_companion_state", slow_companion_state)

    res = _client().get("/api/integrations/status")

    assert res.status_code == 200
    assert res.json()["companion"]["connected"] is True
    assert "loop_thread" in seen and "probe_thread" in seen
    # The probe must not run on the thread that is driving the event loop.
    assert seen["probe_thread"] != seen["loop_thread"]
