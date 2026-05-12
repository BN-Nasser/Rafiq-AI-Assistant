from __future__ import annotations

import os
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from agents.email_agent.core import SQLITE_PATH
from agents.file_agent.tools.pdf_parser import parse_pdf


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _db() -> sqlite3.Connection:
    con = sqlite3.connect(SQLITE_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA foreign_keys=ON")
    return con


_SCHEMA = """
CREATE TABLE IF NOT EXISTS email_knowledge (
    id         TEXT PRIMARY KEY,
    title      TEXT,
    source     TEXT,
    content    TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_knowledge_title ON email_knowledge(title);
"""


@dataclass
class KnowledgeDoc:
    id: str
    title: str
    source: str
    content: str
    created_at: str


class KnowledgeStore:
    def __init__(self) -> None:
        with _db() as con:
            con.executescript(_SCHEMA)

    def list(self, limit: int = 50) -> list[dict]:
        with _db() as con:
            rows = con.execute(
                "SELECT * FROM email_knowledge ORDER BY created_at DESC LIMIT ?",
                (max(1, min(int(limit), 200)),),
            ).fetchall()
        return [dict(r) for r in rows]

    def search(self, query: str, limit: int = 50) -> list[dict]:
        q = (query or "").strip()
        if not q:
            return self.list(limit=limit)
        like = f"%{q.lower()}%"
        with _db() as con:
            rows = con.execute(
                """SELECT * FROM email_knowledge
                   WHERE lower(title) LIKE ? OR lower(content) LIKE ? OR lower(source) LIKE ?
                   ORDER BY created_at DESC
                   LIMIT ?""",
                (like, like, like, max(1, min(int(limit), 200))),
            ).fetchall()
        return [dict(r) for r in rows]

    def add_text(self, *, title: str, content: str, source: str = "") -> dict:
        if not content or not content.strip():
            raise ValueError("content is required")
        kid = str(uuid.uuid4())
        ts = _now()
        with _db() as con:
            con.execute(
                """INSERT INTO email_knowledge(id,title,source,content,created_at)
                   VALUES(?,?,?,?,?)""",
                (kid, title or "", source or "", content, ts),
            )
            row = con.execute("SELECT * FROM email_knowledge WHERE id=?", (kid,)).fetchone()
            return dict(row) if row else {}

    def delete(self, doc_id: str) -> bool:
        with _db() as con:
            cur = con.execute("DELETE FROM email_knowledge WHERE id=?", (doc_id,))
            return cur.rowcount > 0

    def add_file(self, *, file_path: str, title: Optional[str] = None) -> dict:
        if not os.path.exists(file_path):
            raise FileNotFoundError("file not found")
        title = title or os.path.basename(file_path)
        ext = os.path.splitext(file_path)[1].lower()
        content = ""

        if ext == ".pdf":
            parsed = parse_pdf(file_path)
            if parsed.error:
                raise ValueError(parsed.error)
            content = parsed.text or ""
        else:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as fh:
                content = fh.read()

        return self.add_text(title=title, content=content, source=file_path)
