from __future__ import annotations

import base64
import mimetypes
from dataclasses import dataclass
from datetime import datetime, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any, Iterable, Optional

from agents.email_agent.core import (
    GMAIL_USER_ID,
    GmailClient,
    EmailParser,
)


@dataclass
class EmailListItem:
    id: str
    thread_id: str
    sender: str
    subject: str
    snippet: str
    date: str
    labels: list[str]
    is_unread: bool
    gmail_url: str


@dataclass
class EmailAttachment:
    attachment_id: str
    filename: str
    mime_type: str
    size: int


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _walk_parts(payload: dict) -> Iterable[dict]:
    stack = [payload]
    while stack:
        part = stack.pop()
        yield part
        for child in reversed(part.get("parts", []) or []):
            stack.append(child)


def _extract_attachments(payload: dict) -> list[EmailAttachment]:
    attachments: list[EmailAttachment] = []
    for part in _walk_parts(payload):
        filename = part.get("filename") or ""
        body = part.get("body") or {}
        attachment_id = body.get("attachmentId")
        if filename and attachment_id:
            attachments.append(
                EmailAttachment(
                    attachment_id=str(attachment_id),
                    filename=str(filename),
                    mime_type=str(part.get("mimeType") or "application/octet-stream"),
                    size=int(body.get("size") or 0),
                )
            )
    return attachments


class EmailService:
    """High-level Gmail operations for API/UI usage.

    This is intentionally separate from the LLM pipeline in `EmailAgent`.
    """

    def __init__(self) -> None:
        self.gmail = GmailClient()
        self.parser = EmailParser()

    def list_labels(self) -> list[dict[str, str]]:
        res = self.gmail.service.users().labels().list(userId=GMAIL_USER_ID).execute()
        labels = res.get("labels", []) or []
        # Keep stable/simple shape for UI
        return [{"id": str(l.get("id")), "name": str(l.get("name"))} for l in labels]

    def list_messages(
        self,
        *,
        folder: str = "inbox",
        q: str = "",
        limit: int = 25,
        page_token: Optional[str] = None,
    ) -> dict[str, Any]:
        folder_query = {
            "inbox": "in:inbox",
            "sent": "in:sent",
            "drafts": "in:drafts",
            "trash": "in:trash",
            "all": "",
            "important": "is:important",
        }.get(folder, "in:inbox")

        query = " ".join([x for x in [folder_query, q.strip()] if x]).strip()

        req = self.gmail.service.users().messages().list(
            userId=GMAIL_USER_ID,
            q=query or None,
            maxResults=max(1, min(int(limit), 100)),
            pageToken=page_token,
        )
        res = req.execute()
        ids = [m["id"] for m in (res.get("messages") or []) if "id" in m]

        messages: list[EmailListItem] = []
        for msg_id in ids:
            raw = self.gmail.service.users().messages().get(
                userId=GMAIL_USER_ID,
                id=msg_id,
                format="full",
            ).execute()
            parsed = self.parser.parse(raw)
            snippet = parsed.snippet or (parsed.body[:200] + ("..." if len(parsed.body) > 200 else ""))
            messages.append(
                EmailListItem(
                    id=msg_id,
                    thread_id=parsed.thread_id,
                    sender=parsed.sender_display,
                    subject=parsed.subject,
                    snippet=snippet,
                    date=parsed.date_str,
                    labels=list(parsed.labels or []),
                    is_unread="UNREAD" in (parsed.labels or []),
                    gmail_url=f"https://mail.google.com/mail/u/0/#inbox/{msg_id}",
                )
            )

        return {
            "messages": [m.__dict__ for m in messages],
            "next_page_token": res.get("nextPageToken"),
            "query": query,
            "folder": folder,
        }

    def get_message(self, message_id: str) -> dict[str, Any]:
        raw = self.gmail.fetch_message(message_id)
        parsed = self.parser.parse(raw)
        payload = raw.get("payload", {}) or {}
        attachments = _extract_attachments(payload)

        return {
            "id": message_id,
            "thread_id": parsed.thread_id,
            "sender": parsed.sender_display,
            "sender_email": parsed.sender_email,
            "recipients": parsed.recipients,
            "subject": parsed.subject,
            "date": parsed.date_str,
            "snippet": parsed.snippet,
            "labels": list(parsed.labels or []),
            "is_unread": "UNREAD" in (parsed.labels or []),
            "gmail_url": f"https://mail.google.com/mail/u/0/#inbox/{message_id}",
            "body": parsed.body,
            "attachments": [a.__dict__ for a in attachments],
        }

    def modify_labels(self, message_id: str, *, add: list[str] | None = None, remove: list[str] | None = None) -> None:
        add = add or []
        remove = remove or []
        self.gmail.service.users().messages().modify(
            userId=GMAIL_USER_ID,
            id=message_id,
            body={"addLabelIds": add, "removeLabelIds": remove},
        ).execute()

    def mark_read(self, message_id: str) -> None:
        self.modify_labels(message_id, remove=["UNREAD"])

    def mark_unread(self, message_id: str) -> None:
        self.modify_labels(message_id, add=["UNREAD"])

    def star(self, message_id: str) -> None:
        self.modify_labels(message_id, add=["STARRED"])

    def unstar(self, message_id: str) -> None:
        self.modify_labels(message_id, remove=["STARRED"])

    def important(self, message_id: str) -> None:
        self.modify_labels(message_id, add=["IMPORTANT"])

    def unimportant(self, message_id: str) -> None:
        self.modify_labels(message_id, remove=["IMPORTANT"])

    def trash(self, message_id: str) -> None:
        self.gmail.service.users().messages().trash(userId=GMAIL_USER_ID, id=message_id).execute()

    def untrash(self, message_id: str) -> None:
        self.gmail.service.users().messages().untrash(userId=GMAIL_USER_ID, id=message_id).execute()

    def delete(self, message_id: str) -> None:
        self.gmail.service.users().messages().delete(userId=GMAIL_USER_ID, id=message_id).execute()

    def download_attachment(self, *, message_id: str, attachment_id: str) -> tuple[bytes, str, str]:
        raw = (
            self.gmail.service.users().messages().attachments().get(
                userId=GMAIL_USER_ID, messageId=message_id, id=attachment_id
            ).execute()
        )
        data_b64 = raw.get("data") or ""
        data = base64.urlsafe_b64decode(data_b64.encode("utf-8"))

        # Best-effort filename: caller should pass filename from attachments list;
        # if not available, pick a generic one.
        filename = f"attachment_{attachment_id}"
        content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        return data, filename, content_type

    def send_email(
        self,
        *,
        to: str,
        subject: str,
        body: str,
        cc: Optional[str] = None,
        bcc: Optional[str] = None,
    ) -> dict[str, Any]:
        msg = MIMEMultipart("alternative")
        msg["to"] = to
        msg["subject"] = subject
        if cc:
            msg["cc"] = cc
        if bcc:
            msg["bcc"] = bcc
        msg.attach(MIMEText(body or "", "plain"))

        raw = base64.urlsafe_b64encode(msg.as_bytes()).decode("utf-8")
        return (
            self.gmail.service.users().messages().send(
                userId=GMAIL_USER_ID,
                body={"raw": raw},
            ).execute()
        )

    def reply(
        self,
        *,
        message_id: str,
        thread_id: str,
        to: str,
        subject: str,
        body: str,
        in_reply_to: Optional[str] = None,
    ) -> dict[str, Any]:
        # Use existing GmailClient helper for replies.
        return self.gmail.send_reply(
            to=to,
            subject=subject,
            body=body,
            thread_id=thread_id,
            in_reply_to=in_reply_to,
        )
