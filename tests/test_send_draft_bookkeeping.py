"""A sent reply whose bookkeeping failed was reported as a failed send.

send_approved_draft wrapped the send and the database and memory writes in one
try. If the send worked and the bookkeeping after it raised, the draft went
back to "pending" and the caller was told the send failed, so the reply could
be sent a second time from the queue.
"""
import pytest

import agents.email_agent.core as email_core


DRAFT = {
    "draft_id": "d1",
    "draft_body": "Thanks, that works for me.",
    "recipient": "someone@example.com",
    "subject": "Re: Friday",
    "thread_id": "t1",
    "message_id": "m1",
}


class _Gmail:
    def __init__(self, raises=None):
        self.calls = []
        self._raises = raises

    def send_reply(self, **kwargs):
        self.calls.append(kwargs)
        if self._raises:
            raise self._raises
        return {"id": "sent-1"}


class _Memory:
    def __init__(self, raises=None):
        self.calls = []
        self._raises = raises

    def store_interaction(self, **kwargs):
        self.calls.append(kwargs)
        if self._raises:
            raise self._raises


def _agent(monkeypatch, gmail_raises=None, memory_raises=None, status_raises=None,
           record_raises=None, draft="default"):
    agent = object.__new__(email_core.EmailAgent)
    agent.gmail = _Gmail(raises=gmail_raises)
    agent.memory = _Memory(raises=memory_raises)

    statuses = []
    recorded = []

    stored = dict(DRAFT) if draft == "default" else draft
    monkeypatch.setattr(email_core, "db_get_draft", lambda draft_id: stored)
    monkeypatch.setattr(email_core, "db_update_draft_body", lambda *a, **k: None)

    def _status(draft_id, status):
        if status_raises:
            raise status_raises
        statuses.append(status)

    def _record(*args, **kwargs):
        if record_raises:
            raise record_raises
        recorded.append(args)

    monkeypatch.setattr(email_core, "db_update_draft_status", _status)
    monkeypatch.setattr(email_core, "db_record_sent", _record)
    return agent, statuses, recorded


def test_a_clean_send_marks_the_draft_sent(monkeypatch):
    agent, statuses, recorded = _agent(monkeypatch)

    assert agent.send_approved_draft("d1") is True
    assert statuses == ["sent"]
    assert recorded
    assert agent.memory.calls


def test_a_failed_send_puts_the_draft_back(monkeypatch):
    agent, statuses, recorded = _agent(monkeypatch, gmail_raises=RuntimeError("quota exceeded"))

    assert agent.send_approved_draft("d1") is False
    assert statuses == ["pending"]
    assert recorded == []


def test_a_status_write_failure_does_not_report_the_send_as_failed(monkeypatch):
    agent, statuses, recorded = _agent(monkeypatch, status_raises=RuntimeError("database is locked"))

    # The email went out; saying otherwise would queue it for a second send.
    assert agent.send_approved_draft("d1") is True
    assert len(agent.gmail.calls) == 1


def test_a_sent_record_failure_does_not_report_the_send_as_failed(monkeypatch):
    agent, statuses, _ = _agent(monkeypatch, record_raises=RuntimeError("disk full"))

    assert agent.send_approved_draft("d1") is True
    assert statuses == ["sent"]


def test_a_memory_failure_does_not_report_the_send_as_failed(monkeypatch):
    agent, statuses, _ = _agent(monkeypatch, memory_raises=RuntimeError("chroma is down"))

    assert agent.send_approved_draft("d1") is True
    assert statuses == ["sent"]
    assert len(agent.gmail.calls) == 1


def test_a_draft_already_recorded_as_sent_is_not_sent_again(monkeypatch):
    """The narrow case the stored status can settle.

    A double click, a retry after a slow response, or a second open tab all
    reach this with the draft already marked sent. Nothing here claims that a
    status check covers two approvals racing on a pending draft, a status write
    that failed after a send, or an uncertain provider result.
    """
    draft = dict(DRAFT)
    draft["status"] = "sent"
    agent, statuses, _ = _agent(monkeypatch, draft=draft)

    assert agent.send_approved_draft("d1") is False
    assert agent.gmail.calls == []
    assert statuses == []


def test_a_pending_draft_is_still_sent(monkeypatch):
    draft = dict(DRAFT)
    draft["status"] = "pending"
    agent, statuses, _ = _agent(monkeypatch, draft=draft)

    assert agent.send_approved_draft("d1") is True
    assert len(agent.gmail.calls) == 1
    assert statuses == ["sent"]


def test_a_missing_draft_is_not_a_send(monkeypatch):
    agent, statuses, _ = _agent(monkeypatch, draft=None)

    assert agent.send_approved_draft("missing") is False
    assert agent.gmail.calls == []
