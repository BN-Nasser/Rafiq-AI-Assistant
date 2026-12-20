"""A purge that stops on an error says exactly what is known.

The run route deletes layer by layer. When a layer fails it now stops - the
layers after it are left untouched - and answers with what was removed, which
layer failed with an uncertain outcome, and what was never attempted. The
provider's error text is not sent back, because it can quote the memory it was
working on.
"""
import asyncio
import json

import pytest

from api.routes import memory_maintenance as mmr
from utils import memory_maintenance as mm

SECRET = "private memory text that must not leave the server"


class FakeCollection:
    def __init__(self, fail_after=None):
        # fail_after=None -> always succeeds; 0 -> raises before deleting;
        # n -> deletes n ids, then raises (a partial mutation)
        self.fail_after = fail_after
        self.deleted = []

    def delete(self, ids):
        if self.fail_after is None:
            self.deleted.extend(ids)
            return
        self.deleted.extend(ids[: self.fail_after])
        raise RuntimeError(SECRET)


class FakeManager:
    def __init__(self, collections):
        self.collections = collections


def _layers():
    return {
        "rafiq_semantic": [{"id": "a", "text": "old note", "meta": {"importance": 1}}],
        "rafiq_episodic": [{"id": "b", "text": "old episode", "meta": {"importance": 1}}],
        "rafiq_preferences": [{"id": "c", "text": "old pref", "meta": {"importance": 1}}],
    }


def _patch(monkeypatch, manager):
    monkeypatch.setattr(mmr, "_manager", lambda: manager)
    monkeypatch.setattr(
        mmr, "_read",
        lambda m: (_layers(), {"rafiq_semantic": 1, "rafiq_episodic": 1, "rafiq_preferences": 1}),
    )
    monkeypatch.setattr(mmr, "_ttls", lambda: {k: None for k in _layers()})
    monkeypatch.setattr(mm, "check_token", lambda action, hits, token: None)


def test_a_clean_run_reports_what_was_removed(monkeypatch):
    semantic, episodic, prefs = FakeCollection(), FakeCollection(), FakeCollection()
    _patch(monkeypatch, FakeManager({
        "rafiq_semantic": semantic, "rafiq_episodic": episodic, "rafiq_preferences": prefs,
    }))

    result = asyncio.run(mmr.run(mmr.Run(action="purge", token="t")))

    assert result["removed"] == 3
    assert result["per_layer"] == {"rafiq_semantic": 1, "rafiq_episodic": 1, "rafiq_preferences": 1}
    assert semantic.deleted == ["a"] and prefs.deleted == ["c"]


def test_the_run_stops_at_the_failed_layer(monkeypatch):
    semantic, episodic, prefs = FakeCollection(), FakeCollection(fail_after=0), FakeCollection()
    _patch(monkeypatch, FakeManager({
        "rafiq_semantic": semantic, "rafiq_episodic": episodic, "rafiq_preferences": prefs,
    }))

    response = asyncio.run(mmr.run(mmr.Run(action="purge", token="t")))
    body = json.loads(response.body)

    assert response.status_code == 500
    assert body["status"] == "partial"
    assert body["per_layer"] == {"rafiq_semantic": 1}, "only confirmed removals are listed"
    assert body["removed"] == 1
    assert body["failed"] == {"layer": "rafiq_episodic", "outcome": "uncertain"}
    assert body["not_attempted"] == ["rafiq_preferences"]
    assert prefs.deleted == [], "layers after the failure are left untouched"


def test_a_layer_that_may_have_mutated_before_raising_is_called_uncertain(monkeypatch):
    semantic = FakeCollection()
    episodic = FakeCollection(fail_after=1)   # deletes b, then raises
    prefs = FakeCollection()
    _patch(monkeypatch, FakeManager({
        "rafiq_semantic": semantic, "rafiq_episodic": episodic, "rafiq_preferences": prefs,
    }))

    response = asyncio.run(mmr.run(mmr.Run(action="purge", token="t")))
    body = json.loads(response.body)

    assert body["failed"]["layer"] == "rafiq_episodic"
    assert body["failed"]["outcome"] == "uncertain"
    assert "rafiq_episodic" not in body["per_layer"], "an uncertain layer is not reported as removed"
    assert episodic.deleted == ["b"], "the fake did mutate before raising"
    assert prefs.deleted == []


def test_the_provider_error_text_is_not_sent_back(monkeypatch):
    _patch(monkeypatch, FakeManager({
        "rafiq_semantic": FakeCollection(),
        "rafiq_episodic": FakeCollection(fail_after=0),
        "rafiq_preferences": FakeCollection(),
    }))

    response = asyncio.run(mmr.run(mmr.Run(action="purge", token="t")))

    assert SECRET not in response.body.decode("utf-8")


def test_a_bad_token_still_refuses(monkeypatch):
    semantic = FakeCollection()
    _patch(monkeypatch, FakeManager({"rafiq_semantic": semantic}))
    monkeypatch.setattr(mm, "check_token", lambda action, hits, token: "token_expired")

    response = asyncio.run(mmr.run(mmr.Run(action="purge", token="wrong")))

    assert response.status_code == 400
    assert semantic.deleted == [], "nothing may be deleted without a valid token"
