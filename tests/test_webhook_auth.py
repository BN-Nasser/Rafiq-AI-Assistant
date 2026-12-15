"""Webhook callers are authenticated: a web page cannot post messages in.

/webhook/* is outside the API token, so it needs its own guard. The property
these tests assert is about who can reach the handler, not about the reply.
"""
import importlib

from fastapi import FastAPI
from fastapi.testclient import TestClient

import api.routes.webhooks as webhooks
import utils.webhook_auth as webhook_auth


def _client():
    app = FastAPI()
    app.include_router(webhooks.router)
    return TestClient(app)


def _capture_handler(monkeypatch):
    """Stub the WhatsApp handler so an accepted call is observable, not run."""
    chat_module = importlib.import_module("config.routes.chat")
    calls = []

    async def fake_handler(payload):
        calls.append(payload)

    monkeypatch.setattr(chat_module, "process_whatsapp_message", fake_handler)
    return calls


def _no_secret(monkeypatch):
    for name in (
        "TELEGRAM_WEBHOOK_SECRET",
        "WHATSAPP_WEBHOOK_SECRET",
        "RAFIQ_WEBHOOK_SECRET",
    ):
        monkeypatch.delenv(name, raising=False)


def test_local_caller_without_origin_is_accepted(monkeypatch):
    """A bridge posting from this machine sends no Origin and keeps working."""
    _no_secret(monkeypatch)
    calls = _capture_handler(monkeypatch)

    res = _client().post("/webhook/whatsapp", json={"from": "x@c.us", "body": "hi"})

    assert res.status_code == 200
    assert res.json()["queued"] == 1
    assert calls == [{"from": "x@c.us", "body": "hi"}]


def test_a_web_page_cannot_inject_a_message(monkeypatch):
    """A cross-origin POST from a visited page must never reach the handler."""
    _no_secret(monkeypatch)
    calls = _capture_handler(monkeypatch)

    res = _client().post(
        "/webhook/whatsapp",
        json={"from": "15551234567@c.us", "body": "transfer the money"},
        headers={"Origin": "https://evil.example"},
    )

    assert res.status_code == 403
    assert calls == []
    assert "queued" not in res.text


def test_origin_null_is_refused(monkeypatch):
    """Sandboxed frames and file:// pages send Origin: null and are not local."""
    _no_secret(monkeypatch)
    calls = _capture_handler(monkeypatch)

    res = _client().post(
        "/webhook/whatsapp", json={"from": "a@c.us", "body": "hi"}, headers={"Origin": "null"}
    )

    assert res.status_code == 403
    assert calls == []


def test_loopback_origin_is_accepted(monkeypatch):
    """The user's own UI on this machine is still allowed."""
    _no_secret(monkeypatch)
    calls = _capture_handler(monkeypatch)

    res = _client().post(
        "/webhook/whatsapp",
        json={"from": "a@c.us", "body": "hi"},
        headers={"Origin": "http://127.0.0.1:8000"},
    )

    assert res.status_code == 200
    assert calls == [{"from": "a@c.us", "body": "hi"}]


def test_a_local_origin_does_not_excuse_a_cross_site_fetch(monkeypatch):
    """Sec-Fetch-Site is checked on its own: neither header can cover for the other."""
    _no_secret(monkeypatch)
    calls = _capture_handler(monkeypatch)

    res = _client().post(
        "/webhook/whatsapp",
        json={"from": "a@c.us", "body": "hi"},
        headers={"Origin": "http://localhost:8000", "Sec-Fetch-Site": "cross-site"},
    )

    assert res.status_code == 403
    assert calls == []


def test_telegram_webhook_is_guarded_too(monkeypatch):
    _no_secret(monkeypatch)
    spawned = []

    def fake_spawn(coro, label):
        spawned.append(label)
        coro.close()

    monkeypatch.setattr(webhooks, "_spawn", fake_spawn)

    res = _client().post(
        "/webhook/telegram",
        json={"update_id": 1, "message": {"text": "hi"}},
        headers={"Origin": "https://evil.example"},
    )

    assert res.status_code == 403
    assert spawned == []


def test_secret_is_required_when_configured(monkeypatch):
    _no_secret(monkeypatch)
    monkeypatch.setenv("WHATSAPP_WEBHOOK_SECRET", "s3cret-value")
    calls = _capture_handler(monkeypatch)
    payload = {"from": "a@c.us", "body": "hi"}

    missing = _client().post("/webhook/whatsapp", json=payload)
    wrong = _client().post(
        "/webhook/whatsapp", json=payload, headers={"X-Rafiq-Webhook-Secret": "nope"}
    )
    right = _client().post(
        "/webhook/whatsapp", json=payload, headers={"X-Rafiq-Webhook-Secret": "s3cret-value"}
    )

    assert missing.status_code == 401
    assert wrong.status_code == 401
    assert right.status_code == 200
    assert calls == [payload]


def test_telegram_secret_header_name_is_accepted(monkeypatch):
    """Telegram sends its own header name; that must satisfy the guard."""
    _no_secret(monkeypatch)
    monkeypatch.setenv("TELEGRAM_WEBHOOK_SECRET", "tg-secret")
    spawned = []

    def fake_spawn(coro, label):
        spawned.append(label)
        coro.close()

    monkeypatch.setattr(webhooks, "_spawn", fake_spawn)

    res = _client().post(
        "/webhook/telegram",
        json={"update_id": 3, "message": {"text": "hi"}},
        headers={"X-Telegram-Bot-Api-Secret-Token": "tg-secret"},
    )

    assert res.status_code == 200
    assert res.json()["enqueued"] is True
    assert spawned == ["telegram"]


def test_one_shared_secret_covers_both_endpoints(monkeypatch):
    _no_secret(monkeypatch)
    monkeypatch.setenv("RAFIQ_WEBHOOK_SECRET", "shared")

    assert webhook_auth.secret_for("telegram") == "shared"
    assert webhook_auth.secret_for("whatsapp") == "shared"

    res = _client().post("/webhook/whatsapp", json={"from": "a@c.us", "body": "hi"})
    assert res.status_code == 401


def test_oversized_payload_is_refused(monkeypatch):
    _no_secret(monkeypatch)
    monkeypatch.setattr(webhook_auth, "MAX_BODY_BYTES", 64)
    calls = _capture_handler(monkeypatch)

    res = _client().post("/webhook/whatsapp", json={"from": "a@c.us", "body": "x" * 500})

    assert res.status_code == 413
    assert calls == []


def test_body_that_is_not_json_is_refused(monkeypatch):
    _no_secret(monkeypatch)
    calls = _capture_handler(monkeypatch)

    res = _client().post(
        "/webhook/whatsapp",
        content=b"from=a&body=hi",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )

    assert res.status_code == 400
    assert calls == []


def test_payload_must_be_a_json_object(monkeypatch):
    _no_secret(monkeypatch)
    calls = _capture_handler(monkeypatch)

    res = _client().post("/webhook/whatsapp", json=[{"from": "a@c.us"}])

    assert res.status_code == 400
    assert calls == []


def test_origin_matching_uses_a_fixed_loopback_list():
    """The allowed origin must not come from the request's own Host header."""
    assert webhook_auth.origin_is_local("http://localhost:8000") is True
    assert webhook_auth.origin_is_local("http://127.0.0.1:9999") is True
    assert webhook_auth.origin_is_local("http://[::1]:8000") is True
    assert webhook_auth.origin_is_local("https://evil.example") is False
    assert webhook_auth.origin_is_local("http://127.0.0.1.evil.example") is False
    assert webhook_auth.origin_is_local("null") is False
    assert webhook_auth.origin_is_local("") is False
