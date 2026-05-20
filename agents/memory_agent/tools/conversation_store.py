"""
Persistent Conversation Store — SQLite-backed.
Ensures conversation history survives server restarts.
"""
import sqlite3
import os
import logging
from datetime import datetime
from typing import List, Dict, Optional

logger = logging.getLogger(__name__)

DB_PATH = "data/memory/conversations.db"


def _get_conn() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn


def _ensure_tables(conn: sqlite3.Connection):
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS conversations (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id  TEXT NOT NULL,
            role        TEXT NOT NULL,       -- 'User' or 'Rafiq'
            content     TEXT NOT NULL,
            timestamp   TEXT NOT NULL,
            metadata    TEXT DEFAULT '{}'
        );
        CREATE INDEX IF NOT EXISTS idx_conv_session 
            ON conversations(session_id);
        CREATE INDEX IF NOT EXISTS idx_conv_timestamp 
            ON conversations(timestamp);

        CREATE TABLE IF NOT EXISTS session_log (
            session_id  TEXT PRIMARY KEY,
            started_at  TEXT NOT NULL,
            last_active TEXT NOT NULL,
            turn_count  INTEGER DEFAULT 0
        );
    """)
    conn.commit()


# Module-level singleton
_conn: Optional[sqlite3.Connection] = None


def get_connection() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        _conn = _get_conn()
        _ensure_tables(_conn)
    return _conn


def store_turn(session_id: str, role: str, content: str, metadata: dict = None):
    """Store a single conversation turn to SQLite."""
    if not content or not content.strip():
        return
    conn = get_connection()
    now = datetime.utcnow().isoformat()
    conn.execute(
        "INSERT INTO conversations (session_id, role, content, timestamp, metadata) VALUES (?, ?, ?, ?, ?)",
        (session_id, role, content, now, str(metadata or {}))
    )
    # Update session log
    conn.execute("""
        INSERT INTO session_log (session_id, started_at, last_active, turn_count)
        VALUES (?, ?, ?, 1)
        ON CONFLICT(session_id) DO UPDATE SET
            last_active = excluded.last_active,
            turn_count = turn_count + 1
    """, (session_id, now, now))
    conn.commit()


def load_session_history(session_id: str, max_turns: int = 10) -> List[Dict]:
    """Load conversation history for a specific session."""
    conn = get_connection()
    rows = conn.execute(
        "SELECT role, content, timestamp FROM conversations WHERE session_id = ? ORDER BY id DESC LIMIT ?",
        (session_id, max_turns * 2)  # *2 for user+assistant pairs
    ).fetchall()
    # Reverse to get chronological order
    rows.reverse()
    return [{"role": r[0], "content": r[1], "timestamp": r[2]} for r in rows]


def load_recent_history(max_turns: int = 10) -> List[Dict]:
    """Load the most recent conversation turns across all sessions."""
    conn = get_connection()
    rows = conn.execute(
        "SELECT role, content, timestamp, session_id FROM conversations ORDER BY id DESC LIMIT ?",
        (max_turns * 2,)
    ).fetchall()
    rows.reverse()
    return [{"role": r[0], "content": r[1], "timestamp": r[2], "session_id": r[3]} for r in rows]


def get_last_session_id() -> Optional[str]:
    """Get the most recently active session ID."""
    conn = get_connection()
    row = conn.execute(
        "SELECT session_id FROM session_log ORDER BY last_active DESC LIMIT 1"
    ).fetchone()
    return row[0] if row else None


def get_session_summary(session_id: str) -> Dict:
    """Get summary stats for a session."""
    conn = get_connection()
    row = conn.execute(
        "SELECT started_at, last_active, turn_count FROM session_log WHERE session_id = ?",
        (session_id,)
    ).fetchone()
    if row:
        return {"started_at": row[0], "last_active": row[1], "turn_count": row[2]}
    return {}


def count_all_turns() -> int:
    """Total conversation turns stored."""
    conn = get_connection()
    row = conn.execute("SELECT COUNT(*) FROM conversations").fetchone()
    return row[0] if row else 0
