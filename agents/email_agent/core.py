"""
╔══════════════════════════════════════════════════════════════════════════════╗
║            RAFIQ — EMAIL AGENT  |  Agent 03 · Communication Layer          ║
║  Reads, understands, prioritizes, and drafts responses to every email —     ║
║  with full awareness of who sent it and why it matters.                     ║
╚══════════════════════════════════════════════════════════════════════════════╝

Single-file implementation.  Run with:
    streamlit run rafiq_email_agent.py

Required environment variables (create a .env file):
    OPENAI_API_KEY=         (optional)

Gmail setup:
    1. Google Cloud Console → create project → enable Gmail API
    2. APIs & Services → Credentials → Create OAuth 2.0 Client ID (Desktop)
    3. Download JSON → rename to credentials.json → place next to this file

Architecture (all in one file, clearly sectioned):
    ① CONFIG          — settings, constants, env loading
    ② DATABASE        — SQLite: processed messages, drafts, sent history
    ③ GMAIL CLIENT    — OAuth 2.0 auth + fetch / send / label operations
    ④ EMAIL PARSER    — MIME → clean ParsedEmail dataclass
    ⑤ MEMORY CLIENT   — ChromaDB sender profiles + interaction history
    ⑥ CLASSIFIER      — LLM JSON classification (urgency, category, action)
    ⑦ SUMMARIZER      — LLM 3-sentence thread summaries
    ⑧ DRAFTER         — LLM context-aware reply generation
    ⑨ EMAIL AGENT     — Orchestrator: fetch → classify → summarize → draft
    ⑩ STREAMLIT UI    — Inbox list, draft approval, history, memory search
"""

# ──────────────────────────────────────────────────────────────────────────────
#  STDLIB
# ──────────────────────────────────────────────────────────────────────────────
import base64
import json
import logging
import os
import re
import sqlite3
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import parsedate_to_datetime
from typing import Optional

# ──────────────────────────────────────────────────────────────────────────────
# Optional deps (memory): allow email reading even if not installed.
try:
    import chromadb  # type: ignore
    from chromadb.config import Settings as ChromaSettings  # type: ignore
except Exception:  # pragma: no cover
    chromadb = None  # type: ignore
    ChromaSettings = None  # type: ignore

from bs4 import BeautifulSoup
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from pydantic import BaseModel, Field as PydanticField, field_validator
try:
    from sentence_transformers import SentenceTransformer  # type: ignore
except Exception:  # pragma: no cover
    SentenceTransformer = None  # type: ignore
from tenacity import (
    retry, retry_if_exception_type,
    stop_after_attempt, wait_exponential,
    before_sleep_log,
)

# dotenv — load .env if present (graceful if python-dotenv not installed)
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


# ══════════════════════════════════════════════════════════════════════════════
#  ①  CONFIG
# ══════════════════════════════════════════════════════════════════════════════

from config.settings import CHROMA_DB_PATH, GMAIL_CREDENTIALS
import os

# Use unified model_router for LLM calls
def llm_call(system: str, user: str, max_tokens: int = 512) -> str:
    """Call LLM via model_router. Returns normalized text response."""
    from utils.model_router import get_model_router
    from langchain_core.messages import SystemMessage, HumanMessage
    llm = get_model_router().get_llm_for_task("chat")
    messages = [SystemMessage(content=system), HumanMessage(content=user)]
    resp = llm.invoke(messages)
    content = resp.content if hasattr(resp, "content") else resp
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, dict):
                parts.append(item.get("text") or item.get("content") or json.dumps(item, ensure_ascii=False))
            else:
                parts.append(str(item))
        return "\n".join(parts).strip()
    if isinstance(content, dict):
        return str(content.get("text") or content.get("content") or content).strip()
    return str(content).strip()


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CREDENTIALS_PATH    = os.getenv("GMAIL_CREDENTIALS_PATH", GMAIL_CREDENTIALS)
TOKEN_PATH          = os.getenv("GMAIL_TOKEN_PATH", os.path.join(BASE_DIR, "../../data/gmail_token.json"))
GMAIL_USER_ID       = os.getenv("GMAIL_USER_ID", "me")
GMAIL_POLL_LABEL    = os.getenv("GMAIL_POLL_LABEL", "INBOX")
PROCESSED_LABEL     = os.getenv("GMAIL_PROCESSED_LABEL", "Rafiq/Processed")

EMAIL_FETCH_LIMIT   = int(os.getenv("EMAIL_FETCH_LIMIT", "50"))
MAX_THREAD_MSGS     = int(os.getenv("EMAIL_MAX_THREAD_MESSAGES", "10"))

CHROMA_PATH         = os.getenv("CHROMA_DB_PATH", CHROMA_DB_PATH)
CHROMA_COLLECTION   = os.getenv("CHROMA_COLLECTION_NAME", "rafiq_memory")
SQLITE_PATH         = os.getenv("SQLITE_DB_PATH", os.path.join(BASE_DIR, "../../data/state.db"))

GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.modify",
    "https://www.googleapis.com/auth/gmail.labels",
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/calendar.readonly",
    "https://www.googleapis.com/auth/calendar.events.readonly",
]

EMAIL_CATEGORIES = [
    "urgent", "action_required", "fyi",
    "newsletter", "spam", "meeting", "follow_up", "cold_email",
]

URGENCY_META = {
    1: ("🟢", "Low"),
    2: ("🔵", "Normal"),
    3: ("🟡", "Medium"),
    4: ("🟠", "High"),
    5: ("🔴", "Urgent"),
}

CATEGORY_COLOURS = {
    "urgent":          "#EF4444",
    "action_required": "#F97316",
    "fyi":             "#3B82F6",
    "meeting":         "#8B5CF6",
    "newsletter":      "#6B7280",
    "spam":            "#9CA3AF",
    "follow_up":       "#10B981",
    "cold_email":      "#F59E0B",
}


# ══════════════════════════════════════════════════════════════════════════════
#  ②  DATABASE  (SQLite — processed messages, drafts, sent history)
# ══════════════════════════════════════════════════════════════════════════════

_SCHEMA = """
CREATE TABLE IF NOT EXISTS processed_messages (
    message_id   TEXT PRIMARY KEY,
    thread_id    TEXT NOT NULL,
    subject      TEXT,
    sender       TEXT,
    category     TEXT,
    urgency      INTEGER,
    is_cold_email INTEGER DEFAULT 0,
    extracted_tasks TEXT,
    processed_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS draft_replies (
    id           TEXT PRIMARY KEY,
    message_id   TEXT NOT NULL,
    thread_id    TEXT NOT NULL,
    subject      TEXT,
    recipient    TEXT,
    draft_body   TEXT NOT NULL,
    status       TEXT NOT NULL DEFAULT 'pending',
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sent_history (
    id           TEXT PRIMARY KEY,
    message_id   TEXT NOT NULL,
    thread_id    TEXT NOT NULL,
    recipient    TEXT NOT NULL,
    subject      TEXT,
    sent_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS blocked_senders (
    email        TEXT PRIMARY KEY,
    reason       TEXT,
    blocked_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ai_rules (
    id           TEXT PRIMARY KEY,
    name         TEXT NOT NULL,
    instruction  TEXT NOT NULL,
    action       TEXT NOT NULL DEFAULT 'label',
    target       TEXT DEFAULT '',
    enabled      INTEGER DEFAULT 1,
    created_at   TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_draft_status ON draft_replies(status);
CREATE INDEX IF NOT EXISTS idx_sent_rcpt    ON sent_history(recipient);
CREATE INDEX IF NOT EXISTS idx_blocked      ON blocked_senders(email);
"""


_SCHEMA_READY = False


@contextmanager
def _db():
    """WAL-mode SQLite connection with auto-commit / rollback.

    Lazily applies the schema on first use so read-only calls (e.g.
    db_get_pending_drafts) work on a brand-new install before the agent
    ever ran db_init().
    """
    global _SCHEMA_READY
    db_dir = os.path.dirname(os.path.abspath(SQLITE_PATH))
    os.makedirs(db_dir, exist_ok=True)
    con = sqlite3.connect(SQLITE_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA foreign_keys=ON")
    try:
        if not _SCHEMA_READY:
            con.executescript(_SCHEMA)
            _SCHEMA_READY = True
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def db_init() -> None:
    with _db() as con:
        con.executescript(_SCHEMA)


def db_is_processed(message_id: str) -> bool:
    with _db() as con:
        return con.execute(
            "SELECT 1 FROM processed_messages WHERE message_id=?", (message_id,)
        ).fetchone() is not None


def db_mark_processed(
    message_id: str, thread_id: str,
    subject: str, sender: str, category: str, urgency: int,
) -> None:
    with _db() as con:
        con.execute(
            """INSERT OR IGNORE INTO processed_messages
               (message_id,thread_id,subject,sender,category,urgency,processed_at)
               VALUES(?,?,?,?,?,?,?)""",
            (message_id, thread_id, subject, sender, category, urgency, _now()),
        )


def db_save_draft(
    message_id: str, thread_id: str,
    subject: str, recipient: str, draft_body: str,
) -> str:
    draft_id = str(uuid.uuid4())
    ts = _now()
    with _db() as con:
        con.execute(
            """INSERT INTO draft_replies
               (id,message_id,thread_id,subject,recipient,draft_body,status,created_at,updated_at)
               VALUES(?,?,?,?,?,?,'pending',?,?)""",
            (draft_id, message_id, thread_id, subject, recipient, draft_body, ts, ts),
        )
    return draft_id


def db_get_pending_drafts() -> list[dict]:
    with _db() as con:
        rows = con.execute(
            """SELECT d.*, p.sender, p.urgency
               FROM draft_replies d
               JOIN processed_messages p ON d.message_id=p.message_id
               WHERE d.status='pending'
               ORDER BY d.created_at DESC"""
        ).fetchall()
    return [dict(r) for r in rows]


def db_get_draft(draft_id: str) -> Optional[dict]:
    with _db() as con:
        row = con.execute(
            "SELECT * FROM draft_replies WHERE id=?", (draft_id,)
        ).fetchone()
    return dict(row) if row else None


def db_update_draft_body(draft_id: str, body: str) -> None:
    with _db() as con:
        con.execute(
            "UPDATE draft_replies SET draft_body=?,updated_at=? WHERE id=?",
            (body, _now(), draft_id),
        )


def db_update_draft_status(draft_id: str, status: str) -> None:
    with _db() as con:
        con.execute(
            "UPDATE draft_replies SET status=?,updated_at=? WHERE id=?",
            (status, _now(), draft_id),
        )


def db_record_sent(
    message_id: str, thread_id: str, recipient: str, subject: str
) -> None:
    with _db() as con:
        con.execute(
            """INSERT INTO sent_history(id,message_id,thread_id,recipient,subject,sent_at)
               VALUES(?,?,?,?,?,?)""",
            (str(uuid.uuid4()), message_id, thread_id, recipient, subject, _now()),
        )


def db_sent_history(limit: int = 20) -> list[dict]:
    with _db() as con:
        rows = con.execute(
            "SELECT * FROM sent_history ORDER BY sent_at DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]


# ── Blocked Senders ──

def db_block_sender(email: str, reason: str = "") -> None:
    with _db() as con:
        con.execute(
            "INSERT OR REPLACE INTO blocked_senders(email,reason,blocked_at) VALUES(?,?,?)",
            (email.lower().strip(), reason, _now()),
        )

def db_unblock_sender(email: str) -> None:
    with _db() as con:
        con.execute("DELETE FROM blocked_senders WHERE email=?", (email.lower().strip(),))

def db_is_blocked(email: str) -> bool:
    with _db() as con:
        return con.execute(
            "SELECT 1 FROM blocked_senders WHERE email=?", (email.lower().strip(),)
        ).fetchone() is not None

def db_list_blocked() -> list[dict]:
    with _db() as con:
        rows = con.execute("SELECT * FROM blocked_senders ORDER BY blocked_at DESC").fetchall()
    return [dict(r) for r in rows]


# ── AI Rules ──

def db_add_rule(name: str, instruction: str, action: str = "label", target: str = "") -> str:
    rule_id = str(uuid.uuid4())
    with _db() as con:
        con.execute(
            "INSERT INTO ai_rules(id,name,instruction,action,target,enabled,created_at) VALUES(?,?,?,?,?,1,?)",
            (rule_id, name, instruction, action, target, _now()),
        )
    return rule_id

def db_list_rules() -> list[dict]:
    with _db() as con:
        rows = con.execute("SELECT * FROM ai_rules WHERE enabled=1 ORDER BY created_at").fetchall()
    return [dict(r) for r in rows]

def db_delete_rule(rule_id: str) -> None:
    with _db() as con:
        con.execute("DELETE FROM ai_rules WHERE id=?", (rule_id,))


# ══════════════════════════════════════════════════════════════════════════════
#  ③  GMAIL CLIENT
# ══════════════════════════════════════════════════════════════════════════════

_gmail_retry = retry(
    retry=retry_if_exception_type(Exception),
    stop=stop_after_attempt(4),
    wait=wait_exponential(multiplier=1, min=1, max=30),
    before_sleep=before_sleep_log(logging.getLogger("tenacity"), logging.WARNING),
    reraise=True,
)

_llm_retry = retry(
    retry=retry_if_exception_type(Exception),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=2, min=2, max=30),
    before_sleep=before_sleep_log(logging.getLogger("tenacity"), logging.WARNING),
    reraise=True,
)


class GmailClient:
    """
    Authenticated Gmail API client.
    OAuth 2.0 lifecycle: load token → refresh if expired → browser consent if none.
    """

    def __init__(self) -> None:
        self._service = None
        self._processed_label_id: Optional[str] = None

    def authenticate(self) -> None:
        creds: Optional[Credentials] = None
        if os.path.exists(TOKEN_PATH):
            creds = Credentials.from_authorized_user_file(TOKEN_PATH, GMAIL_SCOPES)

        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                if not os.path.exists(CREDENTIALS_PATH):
                    raise FileNotFoundError(
                        f"credentials.json not found at '{CREDENTIALS_PATH}'.\n"
                        "Download it from Google Cloud Console → "
                        "APIs & Services → Credentials → OAuth 2.0 Client IDs."
                    )
                flow = InstalledAppFlow.from_client_secrets_file(
                    CREDENTIALS_PATH, GMAIL_SCOPES
                )
                creds = flow.run_local_server(port=0)
            with open(TOKEN_PATH, "w", encoding="utf-8") as fh:
                fh.write(creds.to_json())

        self._service = build("gmail", "v1", credentials=creds)

    @property
    def service(self):
        if self._service is None:
            self.authenticate()
        return self._service

    @_gmail_retry
    def fetch_unread_ids(self) -> list[str]:
        result = (
            self.service.users().messages()
            .list(
                userId=GMAIL_USER_ID,
                labelIds=[GMAIL_POLL_LABEL],
                q="is:unread",
                maxResults=EMAIL_FETCH_LIMIT,
            )
            .execute()
        )
        return [m["id"] for m in result.get("messages", [])]

    @_gmail_retry
    def search_messages_by_query(self, query: str, limit: int = 10) -> list[str]:
        result = (
            self.service.users().messages()
            .list(
                userId=GMAIL_USER_ID,
                q=query,
                maxResults=limit,
            )
            .execute()
        )
        return [m["id"] for m in result.get("messages", [])]

    @_gmail_retry
    def fetch_message(self, message_id: str) -> dict:
        return (
            self.service.users().messages()
            .get(userId=GMAIL_USER_ID, id=message_id, format="full")
            .execute()
        )

    @_gmail_retry
    def fetch_thread(self, thread_id: str) -> list[dict]:
        thread = (
            self.service.users().threads()
            .get(userId=GMAIL_USER_ID, id=thread_id, format="full")
            .execute()
        )
        return thread.get("messages", [])[-MAX_THREAD_MSGS:]

    @_gmail_retry
    def _ensure_label(self, name: str) -> str:
        result = (
            self.service.users().labels()
            .list(userId=GMAIL_USER_ID)
            .execute()
        )
        existing = {lb["name"]: lb["id"] for lb in result.get("labels", [])}
        if name in existing:
            return existing[name]
        created = (
            self.service.users().labels()
            .create(
                userId=GMAIL_USER_ID,
                body={"name": name,
                      "labelListVisibility": "labelShow",
                      "messageListVisibility": "show"},
            )
            .execute()
        )
        return created["id"]

    @_gmail_retry
    def _apply_label(self, message_id: str, label_id: str) -> None:
        self.service.users().messages().modify(
            userId=GMAIL_USER_ID, id=message_id,
            body={"addLabelIds": [label_id], "removeLabelIds": ["UNREAD"]},
        ).execute()

    def mark_processed(self, message_id: str) -> None:
        if self._processed_label_id is None:
            self._processed_label_id = self._ensure_label(PROCESSED_LABEL)
        self._apply_label(message_id, self._processed_label_id)

    def archive_message(self, message_id: str) -> None:
        """Removes the INBOX label, effectively archiving the email."""
        try:
            self.service.users().messages().modify(
                userId=GMAIL_USER_ID, id=message_id,
                body={'removeLabelIds': ['INBOX']}
            ).execute()
        except Exception as e:
            logging.error(f"Failed to archive {message_id}: {e}")

    @_gmail_retry
    def send_reply(
        self,
        to: str,
        subject: str,
        body: str,
        thread_id: str,
        in_reply_to: Optional[str] = None,
    ) -> dict:
        if not subject.startswith("Re:"):
            subject = f"Re: {subject}"

        msg = MIMEMultipart("alternative")
        msg["to"]      = to
        msg["subject"] = subject
        if in_reply_to:
            msg["In-Reply-To"] = in_reply_to
            msg["References"]  = in_reply_to
        msg.attach(MIMEText(body, "plain"))

        raw = base64.urlsafe_b64encode(msg.as_bytes()).decode("utf-8")
        return (
            self.service.users().messages()
            .send(
                userId=GMAIL_USER_ID,
                body={"raw": raw, "threadId": thread_id},
            )
            .execute()
        )


# ══════════════════════════════════════════════════════════════════════════════
#  ④  EMAIL PARSER  (MIME → ParsedEmail)
# ══════════════════════════════════════════════════════════════════════════════

@dataclass
class ParsedEmail:
    message_id:     str
    thread_id:      str
    rfc_message_id: Optional[str]
    sender_name:    str
    sender_email:   str
    recipients:     list[str]
    subject:        str
    date:           Optional[datetime]
    body:           str                 # cleaned plain text, max 4 000 chars
    snippet:        str
    labels:         list[str] = field(default_factory=list)

    @property
    def sender_display(self) -> str:
        return (
            f"{self.sender_name} <{self.sender_email}>"
            if self.sender_name
            else self.sender_email
        )

    @property
    def date_str(self) -> str:
        return self.date.isoformat() if self.date else ""


class EmailParser:
    """MIME walk → ParsedEmail. Prefers text/plain over text/html."""

    _BODY_LIMIT = 4_000

    def parse(self, raw: dict) -> ParsedEmail:
        payload = raw.get("payload", {})
        headers = {h["name"]: h["value"] for h in payload.get("headers", [])}

        sender_name, sender_email = self._parse_sender(headers.get("From", ""))
        body = self._clean_body(self._extract_body(payload))[: self._BODY_LIMIT]

        return ParsedEmail(
            message_id=raw["id"],
            thread_id=raw["threadId"],
            rfc_message_id=headers.get("Message-ID"),
            sender_name=sender_name,
            sender_email=sender_email,
            recipients=self._parse_recipients(headers.get("To", "")),
            subject=headers.get("Subject", "(No Subject)").strip(),
            date=self._parse_date(headers.get("Date", "")),
            body=body,
            snippet=raw.get("snippet", ""),
            labels=raw.get("labelIds", []),
        )

    def parse_thread(self, raws: list[dict]) -> list[ParsedEmail]:
        return [self.parse(r) for r in raws]

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _parse_sender(self, from_header: str) -> tuple[str, str]:
        m = re.match(r'^"?([^"<]*)"?\s*<([^>]+)>', from_header.strip())
        if m:
            return m.group(1).strip().strip('"'), m.group(2).strip().lower()
        return "", from_header.strip().lower()

    def _parse_recipients(self, to_header: str) -> list[str]:
        if not to_header:
            return []
        addrs = []
        for part in to_header.split(","):
            m = re.search(r"<([^>]+)>", part)
            addr = m.group(1) if m else part.strip()
            if "@" in addr:
                addrs.append(addr.strip().lower())
        return addrs

    def _parse_date(self, date_header: str) -> Optional[datetime]:
        if not date_header:
            return None
        try:
            return parsedate_to_datetime(date_header).astimezone(timezone.utc)
        except Exception:
            return None

    def _extract_body(self, payload: dict) -> str:
        mime = payload.get("mimeType", "")
        if mime in ("text/plain", "text/html"):
            data = payload.get("body", {}).get("data", "")
            text = self._b64decode(data) if data else ""
            return text if mime == "text/plain" else self._html_to_text(text)

        plain = html = ""
        for part in payload.get("parts", []):
            sub = part.get("mimeType", "")
            data = part.get("body", {}).get("data", "")
            if not data and sub.startswith("multipart/"):
                plain = plain or self._extract_body(part)
                continue
            decoded = self._b64decode(data) if data else ""
            if sub == "text/plain":
                plain = plain or decoded
            elif sub == "text/html":
                html = html or self._html_to_text(decoded)
        return plain or html

    def _b64decode(self, data: str) -> str:
        try:
            padded = data + "=" * (-len(data) % 4)
            return base64.urlsafe_b64decode(padded).decode("utf-8", errors="replace")
        except Exception:
            return ""

    def _html_to_text(self, html: str) -> str:
        try:
            soup = BeautifulSoup(html, "html.parser")
            for tag in soup(["script", "style", "head", "meta"]):
                tag.decompose()
            return re.sub(r"\n{3,}", "\n\n", soup.get_text("\n")).strip()
        except Exception:
            return re.sub(r"<[^>]+>", " ", html).strip()

    def _clean_body(self, body: str) -> str:
        lines, clean = body.splitlines(), []
        for line in lines:
            s = line.strip()
            if s in {"--", "—", "___", "---"}:
                break
            if s.startswith(">"):
                continue
            clean.append(line)
        return re.sub(r"\n{3,}", "\n\n", "\n".join(clean)).strip()


# ══════════════════════════════════════════════════════════════════════════════
#  ⑤  MEMORY CLIENT  (ChromaDB + sentence-transformers)
# ══════════════════════════════════════════════════════════════════════════════

_MT_PROFILE     = "sender_profile"
_MT_INTERACTION = "email_interaction"


class NullMemoryClient:
    """No-op memory implementation used when optional memory deps are missing."""

    def store_profile(self, *args, **kwargs) -> None:
        return None

    def get_profile(self, *args, **kwargs) -> Optional[dict]:
        return None

    def store_interaction(self, *args, **kwargs) -> None:
        return None

    def get_history(self, *args, **kwargs) -> list[dict]:
        return []

    def search(self, *args, **kwargs) -> list[dict]:
        return []

    def all_profiles(self) -> list[dict]:
        return []


class MemoryClient:
    """
    Persistent semantic memory backed by ChromaDB.
    Stores sender profiles and interaction history for personalized drafting.
    """

    _EMBED_MODEL = "paraphrase-multilingual-MiniLM-L12-v2"

    def __init__(self) -> None:
        self._collection = None
        self._embedder: Optional[SentenceTransformer] = None

    def _col(self):
        if chromadb is None:
            raise RuntimeError(
                "Email memory is disabled because 'chromadb' is not installed. "
                "Install chromadb or run without memory features."
            )
        if self._collection is None:
            from utils.chromadb_singleton import get_chroma_client
            client = get_chroma_client(CHROMA_PATH)
            self._collection = client.get_or_create_collection(
                name=CHROMA_COLLECTION,
                metadata={"hnsw:space": "cosine"},
            )
        return self._collection

    def _embed(self, text: str) -> list[float]:
        if SentenceTransformer is None:
            raise RuntimeError(
                "Email memory is disabled because 'sentence-transformers' is not installed."
            )
        if self._embedder is None:
            from utils.helpers import get_sentence_transformer
            self._embedder = get_sentence_transformer()
        return self._embedder.encode(text, normalize_embeddings=True).tolist()

    # ── Sender profiles ───────────────────────────────────────────────────────

    def store_profile(
        self,
        email: str,
        name: str = "",
        role: str = "",
        company: str = "",
        tone: str = "",
        notes: str = "",
    ) -> None:
        data = {
            "email": email.lower(), "name": name, "role": role,
            "company": company, "tone": tone, "notes": notes,
            "updated_at": _now(),
        }
        embed_text = (
            f"Sender {name} <{email}> | role: {role} | "
            f"company: {company} | tone: {tone} | notes: {notes}"
        )
        self._col().upsert(
            ids=[f"profile:{email.lower()}"],
            documents=[embed_text],
            embeddings=[self._embed(embed_text)],
            metadatas=[{
                "type": _MT_PROFILE,
                "email": email.lower(),
                "data": json.dumps(data),
            }],
        )

    def get_profile(self, email: str) -> Optional[dict]:
        try:
            r = self._col().get(
                ids=[f"profile:{email.lower()}"], include=["metadatas"]
            )
            if r["ids"]:
                return json.loads(r["metadatas"][0]["data"])
        except Exception:
            pass
        return None

    # ── Interaction log ───────────────────────────────────────────────────────

    def store_interaction(
        self,
        message_id: str,
        thread_id: str,
        sender_email: str,
        subject: str,
        summary: str,
        category: str,
        our_reply: str = "",
    ) -> None:
        data = {
            "message_id": message_id, "thread_id": thread_id,
            "sender_email": sender_email.lower(), "subject": subject,
            "summary": summary, "category": category,
            "our_reply": our_reply,
            "timestamp": _now(),
        }
        embed_text = (
            f"Email from {sender_email} about '{subject}'. "
            f"Summary: {summary}. Category: {category}. Reply: {our_reply}"
        )
        self._col().upsert(
            ids=[f"interaction:{message_id}"],
            documents=[embed_text],
            embeddings=[self._embed(embed_text)],
            metadatas=[{
                "type": _MT_INTERACTION,
                "sender_email": sender_email.lower(),
                "data": json.dumps(data),
            }],
        )

    def get_history(self, sender_email: str, limit: int = 5) -> list[dict]:
        try:
            r = self._col().get(
                where={"$and": [
                    {"type": {"$eq": _MT_INTERACTION}},
                    {"sender_email": {"$eq": sender_email.lower()}},
                ]},
                include=["metadatas"],
                limit=limit,
            )
            items = [json.loads(m["data"]) for m in r["metadatas"]]
            items.sort(key=lambda x: x.get("timestamp", ""), reverse=True)
            return items[:limit]
        except Exception:
            return []

    def search(self, query: str, limit: int = 8) -> list[dict]:
        """Semantic search across all stored records."""
        try:
            n = min(limit, self._col().count())
            if n == 0:
                return []
            r = self._col().query(
                query_embeddings=[self._embed(query)],
                n_results=n,
                include=["documents", "metadatas", "distances"],
            )
            results = []
            for i, meta in enumerate(r["metadatas"][0]):
                results.append({
                    "document": r["documents"][0][i],
                    "distance": round(r["distances"][0][i], 3),
                    "type": meta.get("type"),
                    "data": json.loads(meta.get("data", "{}")),
                })
            return results
        except Exception:
            return []

    def all_profiles(self) -> list[dict]:
        """Return all stored sender profiles."""
        try:
            r = self._col().get(
                where={"type": {"$eq": _MT_PROFILE}},
                include=["metadatas"],
            )
            return [json.loads(m["data"]) for m in r["metadatas"]]
        except Exception:
            return []


# ══════════════════════════════════════════════════════════════════════════════
#  ⑥  CLASSIFIER  (LLM → structured JSON, Pydantic-validated)
# ══════════════════════════════════════════════════════════════════════════════

class EmailClassification(BaseModel):
    urgency:        int  = PydanticField(ge=1, le=5)
    category:       str
    requires_reply: bool
    summary:        str
    action:         str
    sentiment:      str
    is_cold_email:  bool = False
    extracted_tasks: list[str] = PydanticField(default_factory=list)

    @field_validator("urgency", mode="before")
    @classmethod
    def _coerce_urgency(cls, v) -> int:
        return int(v)

    @field_validator("category")
    @classmethod
    def _normalise_category(cls, v: str) -> str:
        v = v.lower().replace(" ", "_").replace("-", "_")
        aliases = {
            "important": "urgent",
            "informational": "fyi", "info": "fyi",
            "junk": "spam", "promotional": "newsletter",
            "marketing": "newsletter", "scheduling": "meeting",
            "calendar": "meeting", "cold": "cold_email",
            "sales_pitch": "cold_email", "outreach": "cold_email",
        }
        return aliases.get(v, v) if v not in EMAIL_CATEGORIES else v

    @field_validator("sentiment")
    @classmethod
    def _normalise_sentiment(cls, v: str) -> str:
        v = v.lower()
        return v if v in {"positive", "neutral", "negative"} else "neutral"

    @field_validator("extracted_tasks", mode="before")
    @classmethod
    def _coerce_tasks(cls, v):
        if isinstance(v, list):
            return [str(t) for t in v]
        if isinstance(v, str):
            return [v] if v else []
        return []


_CLS_SYSTEM = """You are an expert email triage assistant (Inbox Zero style).
Return ONLY valid JSON — no preamble, no markdown fences.

## Classification Rules

Urgency scale:
  5 = Respond within 1 hour (critical deadline, emergency)
  4 = Respond today (time-sensitive request)
  3 = Respond in 2-3 days (normal business)
  2 = Respond when convenient (low priority)
  1 = No reply needed (FYI, newsletter, spam)

Categories: urgent | action_required | fyi | newsletter | spam | meeting | follow_up | cold_email

## Cold Email Detection (IMPORTANT)
Set is_cold_email=true if ANY of these are true:
  - Unsolicited pitch from someone you've never interacted with
  - Contains phrases like "I wanted to reach out", "quick call", "demo", "pricing"
  - Marketing/sales outreach from unknown companies
  - Mass-sent promotional content disguised as personal email
  - Recruiter spam or partnership proposals from strangers

## Task Extraction
Extract specific actionable items as a list. Examples:
  - "Reply to John about project deadline by Friday"
  - "Review attached proposal"
  - "RSVP to meeting on May 15"
  - "Submit assignment by May 10"
If no tasks, return empty list.

## JSON Output Schema:
{
  "urgency": <1-5>,
  "category": "<category>",
  "requires_reply": <true|false>,
  "summary": "<2-3 sentences: what is this about / what was decided / what is next>",
  "action": "<specific action needed or 'None'>",
  "sentiment": "<positive|neutral|negative>",
  "is_cold_email": <true|false>,
  "extracted_tasks": ["<task1>", "<task2>"]
}"""


class EmailClassifier:
    def __init__(self) -> None:
        pass

    @_llm_retry
    def classify(self, email: ParsedEmail) -> EmailClassification:
        prompt = (
            f"FROM: {email.sender_display}\n"
            f"SUBJECT: {email.subject}\n"
            f"DATE: {email.date_str}\n"
            f"BODY:\n{email.body[:2000]}"
        )
        try:
            raw = llm_call(_CLS_SYSTEM, prompt, max_tokens=512)
            return self._parse(raw, email)
        except Exception as e:
            logging.warning(f"[Classifier] LLM call failed: {e}")
            return self._fallback(email)

    def _parse(self, raw: str, email: ParsedEmail) -> EmailClassification:
        try:
            text = raw.strip()
            # Strip markdown fences if present
            if text.startswith("```"):
                lines = text.splitlines()
                text = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])
            # Try to extract JSON from text
            json_match = re.search(r'\{[^{}]*\}', text, re.DOTALL)
            if json_match:
                text = json_match.group(0)
            return EmailClassification(**json.loads(text))
        except Exception:
            return self._fallback(email)

    @staticmethod
    def _fallback(email: ParsedEmail) -> EmailClassification:
        return EmailClassification(
            urgency=2, category="fyi", requires_reply=False,
            summary=email.snippet or "Unable to classify.",
            action="None", sentiment="neutral",
        )


# ══════════════════════════════════════════════════════════════════════════════
#  ⑦  SUMMARIZER  (LLM → 3-sentence thread / single-email brief)
# ══════════════════════════════════════════════════════════════════════════════

_SUM_SYSTEM = """You are a professional email assistant.
Summarise in exactly 3 sentences:
  1. What is this about?
  2. What has been decided / shared / resolved?
  3. What is outstanding or expected next?
Write in third person. Be specific about names, dates, numbers."""


class EmailSummarizer:
    def __init__(self) -> None:
        pass

    @_llm_retry
    def summarize(self, emails: list[ParsedEmail]) -> str:
        if not emails:
            return "Empty thread."
        if len(emails) == 1:
            prompt = (
                f"Summarise in exactly 3 sentences:\n\n"
                f"FROM: {emails[0].sender_display}\n"
                f"SUBJECT: {emails[0].subject}\n"
                f"BODY:\n{emails[0].body[:2000]}"
            )
        else:
            thread = "\n\n".join(
                f"--- Message {i+1} ---\nFrom: {m.sender_display}\n"
                f"Subject: {m.subject}\n{m.body[:800]}"
                for i, m in enumerate(emails)
            )
            prompt = f"Summarise this thread in exactly 3 sentences:\n\n{thread}"
        try:
            return llm_call(_SUM_SYSTEM, prompt, max_tokens=200)
        except Exception:
            return emails[-1].snippet or "Could not generate summary."


# ══════════════════════════════════════════════════════════════════════════════
#  ⑧  DRAFTER  (LLM + memory context → personalised reply)
# ══════════════════════════════════════════════════════════════════════════════

_DFT_SYSTEM = """You are a high-level executive assistant drafting professional email replies.
Your goal is to provide polished, context-aware, and concise communication that reflects intelligence and efficiency.

## Core Rules:
- **Output ONLY the email body text.** No subject line, no preamble.
- **Greeting:** Use the recipient's first name if available (e.g., "Hi Sarah,").
- **Tone:** Maintain a professional, executive-level tone. Avoid generic filler.
- **Structure:** Use short paragraphs and bullet points if explaining complex items.
- **Banned Phrases:** Never use "I hope this finds you well" or "As per my previous email".
- **Signature:** End with a natural, professional sign-off (e.g., "Best regards,", "Best,"). Do NOT use [Your Name] placeholders.
- **Intelligence:** Reference provided context (Memory/KB) subtly to show continuity.
- **Conciseness:** Value the reader's time. Keep it under 150 words unless detail is strictly necessary."""


@dataclass
class DraftResult:
    body:        str
    tone:        str
    had_context: bool


class ReplyDrafter:
    def __init__(self, memory: MemoryClient) -> None:
        self._memory = memory

    @_llm_retry
    def draft(
        self,
        email: ParsedEmail,
        thread_summary: str,
        cls: EmailClassification,
    ) -> DraftResult:
        profile = self._memory.get_profile(email.sender_email)
        history = self._memory.get_history(email.sender_email, limit=3)
        # Search Knowledge Base for relevant info to include in the draft
        search_query = f"{email.subject} {cls.category} {cls.action}"
        kb_docs = self._memory.search(search_query, limit=2)
        
        had_context = profile is not None or bool(history) or bool(kb_docs)

        tone = self._pick_tone(profile, cls)
        prompt = self._build_prompt(email, thread_summary, cls, profile, history, kb_docs, tone)

        try:
            body = llm_call(_DFT_SYSTEM, prompt, max_tokens=1024)
            return DraftResult(body=body, tone=tone, had_context=had_context)
        except Exception:
            return DraftResult(body=self._fallback(email),
                               tone="professional", had_context=False)

    def _pick_tone(self, profile: Optional[dict], cls: EmailClassification) -> str:
        if profile and profile.get("tone"):
            return profile["tone"]
        if cls.urgency >= 4:    return "direct and professional"
        if cls.sentiment == "negative": return "empathetic and professional"
        if cls.category == "meeting":   return "friendly and professional"
        return "professional"

    def _build_prompt(
        self, email: ParsedEmail, thread_summary: str,
        cls: EmailClassification, profile: Optional[dict],
        history: list[dict], kb_docs: list[dict], tone: str,
    ) -> str:
        lines: list[str] = []

        if profile:
            lines += [
                "SENDER PROFILE (from memory):",
                f"  Name:    {profile.get('name', '')}",
                f"  Role:    {profile.get('role', '')}",
                f"  Company: {profile.get('company', '')}",
                f"  Tone:    {profile.get('tone', 'professional')}",
                f"  Notes:   {profile.get('notes', 'None')}", "",
            ]
        else:
            lines += [f"SENDER: {email.sender_display} (first interaction)", ""]

        if history:
            lines.append("RECENT INTERACTIONS:")
            for h in history:
                ts = h.get("timestamp", "")[:10]
                lines.append(f"  [{ts}] {h.get('subject','')} — {h.get('summary','')[:100]}")
            lines.append("")

        if kb_docs:
            lines.append("INTERNAL KNOWLEDGE BASE (Use this to answer questions):")
            for doc in kb_docs:
                lines.append(f"  - {doc.get('title', 'Info')}: {doc.get('content', '')}")
            lines.append("")

        lines += [
            "EMAIL TO REPLY TO:",
            f"  From:    {email.sender_display}",
            f"  Subject: {email.subject}",
            f"  Date:    {email.date_str}",
            "  Body:", email.body[:2000], "",
        ]

        if thread_summary:
            lines += [f"THREAD CONTEXT:\n{thread_summary}", ""]

        lines += [
            "CLASSIFICATION:",
            f"  Category: {cls.category}  Urgency: {cls.urgency}/5",
            f"  Action:   {cls.action}   Sentiment: {cls.sentiment}", "",
            f"Write a {tone} reply. Address: {cls.action}. ≤150 words unless more detail is needed.",
        ]
        return "\n".join(lines)

    @staticmethod
    def _fallback(email: ParsedEmail) -> str:
        first = email.sender_name.split()[0] if email.sender_name else ""
        greeting = f"Hi {first}," if first else "Hello,"
        return (
            f"{greeting}\n\nThank you for your email regarding '{email.subject}'.\n\n"
            f"I'll review this and follow up shortly.\n\nBest regards"
        )


# ══════════════════════════════════════════════════════════════════════════════
#  ⑨  EMAIL AGENT  (Orchestrator)
# ══════════════════════════════════════════════════════════════════════════════

@dataclass
class EmailResult:
    message_id:     str
    thread_id:      str
    sender_email:   str
    sender_name:    str
    subject:        str
    classification: EmailClassification
    summary:        str
    draft_id:       Optional[str] = None
    draft_body:     Optional[str] = None
    error:          Optional[str] = None

    @property
    def ok(self) -> bool:
        return self.error is None


@dataclass
class RunSummary:
    fetched:   int = 0
    skipped:   int = 0
    processed: int = 0
    drafts:    int = 0
    errors:    int = 0
    results:   list[EmailResult] = field(default_factory=list)


class EmailAgent:
    """
    Coordinates the full pipeline:
    fetch → parse → deduplicate → classify → summarize → draft → persist → label
    """

    def __init__(self) -> None:
        self.gmail      = GmailClient()
        self.parser     = EmailParser()
        try:
            self.memory = MemoryClient()
        except Exception:
            self.memory = NullMemoryClient()
        self.classifier = EmailClassifier()
        self.summarizer = EmailSummarizer()
        self.drafter    = ReplyDrafter(memory=self.memory)
        db_init()

    def run_once(self) -> RunSummary:
        """Fetch all unread emails and process each one. Safe to call repeatedly."""
        summary = RunSummary()
        try:
            ids = self.gmail.fetch_unread_ids()
        except Exception as e:
            summary.errors += 1
            summary.results.append(
                EmailResult("", "", "", "", "", self._blank_cls(), "", error=str(e))
            )
            return summary



        summary.fetched = len(ids)

        for msg_id in ids:
            result = self._process(msg_id)
            if result is None:
                summary.skipped += 1
                continue
            summary.results.append(result)
            if result.ok:
                summary.processed += 1
                if result.draft_id:
                    summary.drafts += 1
            else:
                summary.errors += 1

        return summary

    def _process(self, message_id: str) -> Optional[EmailResult]:
        if db_is_processed(message_id):
            return None
        try:
            raw    = self.gmail.fetch_message(message_id)
            email  = self.parser.parse(raw)

            # ── Blocked Sender Check ──
            if db_is_blocked(email.sender_email):
                self.gmail.archive_message(message_id)
                db_mark_processed(
                    message_id, email.thread_id,
                    email.subject, email.sender_email,
                    "blocked", 1,
                )
                self.gmail.mark_processed(message_id)
                logging.info(f"Blocked sender auto-archived: {email.sender_email}")
                return None

            thread = self.parser.parse_thread(self.gmail.fetch_thread(email.thread_id))

            cls     = self.classifier.classify(email)
            summary = self.summarizer.summarize(thread if len(thread) > 1 else [email])

            draft_id = draft_body = None
            if cls.requires_reply and cls.category not in ["spam", "cold_email"]:
                draft = self.drafter.draft(email, summary, cls)
                draft_body = draft.body
                draft_id   = db_save_draft(
                    message_id, email.thread_id,
                    email.subject, email.sender_email, draft_body,
                )
                self._update_memory(email, cls, summary)

            db_mark_processed(
                message_id, email.thread_id,
                email.subject, email.sender_email,
                cls.category, cls.urgency,
            )
            self.gmail.mark_processed(message_id)

            # ── Inbox Zero Advanced Filtering ──
            if cls.category in ["newsletter", "spam", "cold_email"]:
                self.gmail.archive_message(message_id)
                logging.info(f"Auto-archived {message_id} ({cls.category})")
            if cls.is_cold_email and cls.category != "cold_email":
                self.gmail.archive_message(message_id)
                logging.info(f"Cold email auto-archived: {email.sender_email}")

            return EmailResult(
                message_id=message_id, thread_id=email.thread_id,
                sender_email=email.sender_email, sender_name=email.sender_name,
                subject=email.subject, classification=cls,
                summary=summary, draft_id=draft_id, draft_body=draft_body,
            )
        except Exception as e:
            return EmailResult(
                message_id=message_id, thread_id="",
                sender_email="", sender_name="", subject="",
                classification=self._blank_cls(), summary="", error=str(e),
            )

    def _update_memory(
        self, email: ParsedEmail,
        cls: EmailClassification, summary: str,
    ) -> None:
        try:
            self.memory.store_profile(email=email.sender_email, name=email.sender_name)
            self.memory.store_interaction(
                message_id=email.message_id, thread_id=email.thread_id,
                sender_email=email.sender_email, subject=email.subject,
                summary=summary, category=cls.category,
            )
        except Exception as e:
            # Email memory is optional; say so instead of failing silently.
            logging.warning("Email memory update failed: %s", e)

    def send_approved_draft(
        self, draft_id: str, edited_body: Optional[str] = None
    ) -> bool:
        draft = db_get_draft(draft_id)
        if not draft:
            return False
        if draft.get("status") == "sent":
            # Recorded as sent already: sending it again would deliver the same
            # reply twice. This is only the case the stored status can settle;
            # it says nothing about two approvals racing on a pending draft, a
            # status write that failed after a send, or an uncertain result.
            logging.warning(
                "Draft %s is already recorded as sent; not sending it again.", draft_id
            )
            return False
        body = edited_body or draft["draft_body"]
        if edited_body and edited_body != draft["draft_body"]:
            db_update_draft_body(draft_id, edited_body)
        try:
            self.gmail.send_reply(
                to=draft["recipient"], subject=draft["subject"],
                body=body, thread_id=draft["thread_id"],
            )
        except Exception as e:
            # A send that failed must leave a trace: the draft goes back to pending
            # and the reason is logged instead of vanishing.
            logging.error(
                "Draft %s send failed for %s: %s",
                draft_id, draft["recipient"], e,
            )
            db_update_draft_status(draft_id, "pending")
            return False

        # The message is out. Bookkeeping that fails from here must not read as
        # a failed send: the draft would go back to the queue as pending and
        # the user could send the same reply a second time.
        try:
            db_update_draft_status(draft_id, "sent")
        except Exception as e:
            logging.error(
                "Draft %s was sent but its status could not be recorded: %s", draft_id, e
            )
        try:
            db_record_sent(
                draft["message_id"], draft["thread_id"],
                draft["recipient"], draft["subject"],
            )
        except Exception as e:
            logging.error(
                "Draft %s was sent but the sent record could not be written: %s", draft_id, e
            )
        try:
            self.memory.store_interaction(
                message_id=draft["message_id"], thread_id=draft["thread_id"],
                sender_email=draft["recipient"], subject=draft["subject"],
                summary="Reply sent.", category="reply_sent", our_reply=body[:200],
            )
        except Exception as e:
            logging.error(
                "Draft %s was sent but the memory entry could not be stored: %s", draft_id, e
            )
        return True

    def reject_draft(self, draft_id: str) -> None:
        db_update_draft_status(draft_id, "rejected")

    @staticmethod
    def _blank_cls() -> EmailClassification:
        return EmailClassification(
            urgency=1, category="fyi", requires_reply=False,
            summary="", action="None", sentiment="neutral",
            is_cold_email=False, extracted_tasks=[],
        )



    def get_briefing_emails(self, max_recent: int = 5, max_old_unread: int = 5) -> list[dict]:
        """
        Fetches emails for the daily briefing:
        1. Important emails from today and yesterday.
        2. Important old emails that are unread.
        """
        emails = []
        try:
            recent_ids = self.gmail.search_messages_by_query("is:important newer_than:2d", limit=max_recent)
            old_unread_ids = self.gmail.search_messages_by_query("is:important is:unread older_than:2d", limit=max_old_unread)
            all_ids = list(set(recent_ids + old_unread_ids))
            
            for msg_id in all_ids:
                try:
                    raw = self.gmail.fetch_message(msg_id)
                    parsed = self.parser.parse(raw)
                    summary = parsed.snippet if parsed.snippet else parsed.body[:200] + "..."
                    emails.append({
                        "id": msg_id,
                        "sender": parsed.sender_display,
                        "subject": parsed.subject,
                        "snippet": summary,
                        "date": parsed.date_str,
                        "is_recent": msg_id in recent_ids,
                        "is_unread": "UNREAD" in parsed.labels
                    })
                except Exception as e:
                    print(f"Error parsing email {msg_id} for briefing: {e}")
                    
        except Exception as e:
            print(f"Failed to fetch briefing emails: {e}")
            
        return emails

    def get_daily_emails_today(self, limit: int = 10) -> list[dict]:
        """Fetch latest emails from the last 24 hours ("today" for the daily report/UI).

        Returns a list of lightweight email cards suitable for dashboards.
        """
        emails: list[dict] = []
        try:
            # User request: Get recent emails for the daily overview (relaxed query to ensure we see content)
            ids = self.gmail.search_messages_by_query("newer_than:2d", limit=limit)
            for msg_id in ids:
                try:
                    raw = self.gmail.fetch_message(msg_id)
                    parsed = self.parser.parse(raw)
                    snippet = parsed.snippet or (parsed.body[:200] + ("..." if len(parsed.body) > 200 else ""))
                    emails.append({
                        "id": msg_id,
                        "sender": parsed.sender_display,
                        "subject": parsed.subject,
                        "snippet": snippet,
                        "date": parsed.date_str,
                        "is_unread": "UNREAD" in parsed.labels,
                        "gmail_url": f"https://mail.google.com/mail/u/0/#inbox/{msg_id}",
                    })
                except Exception as e:
                    print(f"Error parsing email {msg_id} for daily: {e}")
        except Exception as e:
            print(f"Failed to fetch daily emails: {e}")
        return emails
