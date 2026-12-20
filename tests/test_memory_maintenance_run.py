"""A purge that only partly worked says which layers were emptied.

The run route deleted layer by layer. If one collection raised, the route
answered 500 with no body, so the user could not tell what had already been
deleted - and the remaining layers were never attempted.
"""
import asyncio
import json

import pytest

from api.routes import memory_maintenance as mmr
from utils import memory_maintenance as mm


class FakeCollection:
    def __init__(self, fail=False):
        self.fail = fail
        self.deleted = []

    def delete(self, ids):
        if self.fail:
            raise RuntimeError("chroma is not answering")
        self.deleted.extend(ids)


class FakeManager:
    def __init__(self, collections):
        self.collections = collections


def _layers():
    return {
        "rafiq_semantic": [{"id": "a", "text": "old note", "meta": {"importance": 1}}],
        "rafiq_episodic": [{"id": "b", "text": "old episode", "meta": {"importance": 1}}],
    }


def _patch(monkeypatch, manager):
    monkeypatch.setattr(mmr, "_manager", lambda: manager)
    monkeypatch.setattr(mmr, "_read", lambda m: (_layers(), {"rafiq_semantic": 1, "rafiq_episodic": 1}))
    monkeypatch.setattr(mmr, "_ttls", lambda: {"rafiq_semantic": None, "rafiq_episodic": None})
    monkeypatch.setattr(mm, "check_token", lambda action, hits, token: None)


def test_a_clean_run_reports_what_was_removed(monkeypatch):
    semantic = FakeCollection()
    episodic = FakeCollection()
    _patch(monkeypatch, FakeManager({"rafiq_semantic": semantic, "rafiq_episodic": episodic}))

    result = asyncio.run(mmr.run(mmr.Run(action="purge", token="t")))

    assert result["removed"] == 2
    assert result["per_layer"] == {"rafiq_semantic": 1, "rafiq_episodic": 1}
    assert semantic.deleted == ["a"] and episodic.deleted == ["b"]


def test_a_layer_that_fails_does_not_hide_the_rest(monkeypatch):
    semantic = FakeCollection(fail=True)
    episodic = FakeCollection()
    _patch(monkeypatch, FakeManager({"rafiq_semantic": semantic, "rafiq_episodic": episodic}))

    response = asyncio.run(mmr.run(mmr.Run(action="purge", token="t")))

    assert response.status_code == 500
    body = json.loads(response.body)
    assert body["status"] == "partial"
    assert body["per_layer"] == {"rafiq_episodic": 1}, "what was removed is reported"
    assert "rafiq_semantic" in body["errors"]
    assert "chroma is not answering" in body["errors"]["rafiq_semantic"]
    assert episodic.deleted == ["b"], "the other layers are still processed"


def test_a_bad_token_still_refuses(monkeypatch):
    semantic = FakeCollection()
    _patch(monkeypatch, FakeManager({"rafiq_semantic": semantic}))
    monkeypatch.setattr(mm, "check_token", lambda action, hits, token: "token_expired")

    response = asyncio.run(mmr.run(mmr.Run(action="purge", token="wrong")))

    assert response.status_code == 400
    assert semantic.deleted == [], "nothing may be deleted without a valid token"
