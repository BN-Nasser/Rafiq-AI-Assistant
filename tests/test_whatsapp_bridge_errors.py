"""A WhatsApp bridge failure answers a fixed sentence, not the exception.

These payloads are shown in the WhatsApp manager page. The exception text can
carry the bridge's own reply, and the request carries a phone number or a
message id, so the page gets one sentence and the log gets the error type.
"""
import asyncio
import json
import logging

import api.routes.whatsapp as wa

SECRET = "bridge said: could not deliver to the user's number 01000000000"


class _Client:
    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def get(self, *args, **kwargs):
        raise RuntimeError(SECRET)

    async def post(self, *args, **kwargs):
        raise RuntimeError(SECRET)


def _payload(monkeypatch, coro_factory):
    monkeypatch.setattr(wa.httpx, "AsyncClient", _Client)
    return asyncio.run(coro_factory())


def _check(payload, expected_keys):
    assert payload["error"] == wa.BRIDGE_DOWN
    assert SECRET not in json.dumps(payload)
    for key, value in expected_keys.items():
        assert payload[key] == value


def test_contacts_and_groups_report_a_fixed_sentence(monkeypatch, caplog):
    with caplog.at_level(logging.ERROR):
        contacts = _payload(monkeypatch, wa.get_wa_contacts)
        groups = _payload(monkeypatch, wa.get_wa_groups)
    _check(contacts, {"contacts": []})
    _check(groups, {"groups": []})
    logged = " ".join(r.getMessage() for r in caplog.records)
    assert SECRET not in logged
    assert "RuntimeError" in logged


def test_contact_lookups_report_a_fixed_sentence(monkeypatch):
    _check(
        _payload(monkeypatch, lambda: wa.check_number("201000000000")),
        {"exists": False},
    )
    _check(
        _payload(monkeypatch, lambda: wa.get_profile_picture("201000000000@c.us")),
        {"url": None},
    )
    _check(
        _payload(monkeypatch, lambda: wa.get_message_status("ABC123")),
        {"found": False},
    )


def test_cache_and_sync_report_a_fixed_sentence(monkeypatch):
    _check(
        _payload(monkeypatch, wa.get_contacts_cache),
        {"contacts": [], "groups": []},
    )
    payload = _payload(monkeypatch, wa.sync_contacts)
    _check(payload, {})
