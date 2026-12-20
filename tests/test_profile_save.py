"""The profile save either lands or says it did not.

UserProfile.save swallowed database errors after a log line, so /api/profile/update
answered "updated" for a nickname or personality that was never stored - and the
profile is injected into every prompt. A profile that could not be read at all
came back as defaults, and saving that copy would have replaced the stored one.
"""
import asyncio
import json

import pytest

from agents.memory_agent.tools import user_profile as up
from config.routes import config_api
from database import connection as db_conn
from database import models as db_models


class FakeRow:
    def __init__(self, user_id, profile_data):
        self.user_id = user_id
        self.profile_data = profile_data


class FakeQuery:
    def __init__(self, row):
        self._row = row

    def filter(self, *args, **kwargs):
        return self

    def first(self):
        return self._row


class FakeSession:
    def __init__(self, row=None, commit_error=None, query_error=None):
        self.row = row
        self.commit_error = commit_error
        self.query_error = query_error
        self.added = []
        self.rolled_back = False
        self.committed = False
        self._original = dict(row.profile_data) if row else None

    def query(self, model):
        if self.query_error:
            raise self.query_error
        return FakeQuery(self.row)

    def add(self, obj):
        self.added.append(obj)

    def commit(self):
        if self.commit_error:
            raise self.commit_error
        self.committed = True

    def rollback(self):
        self.rolled_back = True
        if self.row is not None and self._original is not None:
            self.row.profile_data = dict(self._original)

    def close(self):
        pass


class FakeProfileModel:
    # the query filter uses the class attribute: ProfileModel.user_id == user_id
    user_id = None
    profile_data = None

    def __init__(self, user_id=None, profile_data=None):
        self.user_id = user_id
        self.profile_data = profile_data


@pytest.fixture(autouse=True)
def fake_db(monkeypatch):
    holder = {"opts": {}}

    def factory():
        session = FakeSession(**holder["opts"])
        holder["session"] = session
        return session

    monkeypatch.setattr(db_conn, "SessionLocal", factory)
    monkeypatch.setattr(db_models, "UserProfile", FakeProfileModel)
    return holder


def test_a_normal_save_returns_true(fake_db):
    fake_db["opts"] = {"row": FakeRow("default", {"nickname": "old"})}
    manager = up.UserProfile()
    profile = manager.load()
    profile["nickname"] = "New"
    assert manager.save(profile) is True
    assert fake_db["session"].committed is True
    assert fake_db["session"].row.profile_data["nickname"] == "New"


def test_a_failed_commit_returns_false(fake_db):
    fake_db["opts"] = {"row": FakeRow("default", {"nickname": "old"}),
                       "commit_error": RuntimeError("db down")}
    manager = up.UserProfile()
    profile = manager.load()
    profile["nickname"] = "New"
    assert manager.save(profile) is False
    assert fake_db["session"].rolled_back is True
    assert fake_db["session"].row.profile_data["nickname"] == "old"


def test_a_profile_that_could_not_be_read_is_not_overwritten(fake_db):
    fake_db["opts"] = {"query_error": RuntimeError("db unreachable")}
    manager = up.UserProfile()
    profile = manager.load()
    assert profile["nickname"] == ""

    profile["nickname"] = "New"
    assert manager.save(profile) is False, "defaults must not replace a profile that could not be read"
    assert fake_db["session"].committed is False
    assert fake_db["session"].added == []


def test_update_field_reports_the_save(fake_db):
    fake_db["opts"] = {"row": FakeRow("default", {"nickname": "old"}),
                       "commit_error": RuntimeError("db down")}
    manager = up.UserProfile()
    assert manager.update_field("nickname", "New") is False


def test_the_route_reports_a_failed_profile_save(fake_db, monkeypatch):
    def refuse(self, profile, user_id="default"):
        return False

    monkeypatch.setattr(up.UserProfile, "save", refuse)
    response = asyncio.run(config_api.update_profile(nickname="New", personality=None))
    assert response.status_code == 500
    body = json.loads(response.body)
    assert body["status"] == "error"
    assert "could not be saved" in body["error"]


def test_the_route_reports_updated_after_a_real_save(fake_db):
    fake_db["opts"] = {"row": FakeRow("default", {"nickname": "old"})}
    response = asyncio.run(config_api.update_profile(nickname="New", personality=None))
    assert response["status"] == "updated"
    assert response["nickname"] == "New"
    assert fake_db["session"].row.profile_data["nickname"] == "New"
