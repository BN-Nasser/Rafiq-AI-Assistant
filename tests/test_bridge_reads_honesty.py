"""Reads from the WhatsApp bridge must not invent an answer.

Three places treated a failed or unexpected bridge response as data: the health
check called a body without a status "connected", the contact sync turned a
failed read into an empty contact list, and the summary turned an unreachable
bridge into zero contacts and zero groups.
"""
import asyncio
import types

import pytest
from fastapi import HTTPException

import api.routes.whatsapp as wa_module
import config.routes.health as health_module


class _Resp:
    def __init__(self, status_code, payload=None, raises=False):
        self.status_code = status_code
        self._payload = payload
        self._raises = raises

    def json(self):
        if self._raises:
            raise ValueError("not json")
        return self._payload


# ── health ────────────────────────────────────────────────────────────────

def _health(monkeypatch, result):
    def fake_get(url, **kwargs):
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(health_module.requests, "get", fake_get)
    return asyncio.run(health_module.health_check())


def test_health_does_not_call_a_bodyless_answer_connected(monkeypatch):
    out = _health(monkeypatch, _Resp(200, {}))
    assert out["services"]["whatsapp"] != "connected"
    assert out["services"]["whatsapp"] == "unknown"


def test_health_reports_the_status_the_bridge_gave(monkeypatch):
    out = _health(monkeypatch, _Resp(200, {"status": "CONNECTED"}))
    assert out["services"]["whatsapp"] == "CONNECTED"


def test_health_reports_a_bridge_http_error(monkeypatch):
    out = _health(monkeypatch, _Resp(500, {}))
    assert out["services"]["whatsapp"] == "bridge_http_500"


def test_health_reports_an_unreachable_bridge(monkeypatch):
    out = _health(monkeypatch, ConnectionError("refused"))
    assert out["services"]["whatsapp"] == "not_running"


# ── contact sync source ───────────────────────────────────────────────────

class _Client:
    def __init__(self, resp):
        self._resp = resp

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def get(self, url, **kwargs):
        if isinstance(self._resp, Exception):
            raise self._resp
        return self._resp


def _source(monkeypatch, resp):
    monkeypatch.setattr(wa_module.httpx, "AsyncClient", lambda *a, **k: _Client(resp))
    req = wa_module.ContactSyncRequest(source="bridge")
    return asyncio.run(wa_module._source_contacts(req))


def test_a_failed_contact_read_is_an_error_not_an_empty_list(monkeypatch):
    with pytest.raises(HTTPException) as err:
        _source(monkeypatch, _Resp(500, {"contacts": []}))
    assert err.value.status_code == 502
    assert "500" in str(err.value.detail)


def test_a_bridge_that_returns_no_contacts_field_is_an_error(monkeypatch):
    with pytest.raises(HTTPException):
        _source(monkeypatch, _Resp(200, {"unexpected": True}))


def test_an_unreachable_bridge_is_reported(monkeypatch):
    with pytest.raises(HTTPException) as err:
        _source(monkeypatch, ConnectionError("refused"))
    assert err.value.detail == "bridge_unreachable"


def test_a_real_contact_list_is_returned(monkeypatch):
    contacts = [{"id": "1@c.us", "name": "Example"}]
    assert _source(monkeypatch, _Resp(200, {"contacts": contacts})) == contacts


# ── summary ───────────────────────────────────────────────────────────────

def test_summary_says_when_the_bridge_could_not_be_read(monkeypatch):
    monkeypatch.setattr(wa_module.httpx, "AsyncClient", lambda *a, **k: _Client(ConnectionError("refused")))
    monkeypatch.setattr(wa_module, "_load_whitelist", lambda: {"groups": []})

    out = asyncio.run(wa_module.get_whatsapp_summary())

    assert out["bridge"] == "unreachable"
    assert out["contacts_count"] == 0
    assert any("contacts" in e for e in out["bridge_errors"])
    assert any("groups" in e for e in out["bridge_errors"])


def test_summary_reports_ok_when_the_bridge_answers(monkeypatch):
    monkeypatch.setattr(
        wa_module.httpx, "AsyncClient", lambda *a, **k: _Client(_Resp(200, {"contacts": [1, 2]}))
    )
    monkeypatch.setattr(wa_module, "_load_whitelist", lambda: {"groups": []})

    out = asyncio.run(wa_module.get_whatsapp_summary())

    assert out["bridge"] == "ok"
    assert out["bridge_errors"] == []
    assert out["contacts_count"] == 2
