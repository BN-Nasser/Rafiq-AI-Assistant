"""Offline API checks for contact groups (FastAPI TestClient, fake WhatsApp bridge)."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from api.routes import whatsapp as wa  # noqa: E402


class _FakeResp:
    def json(self):
        return {"ok": True}


class _FakeClient:
    sent = []

    def __init__(self, *a, **k):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def post(self, url, json=None):
        _FakeClient.sent.append((url, json))
        return _FakeResp()


def _client(tmp_path, monkeypatch, groups):
    f = tmp_path / "wl.json"
    f.write_text(json.dumps({"groups": groups}), encoding="utf-8")
    monkeypatch.setattr(wa, "WHITELIST_FILE", str(f))
    monkeypatch.setattr(wa.httpx, "AsyncClient", _FakeClient)
    _FakeClient.sent = []
    app = FastAPI()
    app.include_router(wa.router)
    return TestClient(app)


_G = [{"name": "Work", "allow_send": True, "members": [
    {"id": "201333333333@c.us", "name": "Sara", "type": "contact"}]},
    {"name": "Family", "members": [{"id": "201111111111@c.us", "name": "Mum", "type": "contact"}]}]


def test_old_groups_come_back_with_off_flags(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch, _G)
    g = c.get("/api/whatsapp/whitelist").json()["groups"]
    assert g[1]["allow_reply"] is False and g[1]["allow_send"] is False and g[1]["id"]


def test_resolve_group_by_name(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch, _G)
    r = c.get("/api/whatsapp/groups/resolve", params={"name": "work"}).json()
    assert [m["name"] for m in r["members"]] == ["Sara"]
    assert c.get("/api/whatsapp/groups/resolve", params={"name": "zzz"}).status_code == 404


def test_send_is_blocked_without_approval(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch, _G)
    body = {"group": "Work", "message": "hi", "approval_token": "1.x"}
    assert c.post("/api/whatsapp/groups/send", json=body).status_code == 403
    assert _FakeClient.sent == []


def test_send_off_group_is_blocked(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch, _G)
    r = c.post("/api/whatsapp/groups/send-preview", json={"group": "Family", "message": "hi"})
    assert r.status_code == 403 and r.json()["detail"] == "send_not_allowed"


def test_preview_then_send_exact_text(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch, _G)
    pv = c.post("/api/whatsapp/groups/send-preview", json={"group": "Work", "message": "Meet at 5"}).json()
    assert pv["recipient_count"] == 1 and pv["requires_approval"]
    # changed text with the old token is refused
    bad = c.post("/api/whatsapp/groups/send", json={"group": "Work", "message": "Meet at 6",
                                                    "approval_token": pv["approval_token"]})
    assert bad.status_code == 403 and _FakeClient.sent == []
    ok = c.post("/api/whatsapp/groups/send", json={"group": "Work", "message": "Meet at 5",
                                                   "approval_token": pv["approval_token"]})
    assert ok.status_code == 200
    assert len(_FakeClient.sent) == 1
    assert _FakeClient.sent[0][1]["body"] == "Meet at 5"
    assert _FakeClient.sent[0][1]["targets"] == [{"type": "contact", "id": "201333333333@c.us"}]


def test_old_index_send_is_gated_too(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch, _G)
    r = c.post("/api/whatsapp/whitelist/0/send", json={"group_id": 0, "message": "hi"})
    assert r.status_code == 403 and _FakeClient.sent == []


def test_permissions_save_and_reload(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch, _G)
    r = c.put("/api/whatsapp/whitelist/1", json={"allow_reply": True})
    assert r.status_code == 200
    g = c.get("/api/whatsapp/whitelist").json()["groups"][1]
    assert g["allow_reply"] is True and g["allow_send"] is False
