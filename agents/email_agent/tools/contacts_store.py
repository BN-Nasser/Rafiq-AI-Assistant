from __future__ import annotations

import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from agents.email_agent.core import SQLITE_PATH


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _db() -> sqlite3.Connection:
    con = sqlite3.connect(SQLITE_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA foreign_keys=ON")
    return con


_SCHEMA = """
CREATE TABLE IF NOT EXISTS email_contacts (
    id         TEXT PRIMARY KEY,
    name       TEXT,
    email      TEXT NOT NULL,
    notes      TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(email)
);
"""


@dataclass
class Contact:
    id: str
    name: str
    email: str
    notes: str
    created_at: str
    updated_at: str


class ContactsStore:
    def __init__(self) -> None:
        with _db() as con:
            con.executescript(_SCHEMA)

    def list(self, q: str = "", limit: int = 200) -> list[dict]:
        q = (q or "").strip().lower()
        with _db() as con:
            if q:
                rows = con.execute(
                    """SELECT * FROM email_contacts
                       WHERE lower(coalesce(name,'')) LIKE ? OR lower(email) LIKE ?
                       ORDER BY updated_at DESC
                       LIMIT ?""",
                    (f"%{q}%", f"%{q}%", max(1, min(int(limit), 500))),
                ).fetchall()
            else:
                rows = con.execute(
                    """SELECT * FROM email_contacts
                       ORDER BY updated_at DESC
                       LIMIT ?""",
                    (max(1, min(int(limit), 500)),),
                ).fetchall()
        return [dict(r) for r in rows]

    def upsert(self, *, email: str, name: str = "", notes: str = "") -> dict:
        email = (email or "").strip()
        if not email:
            raise ValueError("email is required")
        ts = _now()
        with _db() as con:
            existing = con.execute(
                "SELECT id FROM email_contacts WHERE email=?", (email,)
            ).fetchone()
            if existing:
                con.execute(
                    "UPDATE email_contacts SET name=?, notes=?, updated_at=? WHERE email=?",
                    (name or "", notes or "", ts, email),
                )
                row = con.execute("SELECT * FROM email_contacts WHERE email=?", (email,)).fetchone()
                return dict(row) if row else {}

            cid = str(uuid.uuid4())
            con.execute(
                """INSERT INTO email_contacts(id,name,email,notes,created_at,updated_at)
                   VALUES(?,?,?,?,?,?)""",
                (cid, name or "", email, notes or "", ts, ts),
            )
            row = con.execute("SELECT * FROM email_contacts WHERE id=?", (cid,)).fetchone()
            return dict(row) if row else {}

    def delete(self, contact_id: str) -> bool:
        with _db() as con:
            cur = con.execute("DELETE FROM email_contacts WHERE id=?", (contact_id,))
            return cur.rowcount > 0
