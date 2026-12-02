"""The optional API token guard: off by default, enforced when set."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from utils.api_token import token_ok


def app():
    a = FastAPI()

    @a.middleware("http")
    async def guard(request, call_next):
        if not token_ok(request):
            return JSONResponse({"detail": "invalid or missing API token"}, status_code=401)
        return await call_next(request)

    @a.get("/api/models")
    def models():
        return {"ok": True}

    @a.post("/api/whatsapp/settings")
    def settings():
        return {"ok": True}

    @a.get("/api/health")
    def health():
        return {"ok": True}

    @a.get("/webhook/whatsapp")
    def webhook():
        return {"ok": True}

    return a


def test_off_by_default(monkeypatch):
    monkeypatch.delenv("API_TOKEN", raising=False)
    c = TestClient(app())
    assert c.get("/api/models").status_code == 200
    assert c.post("/api/whatsapp/settings").status_code == 200


def test_enforced_when_set(monkeypatch):
    monkeypatch.setenv("API_TOKEN", "secret-1")
    c = TestClient(app())
    assert c.get("/api/models").status_code == 401
    assert c.get("/api/models", headers={"Authorization": "Bearer secret-1"}).status_code == 200
    assert c.get("/api/models", headers={"X-API-Token": "secret-1"}).status_code == 200
    assert c.get("/api/models", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert c.post("/api/whatsapp/settings").status_code == 401


def test_health_and_webhooks_stay_open(monkeypatch):
    monkeypatch.setenv("API_TOKEN", "secret-1")
    c = TestClient(app())
    assert c.get("/api/health").status_code == 200
    assert c.get("/webhook/whatsapp").status_code == 200  # not under /api
