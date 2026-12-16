"""Offline API checks for the contact directory and sync (fake WhatsApp bridge)."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from api.routes import whatsapp as wa  # noqa: E402
from utils import contact_directory as cdir  # noqa: E402

BRIDGE = [{"id": "201111111111@c.us", "name": "Mum"}, {"id": "201222222222@c.us", "name": "Dad"},
          {"id": "201333333333@c.us", "name": "Sara"}]


class _Resp:
    """Stands in for an httpx response, so it carries a status code too."""

    def __init__(self, data, status_code=200):
        self._d = data
        self.status_code = status_code

    def json(self):
        return self._d


def _fake(contacts, down=False):
    class _C:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def get(self, url):
            if down:
                raise OSError("bridge down")
            return _Resp({"contacts": contacts})
    return _C


def _client(tmp_path, monkeypatch, saved, groups=(), bridge=BRIDGE, down=False):
    monkeypatch.setattr(cdir, "DEFAULT_PATH", tmp_path / "contacts.json")
    (tmp_path / "contacts.json").write_text(json.dumps({"contacts": saved}), encoding="utf-8")
    g = tmp_path / "wl.json"
    g.write_text(json.dumps({"groups": list(groups)}), encoding="utf-8")
    monkeypatch.setattr(wa, "WHITELIST_FILE", str(g))
    monkeypatch.setattr(wa.httpx, "AsyncClient", _fake(bridge, down))
    app = FastAPI()
    app.include_router(wa.router)
    return TestClient(app)


_SAVED = [{"id": "201111111111@c.us", "name": "Mum", "number": "201111111111", "source": "whatsapp"}]
_GROUPS = [{"name": "Family", "members": [{"id": "201111111111@c.us", "name": "Mum", "type": "contact"}]}]


def test_preview_changes_nothing(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch, _SAVED, _GROUPS)
    r = c.post("/api/whatsapp/directory/sync-preview", json={"source": "bridge"}).json()
    assert r["new_count"] == 2 and r["already_saved"] == 1
    assert len(cdir.load()["contacts"]) == 1


def test_apply_adds_only_new_and_keeps_groups(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch, _SAVED, _GROUPS)
    r = c.post("/api/whatsapp/directory/sync-apply", json={"source": "bridge"}).json()
    assert r["added_count"] == 2 and r["total"] == 3
    again = c.post("/api/whatsapp/directory/sync-apply", json={"source": "bridge"}).json()
    assert again["added_count"] == 0 and again["total"] == 3          # no duplicates
    groups = c.get("/api/whatsapp/whitelist").json()["groups"]
    assert [m["name"] for m in groups[0]["members"]] == ["Mum"]       # memberships untouched


def test_apply_subset(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch, _SAVED, _GROUPS)
    r = c.post("/api/whatsapp/directory/sync-apply", json={"source": "bridge", "numbers": ["201333333333"]}).json()
    assert [x["name"] for x in r["added"]] == ["Sara"]


def test_vcf_import(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch, _SAVED, _GROUPS)
    vcf = "BEGIN:VCARD\nFN:Omar\nTEL:0155 555 5555\nEND:VCARD\n"
    r = c.post("/api/whatsapp/directory/sync-apply",
               json={"source": "vcf", "vcf": vcf, "default_country_code": "20"}).json()
    assert r["added"][0]["number"] == "201555555555" and r["added"][0]["source"] == "vcf"
    assert c.post("/api/whatsapp/directory/sync-preview", json={"source": "vcf", "vcf": ""}).status_code == 400


def test_bridge_down_is_a_clear_error(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch, _SAVED, _GROUPS, down=True)
    r = c.post("/api/whatsapp/directory/sync-preview", json={"source": "bridge"})
    assert r.status_code == 502 and r.json()["detail"] == "bridge_unreachable"


def test_directory_search_with_group_chips(tmp_path, monkeypatch):
    saved = _SAVED + [{"id": "201333333333@c.us", "name": "Sara", "number": "201333333333", "source": "whatsapp"}]
    c = _client(tmp_path, monkeypatch, saved, _GROUPS)
    r = c.get("/api/whatsapp/directory", params={"q": "mu"}).json()
    assert r["shown"] == 1 and r["total"] == 2 and r["contacts"][0]["groups"] == ["Family"]
    assert c.get("/api/whatsapp/directory", params={"q": "3333"}).json()["contacts"][0]["name"] == "Sara"
