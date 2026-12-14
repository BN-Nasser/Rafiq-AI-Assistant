import asyncio
import threading

from api.routes import email as email_api


def _assert_worker():
    assert threading.current_thread() is not threading.main_thread(), "Gmail calls must not run on the event loop"


class _Svc:
    def get_today_emails(self, limit=10):
        _assert_worker()
        return {"connected": True, "emails": [], "unread_count": 0, "limit": limit}

    def get_pending_drafts(self):
        _assert_worker()
        return {"drafts": []}

    def send_draft(self, draft_id, edited_body=None):
        _assert_worker()
        return True


def test_today_runs_off_event_loop(monkeypatch):
    monkeypatch.setattr(email_api, "email_svc", _Svc())
    out = asyncio.run(email_api.api_email_today(5))
    assert out["limit"] == 5


def test_pending_drafts_runs_off_event_loop(monkeypatch):
    monkeypatch.setattr(email_api, "email_svc", _Svc())
    assert asyncio.run(email_api.api_email_pending_drafts()) == {"drafts": []}


def test_send_draft_runs_off_event_loop(monkeypatch):
    monkeypatch.setattr(email_api, "email_svc", _Svc())
    req = email_api.SendDraftRequest(edited_body="hi")
    assert asyncio.run(email_api.api_email_send_draft("d1", req)) == {"ok": True}
