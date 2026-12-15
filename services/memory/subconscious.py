import logging
import os
from datetime import datetime, timedelta
from pathlib import Path
from sqlalchemy.orm import Session
from database.connection import SessionLocal
from database.models import Message, Conversation
from services.memory.token_juice import token_juice
from anthropic import Anthropic

logger = logging.getLogger("Rafiq.Subconscious")


def _error_summary(exc: Exception) -> str:
    """A log-safe description of a failure.

    The conversation text must never reach the log, and a provider error can
    quote the request back at you (a validation error includes the offending
    value), so only the exception type and an HTTP status are recorded.
    """
    status = getattr(exc, "status_code", None)
    name = type(exc).__name__
    return f"{name} (status {status})" if status else name

class SubconsciousEngine:
    def __init__(self):
        self.client = Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
        self.db = SessionLocal()
        self.reflections_dir = Path("data/reflections")
        self.reflections_dir.mkdir(parents=True, exist_ok=True)

    def run_cycle(self):
        self._analyze_recent_conversations()

    def _analyze_recent_conversations(self):
        hour_ago = datetime.now() - timedelta(hours=1)
        recent = self.db.query(Message).filter(Message.created_at >= hour_ago).all()
        if not recent: return

        combined = "\n".join([f"{m.role}: {m.content}" for m in recent])
        if len(combined) > 5000:
            combined = token_juice.squeeze(combined, context="Analyzing last hour")

        prompt = f"Analyze these recent conversations and extract key topics, pending tasks, and user preferences in JSON format:\n\n{combined}"
        try:
            response = self.client.messages.create(
                model="claude-3-haiku-20240307",
                max_tokens=1000,
                messages=[{"role": "user", "content": prompt}]
            )
            self._save_reflection(response.content[0].text)
        except Exception as e:
            # Log that the cycle failed, never what it was about.
            logger.warning("Reflection cycle failed: %s", _error_summary(e))

    def generate_morning_digest(self, user_id: str) -> str:
        yesterday = datetime.now() - timedelta(hours=24)
        messages = self.db.query(Message).filter(Message.created_at >= yesterday).all()
        if not messages: return "No activity yesterday."

        content = token_juice.squeeze("\n".join([m.content for m in messages]), context="Morning digest")
        prompt = f"Create a friendly and concise morning digest for the user based on yesterday's activity:\n\n{content}"
        
        try:
            response = self.client.messages.create(
                model="claude-3-haiku-20240307",
                max_tokens=800,
                messages=[{"role": "user", "content": prompt}]
            )
            return response.content[0].text
        except Exception as e:
            logger.warning("Morning digest failed: %s", _error_summary(e))
            return "Failed to generate digest."

    def _save_reflection(self, reflection: str):
        filename = datetime.now().strftime("%Y%m%d_%H%M") + ".md"
        (self.reflections_dir / filename).write_text(reflection, encoding="utf-8")

subconscious_engine = SubconsciousEngine()
