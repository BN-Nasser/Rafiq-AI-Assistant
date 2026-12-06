"""
api/routes/webhooks.py — Webhook endpoints for Telegram and WhatsApp.

Receives incoming messages (including voice) from external messaging
platforms and delegates them to the Rafiq processing pipeline.
"""
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
import asyncio
import logging
import os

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
    payload = await request.json()
    message = (payload.get("message") or {})
    msg_type = (
        "voice" if "voice" in message
        else "document" if "document" in message
        else "photo" if "photo" in message
        else "text"
    )
    logger.info(f"[Webhook/Telegram] Received {msg_type} message from {message.get('from', {}).get('id', '?')}")

    try:
        from pathlib import Path
        from dotenv import dotenv_values
        env = dotenv_values(Path(__file__).resolve().parent.parent.parent / "config" / "envs" / "services.env")
        allowed = env.get("TELEGRAM_ALLOWED_USERS") or os.getenv("TELEGRAM_ALLOWED_USERS", "")
        from graph.main import handle_telegram_update
        asyncio.create_task(handle_telegram_update(payload, None, allowed))
    except Exception as exc:
        logger.error(f"[Webhook/Telegram] Failed to enqueue handler: {exc}")

    return JSONResponse({"status": "received", "type": msg_type})


@router.post("/webhook/whatsapp")
async def webhook_whatsapp(request: Request):
    """Receive WhatsApp webhook payload and enqueue handler.

    The WhatsApp Node.js bridge forwards incoming messages here.
    Supports text and voice/audio messages.
    """
    payload = await request.json()

    # WhatsApp Cloud API sends a verification challenge on GET
    # but our bridge uses POST only.  Extract entry list.
    entries = payload.get("entry", [payload])  # fallback: treat whole payload as single entry

    for entry in entries:
        sender = entry.get("from", entry.get("senderNumber", "unknown"))
        has_media = entry.get("hasMedia", False)
        body = entry.get("body", "")
        msg_type = "voice" if (has_media and "audio" in str(entry.get("media", {}).get("mimetype", ""))) else ("media" if has_media else "text")

        logger.info(f"[Webhook/WhatsApp] Received {msg_type} from {sender}: {body[:60]}...")

        try:
            # Delegate to the existing WhatsApp chat endpoint logic
            from config.server import app
            import httpx

            # Re-post internally to /api/chat/whatsapp which handles full processing
            async def _forward(data):
                try:
                    async with httpx.AsyncClient(base_url="http://127.0.0.1:8000", timeout=120) as client:
                        await client.post("/api/chat/whatsapp", json=data)
                except Exception as fwd_err:
                    logger.error(f"[Webhook/WhatsApp] Internal forward failed: {fwd_err}")

            asyncio.create_task(_forward(entry))
        except Exception as exc:
            logger.error(f"[Webhook/WhatsApp] Enqueue error: {exc}")

    return JSONResponse({"status": "received", "count": len(entries)})
