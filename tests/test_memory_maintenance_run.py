"""A purge that stops on an error says exactly what is known.

The run route deletes layer by layer. When a layer fails it now stops - the
layers after it are left untouched - and answers with what was removed, which
layer failed with an uncertain outcome, and what was never attempted. The
provider's error text is not sent back, because it can quote the memory it was
working on.
"""
import asyncio
import json
import logging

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


# ── privacy of the failure paths ────────────────────────────────────────────
# The provider's error text can quote the memory it was working on, so neither
# the response nor the log may carry it, and the log must not carry a traceback.

class ExplodingManager:
    def __init__(self):
        raise RuntimeError(SECRET)

    collections = {}


def _records(caplog):
    return [r for r in caplog.records if r.name == "Rafiq.MemoryMaintenance"]


def test_a_delete_failure_logs_no_exception_text_and_no_traceback(monkeypatch, caplog):
    _patch(monkeypatch, FakeManager({
        "rafiq_semantic": FakeCollection(fail_after=0),
        "rafiq_episodic": FakeCollection(),
        "rafiq_preferences": FakeCollection(),
    }))

    with caplog.at_level(logging.DEBUG, logger="Rafiq.MemoryMaintenance"):
        asyncio.run(mmr.run(mmr.Run(action="purge", token="t")))

    records = _records(caplog)
    assert records, "the failure must still be logged"
    record = records[-1]
    assert record.exc_info is None, "no traceback may be attached"
    assert "rafiq_semantic" in record.getMessage()
    assert "RuntimeError" in record.getMessage(), "the error category is kept"
    assert SECRET not in record.getMessage()


def test_a_setup_failure_answers_a_fixed_message(monkeypatch, caplog):
    monkeypatch.setattr(mmr, "_manager", lambda: (_ for _ in ()).throw(RuntimeError(SECRET)))

    with caplog.at_level(logging.DEBUG, logger="Rafiq.MemoryMaintenance"):
        preview_response = asyncio.run(mmr.preview(mmr.Preview(action="purge")))
        run_response = asyncio.run(mmr.run(mmr.Run(action="purge", token="t")))

    for response in (preview_response, run_response):
        assert response.status_code == 503
        body = json.loads(response.body)
        assert body["error"] == "memory_unavailable"
        assert body["detail"] == "The memory store did not answer. Nothing was changed."
        assert SECRET not in response.body.decode("utf-8")

    for record in _records(caplog):
        assert record.exc_info is None, "no traceback may be attached"
        assert SECRET not in record.getMessage()
        assert "RuntimeError" in record.getMessage()
