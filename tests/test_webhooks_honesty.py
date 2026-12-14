"""Webhook honesty: internal forward target, tracked background tasks, no fake success."""
import asyncio

from fastapi import FastAPI
from fastapi.testclient import TestClient

import api.routes.webhooks as webhooks


def _client():
    app = FastAPI()
    app.include_router(webhooks.router)
    return TestClient(app)


def test_whatsapp_forward_targets_the_receiving_server(monkeypatch):
    """The forward must go to the server that received the webhook, not a hard-coded port."""
    monkeypatch.delenv("RAFI_INTERNAL_BASE_URL", raising=False)
    seen = {}

    async def fake_forward(base_url, entry):
        seen["base_url"] = base_url
        seen["body"] = entry.get("body")

    monkeypatch.setattr(webhooks, "_forward_to_chat_api", fake_forward)

    body = _client().post("/webhook/whatsapp", json={"from": "x@c.us", "body": "hi"}).json()

    assert body["status"] == "received"
    assert body["count"] == 1
    assert body["queued"] == 1
    assert body["target"] == "http://testserver"


def test_whatsapp_forward_honours_env_override(monkeypatch):
    monkeypatch.setenv("RAFI_INTERNAL_BASE_URL", "http://127.0.0.1:9123/")

    body = _client().post("/webhook/whatsapp", json={"from": "x@c.us", "body": "hi"}).json()

    assert body["target"] == "http://127.0.0.1:9123"


def test_whatsapp_counts_each_entry(monkeypatch):
    async def fake_forward(base_url, entry):
        return None

    monkeypatch.setattr(webhooks, "_forward_to_chat_api", fake_forward)
    payload = {"entry": [{"from": "a@c.us", "body": "one"}, {"from": "b@c.us", "body": "two"}]}

    body = _client().post("/webhook/whatsapp", json=payload).json()

    assert body["count"] == 2
    assert body["queued"] == 2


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


def test_spawn_keeps_a_strong_reference_until_done():
    async def main():
        async def slow():
            await asyncio.sleep(0.01)
            return 1

        task = webhooks._spawn(slow(), "test")
        assert task in webhooks._background_tasks
        await task
        await asyncio.sleep(0)
        assert task not in webhooks._background_tasks
        return task.result()

    assert asyncio.run(main()) == 1
