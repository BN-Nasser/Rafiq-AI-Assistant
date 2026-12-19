"""The mail panel called two endpoints that did not exist.

app.js lists messages from GET /api/email/messages and opens one from
GET /api/email/messages/{id}. Neither route existed, so the inbox, sent,
important and blocked tabs answered 404 and the panel rendered the 404 body as
if it were a list. The routes now exist and map Gmail's data to the fields the
panel reads.
"""
import asyncio
import types

import pytest
from fastapi import HTTPException

import agents.email_agent.core as email_core
import api.routes.email as email_routes
from services.email.gmail_client import EmailService


class _Parsed:
    def __init__(self, mid, subject="Hello", unread=True, labels=None):
        self.message_id = mid
        self.thread_id = "t-" + mid
        self.sender_name = "Sara"
        self.sender_email = "sara@example.com"
        self.recipients = ["me@example.com"]
        self.subject = subject
        self.snippet = "the first line"
        self.labels = labels if labels is not None else (["UNREAD"] if unread else [])

    @property
    def sender_display(self):
        return f"{self.sender_name} <{self.sender_email}>"

    def date_str(self):
        return "2026-12-19 09:00"

    @property
    def body(self):
        return "the whole message"


class _Gmail:
    def __init__(self, ids, fail_on=()):
        self.ids = ids
        self.queries = []
        self.fail_on = set(fail_on)

    def search_messages_by_query(self, query, limit=10):
        self.queries.append((query, limit))
        return list(self.ids)

    def fetch_message(self, message_id):
        if message_id in self.fail_on:
            raise RuntimeError("Gmail said no")
        return {"id": message_id}


class _Parser:
    def parse(self, raw):
        return _Parsed(raw["id"])


def _service(monkeypatch, tmp_path, ids=("m1",), fail_on=(), blocked=()):
    svc = EmailService()
    svc.token_path = str(tmp_path / "token.json")
    (tmp_path / "token.json").write_text("{}", encoding="utf-8")

    class _Agent:
        def __init__(self):
            self.gmail = _Gmail(ids, fail_on=fail_on)
            self.parser = _Parser()

    svc.agent_class = _Agent
    monkeypatch.setattr(email_core, "db_list_blocked",
                        lambda: [{"email": b} for b in blocked])
    return svc


def test_the_inbox_query_and_the_fields_the_panel_reads(monkeypatch, tmp_path):
    svc = _service(monkeypatch, tmp_path, ids=("m1", "m2"))

    out = svc.list_messages("inbox", limit=25)

    assert out["folder"] == "inbox"
    assert out["count"] == 2
    first = out["messages"][0]
    assert first["id"] == "m1"
    assert first["from"] == "Sara <sara@example.com>"
    assert first["subject"] == "Hello"
    assert first["is_unread"] is True
    assert first["date"] == "2026-12-19 09:00"


def test_each_folder_maps_to_its_query(monkeypatch, tmp_path):
    svc = _service(monkeypatch, tmp_path)
    gmail = _Gmail(("m1",))
    svc.agent_class = lambda: types.SimpleNamespace(gmail=gmail, parser=_Parser())

    for folder, expected in (("inbox", "in:inbox"), ("sent", "in:sent"), ("important", "is:important")):
        svc.list_messages(folder)

    assert [q for q, _ in gmail.queries] == ["in:inbox", "in:sent", "is:important"]


def test_an_unknown_folder_is_refused(monkeypatch, tmp_path):
    svc = _service(monkeypatch, tmp_path)

    with pytest.raises(HTTPException) as err:
        svc.list_messages("archive")

    assert err.value.status_code == 400
    assert "archive" in err.value.detail


def test_blocked_with_no_blocked_senders_says_so(monkeypatch, tmp_path):
    svc = _service(monkeypatch, tmp_path, blocked=())

    out = svc.list_messages("blocked")

    assert out["messages"] == []
    assert "No blocked senders" in out["note"]


def test_blocked_builds_a_query_from_the_blocked_list(monkeypatch, tmp_path):
    svc = _service(monkeypatch, tmp_path, blocked=("spam@example.com", "nag@example.com"))

    out = svc.list_messages("blocked")

    assert "from:spam@example.com" in out["query"]
    assert "from:nag@example.com" in out["query"]


def test_not_connected_is_an_error_not_an_empty_inbox(monkeypatch, tmp_path):
    svc = EmailService()
    svc.token_path = str(tmp_path / "missing.json")

    with pytest.raises(HTTPException) as err:
        svc.list_messages("inbox")

    assert err.value.status_code == 400


def test_one_message_returns_its_body(monkeypatch, tmp_path):
    svc = _service(monkeypatch, tmp_path)

    msg = svc.get_message("m1")

    assert msg["body"] == "the whole message"
    assert msg["recipients"] == ["me@example.com"]


def test_a_message_gmail_refuses_is_none(monkeypatch, tmp_path):
    svc = _service(monkeypatch, tmp_path, fail_on=("m1",))

    assert svc.get_message("m1") is None


def test_the_routes_answer_with_what_the_panel_expects(monkeypatch, tmp_path):
    svc = _service(monkeypatch, tmp_path)
    monkeypatch.setattr(email_routes, "email_svc", svc)

    listed = asyncio.run(email_routes.api_email_messages(folder="inbox"))
    assert listed["count"] == 1

    one = asyncio.run(email_routes.api_email_message("m1"))
    assert one["id"] == "m1"

    monkeypatch.setattr(svc, "get_message", lambda mid: None)
    missing = asyncio.run(email_routes.api_email_message("nope"))
    assert missing.status_code == 404
