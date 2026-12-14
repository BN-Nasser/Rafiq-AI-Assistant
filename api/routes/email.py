
import asyncio

from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
from services.email.gmail_client import EmailService

router = APIRouter(prefix="/api/email", tags=["email"])
email_svc = EmailService()

class SendDraftRequest(BaseModel):
    edited_body: Optional[str] = None

class ComposeEmailRequest(BaseModel):
    to: str
    subject: str
    body: str
    cc: Optional[str] = None
    bcc: Optional[str] = None

class ReplyEmailRequest(BaseModel):
    message_id: str
    thread_id: str
    to: str
    subject: str
    body: str
    in_reply_to: Optional[str] = None

# (Additional Pydantic models for contacts, rules, etc. would go here)

@router.get("/today")
async def api_email_today(limit: int = 10):
    # Gmail calls block for seconds; keep the event loop free for everything else.
    return await asyncio.to_thread(email_svc.get_today_emails, limit)

@router.get("/drafts/pending")
async def api_email_pending_drafts():
    return await asyncio.to_thread(email_svc.get_pending_drafts)

@router.post("/drafts/{draft_id}/send")
async def api_email_send_draft(draft_id: str, req: SendDraftRequest):
    ok = await asyncio.to_thread(email_svc.send_draft, draft_id, req.edited_body)
    return {"ok": bool(ok)}

# ... (I'll move the rest of the endpoints here in a final pass or similar)
