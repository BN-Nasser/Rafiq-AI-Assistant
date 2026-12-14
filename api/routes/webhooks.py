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

logger = logging.getLogger(__name__)

router = APIRouter()

# asyncio keeps only a weak reference to a task, so a fire-and-forget task with
# no other reference can be garbage collected mid-flight and the message is
# lost without a trace. Hold a strong reference until the task finishes.
_background_tasks = set()


def _spawn(coro, label):
    """Run coro in the background, keeping it alive until it completes."""
    task = asyncio.create_task(coro)
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)

    def _report(t):
        if t.cancelled():
            logger.warning("[Webhook] %s background task was cancelled", label)
        elif t.exception() is not None:
            logger.error("[Webhook] %s background task failed: %s", label, t.exception())

    task.add_done_callback(_report)
    return task


def _internal_base_url(request):
    """Base URL of the server that received this webhook.

    This used to be hard-coded to http://127.0.0.1:8000, so every message that
    arrived while the app ran on another port was silently dropped.
    """
    override = os.getenv("RAFI_INTERNAL_BASE_URL", "").strip()
    if override:
        return override.rstrip("/")
    return str(request.base_url).rstrip("/")


async def _forward_to_chat_api(base_url, entry):
    """Re-post one WhatsApp entry to this server's chat endpoint."""
    import httpx

    url = f"{base_url}/api/chat/whatsapp"
    try:
        async with httpx.AsyncClient(timeout=120) as client:
            res = await client.post(url, json=entry)
        if res.status_code >= 400:
            logger.error("[Webhook/WhatsApp] Forward to %s failed: HTTP %s", url, res.status_code)
    except Exception as exc:
        logger.error("[Webhook/WhatsApp] Forward to %s failed: %s", url, exc)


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

    The WhatsApp Node.js bridge forwards incoming messages here.
    Supports text and voice/audio messages.
    """
    payload = await request.json()

    # WhatsApp Cloud API sends a verification challenge on GET
    # but our bridge uses POST only.  Extract entry list.
    entries = payload.get("entry", [payload])  # fallback: treat whole payload as single entry
    base_url = _internal_base_url(request)
    queued = 0

    for entry in entries:
        sender = entry.get("from", entry.get("senderNumber", "unknown"))
        has_media = entry.get("hasMedia", False)
        body = entry.get("body", "")
        msg_type = "voice" if (has_media and "audio" in str(entry.get("media", {}).get("mimetype", ""))) else ("media" if has_media else "text")

        logger.info(f"[Webhook/WhatsApp] Received {msg_type} from {sender}: {str(body)[:60]}...")

        try:
            # Hand the entry to this server's own chat endpoint for full processing.
            _spawn(_forward_to_chat_api(base_url, entry), "whatsapp")
            queued += 1
        except Exception as exc:
            logger.error(f"[Webhook/WhatsApp] Enqueue error: {exc}")

    return JSONResponse({
        "status": "received",
        "count": len(entries),
        "queued": queued,
        "target": base_url,
    })
