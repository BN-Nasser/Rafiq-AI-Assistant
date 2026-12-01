"""Offline: the pause-replies master switch (helpers and API)."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from api.routes import whatsapp as wa  # noqa: E402
from utils import contact_groups as cg  # noqa: E402


def test_off_by_default_and_missing_or_bad_file(tmp_path):
    assert cg.replies_paused(tmp_path / "none.json") is False
    p = tmp_path / "s.json"
    p.write_text("not json")
    assert cg.replies_paused(p) is False
    p.write_text(json.dumps({"paused": "yes"}))
    assert cg.replies_paused(p) is False  # only a real true pauses


def test_set_and_clear(tmp_path):
    p = tmp_path / "d" / "s.json"
    assert cg.set_paused(True, p) is True and cg.replies_paused(p) is True
    assert cg.set_paused(False, p) is False and cg.replies_paused(p) is False


def test_set_keeps_other_settings(tmp_path):
    p = tmp_path / "s.json"
    p.write_text(json.dumps({"other": 1}))
    cg.set_paused(True, p)
    assert json.loads(p.read_text()) == {"other": 1, "paused": True}


def test_api_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(cg, "SETTINGS_PATH", tmp_path / "s.json")
    app = FastAPI()
    app.include_router(wa.router)
    c = TestClient(app)
    assert c.get("/api/whatsapp/settings").json() == {"paused": False}
    assert c.put("/api/whatsapp/settings", json={"paused": True}).json() == {"paused": True}
    assert c.get("/api/whatsapp/settings").json() == {"paused": True}
    assert c.put("/api/whatsapp/settings", json={"paused": False}).json() == {"paused": False}
    assert c.put("/api/whatsapp/settings", json={"paused": "maybe"}).status_code == 422


def test_pausing_does_not_touch_group_permissions(tmp_path, monkeypatch):
    monkeypatch.setattr(cg, "SETTINGS_PATH", tmp_path / "s.json")
    w = tmp_path / "w.json"
    w.write_text(json.dumps({"groups": [{"name": "F", "allow_reply": True, "members": [{"id": "201111111111@c.us", "type": "contact"}]}]}))
    cg.set_paused(True)
    assert cg.sender_may_reply("201111111111", w) is True  # permissions unchanged; the webhook checks the pause first
