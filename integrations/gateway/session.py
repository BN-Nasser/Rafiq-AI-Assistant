"""
session.py — Session Management for Rafiq Gateway.
Manages isolated sessions per user/channel combination.
Inspired by OpenClaw's multi-agent session routing.
"""
import time
import logging
from dataclasses import dataclass, field
from typing import Dict, Optional, List
from enum import Enum

logger = logging.getLogger(__name__)


class SessionTrust(str, Enum):
    """Trust levels for sessions — controls what tools/agents are available."""
    BLOCKED = "blocked"
    PENDING = "pending"       # Awaiting DM pairing approval
    RESTRICTED = "restricted" # Limited tools only
    STANDARD = "standard"     # Normal user (owner)
    TRUSTED = "trusted"       # Full access (owner with elevated privileges)


@dataclass
class Session:
    """Represents an active conversation session."""
    id: str
    channel: str
    sender_id: str
    trust: SessionTrust = SessionTrust.STANDARD
    created_at: float = field(default_factory=time.time)
    last_active: float = field(default_factory=time.time)
    message_count: int = 0
    context: Dict = field(default_factory=dict)

    @property
    def is_expired(self) -> bool:
        return (time.time() - self.last_active) > 3600  # 1 hour timeout

    def touch(self):
        self.last_active = time.time()
        self.message_count += 1


class SessionManager:
    """
    Manages all active sessions across all channels.
    Session key = "{channel}:{sender_id}"
    """

    def __init__(self, owner_ids: Optional[Dict[str, List[str]]] = None):
        self._sessions: Dict[str, Session] = {}
        self._owner_ids = owner_ids or {}
        self._session_timeout = 3600  # 1 hour

    def _make_key(self, channel: str, sender_id: str) -> str:
        return f"{channel}:{sender_id}"

    def get_or_create(self, channel: str, sender_id: str) -> Session:
        """Get existing session or create a new one."""
        key = self._make_key(channel, sender_id)

        if key in self._sessions:
            session = self._sessions[key]
            if session.is_expired:
                logger.info(f"[Session] Expired session for {key}, creating new one")
                del self._sessions[key]
            else:
                session.touch()
                return session

        trust = self._determine_trust(channel, sender_id)
        session = Session(
            id=key,
            channel=channel,
            sender_id=sender_id,
            trust=trust,
        )
        self._sessions[key] = session
        logger.info(f"[Session] Created new session: {key} (trust={trust.value})")
        return session

    def _determine_trust(self, channel: str, sender_id: str) -> SessionTrust:
        """Determine trust level based on owner configuration."""
        channel_owners = self._owner_ids.get(channel, [])
        all_owners = self._owner_ids.get("*", [])

        if sender_id in channel_owners or sender_id in all_owners:
            return SessionTrust.STANDARD

        if not channel_owners and not all_owners:
            return SessionTrust.STANDARD

        return SessionTrust.PENDING

    def get(self, channel: str, sender_id: str) -> Optional[Session]:
        key = self._make_key(channel, sender_id)
        session = self._sessions.get(key)
        if session and session.is_expired:
            del self._sessions[key]
            return None
        return session

    def approve(self, channel: str, sender_id: str) -> bool:
        """Approve a pending session (DM pairing)."""
        session = self.get(channel, sender_id)
        if session and session.trust == SessionTrust.PENDING:
            session.trust = SessionTrust.STANDARD
            logger.info(f"[Session] Approved: {session.id}")
            return True
        return False

    def block(self, channel: str, sender_id: str):
        """Block a user from this channel."""
        key = self._make_key(channel, sender_id)
        if key in self._sessions:
            self._sessions[key].trust = SessionTrust.BLOCKED
        else:
            self._sessions[key] = Session(
                id=key, channel=channel, sender_id=sender_id,
                trust=SessionTrust.BLOCKED,
            )

    def cleanup_expired(self) -> int:
        """Remove expired sessions. Returns count of removed sessions."""
        expired = [k for k, s in self._sessions.items() if s.is_expired]
        for k in expired:
            del self._sessions[k]
        if expired:
            logger.info(f"[Session] Cleaned up {len(expired)} expired sessions")
        return len(expired)

    def active_count(self) -> int:
        return sum(1 for s in self._sessions.values() if not s.is_expired)

    def list_active(self) -> List[Session]:
        return [s for s in self._sessions.values() if not s.is_expired]
