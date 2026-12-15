"""
api/routes/webhooks.py — Webhook endpoints for Telegram and WhatsApp.

Receives incoming messages (including voice) from external messaging
platforms and delegates them to the Rafiq processing pipeline.
"""
import asyncio
import logging
import os

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from utils.background import spawn as _spawn
from utils.webhook_auth import read_json

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/webhook/telegram")
async def webhook_telegram(request: Request):
    """Receive Telegram webhook (or test payload) and enqueue handler.

    Supports:
    - Text messages
    - Voice messages (auto-transcribed via STT)
    - Document / photo attachments
    """
    payload = await read_json(request, "telegram")
    message = (payload.get("message") or {})
    msg_type = (
        "voice" if "voice" in message
        else "document" if "document" in message
        else "photo" if "photo" in message
        else "text"
    )
    logger.info(f"[Webhook/Telegram] Received {msg_type} message from {message.get('from', {}).get('id', '?')}")

    enqueued = False
    try:
        from pathlib import Path
        from dotenv import dotenv_values
        env = dotenv_values(Path(__file__).resolve().parent.parent.parent / "config" / "envs" / "services.env")
        allowed = env.get("TELEGRAM_ALLOWED_USERS") or os.getenv("TELEGRAM_ALLOWED_USERS", "")
        from graph.main import handle_telegram_update
        _spawn(handle_telegram_update(payload, None, allowed), "telegram")
        enqueued = True
    except Exception as exc:
        logger.error(f"[Webhook/Telegram] Failed to enqueue handler: {exc}")

    body = {"status": "received", "type": msg_type, "enqueued": enqueued}
    if not enqueued:
        # Do not pretend the message was handled: a 500 makes Telegram retry.
        body["message"] = "Message was not handed to the assistant; see server logs."
        return JSONResponse(status_code=500, content=body)
    return JSONResponse(body)


@router.post("/webhook/whatsapp")
async def webhook_whatsapp(request: Request):
    """Receive WhatsApp webhook payload and enqueue handler.

    The message is handed to this process's own WhatsApp handler directly.
    It must never be re-posted over HTTP to a URL built from the incoming
    request: a caller controls the Host / X-Forwarded-* headers, so a
    request-derived destination would let them redirect private message
    content to a server of their choosing.
    """
    payload = await read_json(request, "whatsapp")

    # WhatsApp Cloud API sends a verification challenge on GET
    # but our bridge uses POST only.  Extract entry list.
    entries = payload.get("entry", [payload])  # fallback: treat whole payload as single entry
    queued = 0

    for entry in entries:
        sender = entry.get("from", entry.get("senderNumber", "unknown"))
        has_media = entry.get("hasMedia", False)
        body = entry.get("body", "")
        msg_type = "voice" if (has_media and "audio" in str(entry.get("media", {}).get("mimetype", ""))) else ("media" if has_media else "text")

        logger.info(f"[Webhook/WhatsApp] Received {msg_type} from {sender}: {str(body)[:60]}...")

        try:
            from config.routes.chat import process_whatsapp_message

            _spawn(process_whatsapp_message(entry), "whatsapp")
            queued += 1
        except Exception as exc:
            logger.error(f"[Webhook/WhatsApp] Enqueue error: {exc}")

    return JSONResponse({
        "status": "received",
        "count": len(entries),
        "queued": queued,
    })
