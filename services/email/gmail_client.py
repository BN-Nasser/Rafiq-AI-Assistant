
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
