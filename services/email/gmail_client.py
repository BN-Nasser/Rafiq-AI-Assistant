
import logging
from pathlib import Path
from typing import List, Dict, Any, Optional
from fastapi import HTTPException

logger = logging.getLogger(__name__)

class EmailService:
    def __init__(self):
        try:
            from agents.email_agent.agent import EmailAgent, TOKEN_PATH
            self.agent_class = EmailAgent
            self.token_path = TOKEN_PATH
        except ImportError:
            self.agent_class = None
            self.token_path = None

    def is_connected(self) -> bool:
        if not self.token_path: return False
        return Path(self.token_path).exists()

    def ensure_connected(self):
        if not self.is_connected():
            raise HTTPException(
                status_code=400,
                detail="Email is not connected yet. Run Google Login from Integrations.",
            )

    def get_today_emails(self, limit: int = 10):
        self.ensure_connected()
        agent = self.agent_class()
        emails = agent.get_daily_emails_today(limit=limit)
        unread_count = sum(1 for e in emails if e.get("is_unread"))
        return {"connected": True, "emails": emails, "unread_count": unread_count}

    def get_pending_drafts(self):
        from agents.email_agent.agent import db_get_pending_drafts
        return {"drafts": db_get_pending_drafts()}

    def send_draft(self, draft_id: str, edited_body: str = None):
        agent = self.agent_class()
        return agent.send_approved_draft(draft_id=draft_id, edited_body=edited_body)

    # Folders the mail panel offers, and the Gmail query behind each.
    FOLDER_QUERIES = {
        "inbox": "in:inbox",
        "sent": "in:sent",
        "important": "is:important",
    }

    @staticmethod
    def _blocked_query(extra: str = ""):
        """A Gmail query for mail from blocked senders, or None when there are none."""
        from agents.email_agent.core import db_list_blocked

        senders = [b["email"] for b in db_list_blocked() if b.get("email")][:20]
        if not senders:
            return None
        joined = " OR ".join(f"from:{addr}" for addr in senders)
        return f"({joined}) {extra}".strip()

    @staticmethod
    def _summary(parsed) -> dict:
        """The fields the mail list renders, and nothing it has to guess at."""
        return {
            "id": parsed.message_id,
            "message_id": parsed.message_id,
            "thread_id": parsed.thread_id,
            "from": parsed.sender_display,
            "sender": parsed.sender_email,
            "subject": parsed.subject,
            "snippet": parsed.snippet,
            "date": parsed.date_str(),
            "is_unread": "UNREAD" in (parsed.labels or []),
        }

    def list_messages(self, folder: str = "inbox", q: str = "", limit: int = 25):
        """Messages for one folder of the mail panel.

        Returns {"messages": [...], "folder", "query", "count"} and, when a
        folder has nothing to search, a note saying why instead of an empty
        list that reads as "no mail".
        """
        self.ensure_connected()
        agent = self.agent_class()
        folder = (folder or "inbox").lower()

        if folder == "blocked":
            query = self._blocked_query(q)
            if query is None:
                return {
                    "messages": [], "folder": folder, "count": 0, "query": "",
                    "note": "No blocked senders yet, so there is nothing to show here.",
                }
        else:
            base = self.FOLDER_QUERIES.get(folder)
            if base is None:
                raise HTTPException(
                    status_code=400,
                    detail=f"Unknown folder '{folder}'. Use inbox, sent, important or blocked.",
                )
            query = f"{base} {q}".strip()

        ids = agent.gmail.search_messages_by_query(query, limit=max(1, min(int(limit or 25), 100)))
        messages = []
        for message_id in ids:
            raw = agent.gmail.fetch_message(message_id)
            messages.append(self._summary(agent.parser.parse(raw)))
        return {"messages": messages, "folder": folder, "query": query, "count": len(messages)}

    def get_message(self, message_id: str):
        """One message with its body, or None when Gmail does not have it."""
        self.ensure_connected()
        agent = self.agent_class()
        try:
            raw = agent.gmail.fetch_message(message_id)
        except Exception:
            return None
        parsed = agent.parser.parse(raw)
        return {
            **self._summary(parsed),
            "body": parsed.body,
            "recipients": parsed.recipients,
            "labels": parsed.labels,
        }
