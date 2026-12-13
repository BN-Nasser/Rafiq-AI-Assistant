import asyncio

import pytest
from fastapi import HTTPException

from api.routes import whatsapp as wa


def test_status_route_proxies_the_bridge(monkeypatch):
    seen = {}

    async def fake_get(path, timeout=15.0):
        seen["path"] = path
        return {"batchId": "batch_1", "status": "done", "total": 3, "sent": 2, "failed": 1,
                "errors": [{"id": "201@c.us", "error": "not on WhatsApp"}]}

    monkeypatch.setattr(wa, "_bridge_get", fake_get)
    out = asyncio.run(wa.group_send_status("batch_1"))
    assert seen["path"] == "/batch/batch_1"
    assert out["sent"] == 2 and out["failed"] == 1


def test_bridge_get_reports_unreachable_bridge(monkeypatch):
    class Boom:
        async def __aenter__(self):
            raise RuntimeError("connection refused")

        async def __aexit__(self, *a):
            return False

    monkeypatch.setattr(wa.httpx, "AsyncClient", lambda *a, **k: Boom())
    with pytest.raises(HTTPException) as exc:
        asyncio.run(wa._bridge_get("/batch/x"))
    assert exc.value.status_code == 502
