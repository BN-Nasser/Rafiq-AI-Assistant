import logging

import agents.email_agent.core as core


class _BoomGmail:
    def send_reply(self, **kwargs):
        raise RuntimeError("SMTP 550 mailbox unavailable")


def test_failed_send_is_logged_and_draft_returns_to_pending(monkeypatch, caplog):
    monkeypatch.setattr(core, "db_get_draft", lambda draft_id: {
        "draft_id": draft_id,
        "recipient": "someone@example.com",
        "subject": "Hello",
        "draft_body": "Body",
        "thread_id": "t1",
        "message_id": "m1",
    })
    updates = []
    monkeypatch.setattr(core, "db_update_draft_status", lambda i, s: updates.append((i, s)))

    agent = core.EmailAgent.__new__(core.EmailAgent)
    agent.gmail = _BoomGmail()

    with caplog.at_level(logging.ERROR):
        ok = agent.send_approved_draft("draft-1")

    assert ok is False
    assert updates == [("draft-1", "pending")]
    assert any("send failed" in r.message.lower() or "send failed" in r.getMessage().lower()
               for r in caplog.records), caplog.text
