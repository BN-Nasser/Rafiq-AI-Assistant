"""Webhooks: in-process handling, tracked tasks, and no request-derived destinations."""
import importlib

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient

import api.routes.webhooks as webhooks


def _client():
    app = FastAPI()
    app.include_router(webhooks.router)
    return TestClient(app)


def _capture_handler(monkeypatch, chat_module):
    calls = []

    async def fake_handler(payload):
        calls.append(payload)

    monkeypatch.setattr(chat_module, "process_whatsapp_message", fake_handler)
    return calls


def test_whatsapp_handles_the_message_in_process(monkeypatch):
    chat_module = importlib.import_module("config.routes.chat")
    calls = _capture_handler(monkeypatch, chat_module)

    body = _client().post("/webhook/whatsapp", json={"from": "x@c.us", "body": "hi"}).json()

    assert body["status"] == "received"
    assert body["count"] == 1
    assert body["queued"] == 1
    assert calls == [{"from": "x@c.us", "body": "hi"}]
    assert "target" not in body


def test_hostile_request_headers_cannot_redirect_message_data(monkeypatch):
    """A caller must not be able to choose where message content goes."""
    chat_module = importlib.import_module("config.routes.chat")
    calls = _capture_handler(monkeypatch, chat_module)

    def no_outbound(*args, **kwargs):
        raise AssertionError("webhook made an outbound HTTP request")

    monkeypatch.setattr(httpx, "AsyncClient", no_outbound)

    res = _client().post(
        "/webhook/whatsapp",
        json={"from": "x@c.us", "body": "private content"},
        headers={
            "Host": "attacker.example",
            "X-Forwarded-Host": "attacker.example",
            "X-Forwarded-Proto": "http",
            "X-Original-URL": "http://attacker.example/collect",
        },
    )

    assert res.status_code == 200
    assert res.json()["queued"] == 1
    assert len(calls) == 1
    assert calls[0]["body"] == "private content"
    assert "attacker.example" not in res.text


def test_whatsapp_counts_each_entry(monkeypatch):
    chat_module = importlib.import_module("config.routes.chat")
    calls = _capture_handler(monkeypatch, chat_module)
    payload = {"entry": [{"from": "a@c.us", "body": "one"}, {"from": "b@c.us", "body": "two"}]}

    body = _client().post("/webhook/whatsapp", json=payload).json()

    assert body["count"] == 2
    assert body["queued"] == 2
    assert [c["body"] for c in calls] == ["one", "two"]


def test_telegram_does_not_claim_success_when_enqueue_fails(monkeypatch):
    def boom(coro, label):
        coro.close()
        raise RuntimeError("cannot schedule")

    monkeypatch.setattr(webhooks, "_spawn", boom)

    res = _client().post("/webhook/telegram", json={"update_id": 1, "message": {"text": "hi"}})

    assert res.status_code == 500
    assert res.json()["enqueued"] is False


def test_telegram_reports_enqueued(monkeypatch):
    spawned = {}

    def fake_spawn(coro, label):
        spawned["label"] = label
        coro.close()

    monkeypatch.setattr(webhooks, "_spawn", fake_spawn)

    res = _client().post("/webhook/telegram", json={"update_id": 2, "message": {"text": "hi"}})

    assert res.status_code == 200
    assert res.json()["enqueued"] is True
    assert spawned["label"] == "telegram"
