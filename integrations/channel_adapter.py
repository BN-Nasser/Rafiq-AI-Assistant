import os
import base64
import uuid
import mimetypes
import logging
from pathlib import Path
from typing import Dict, Any

logger = logging.getLogger(__name__)


def _normalize_reply_text(value: Any) -> str:
    """Normalize model outputs (str/list/dict) into plain text, strictly filtering JSON metadata."""
    import json
    
    if not value:
        return ""
        
    if isinstance(value, str):
        # Even if it's a string, it might be a stringified JSON chunk
        text = value.strip()
        
        # Robust surgical strip: Track balanced brackets to find and remove trailing chunks
        def find_last_balanced_block(s):
            # We look for the LAST { or [ that starts a metadata chunk
            # Metadata chunks usually contain "signature", "extras", "type", etc.
            keywords = ["signature", "extras", "type", "index"]
            
            # Find all candidates for start of metadata
            candidates = [m.start() for m in re.finditer(r'\{|\[', s)]
            for start_idx in reversed(candidates):
                # Check if this block contains any metadata keywords
                potential_block = s[start_idx:]
                if any(k in potential_block for k in keywords):
                    # Check if it balances to the end
                    bracket_stack = []
                    is_balanced = False
                    for j in range(start_idx, len(s)):
                        c = s[j]
                        if c in '{[': bracket_stack.append(c)
                        elif c == '}':
                            if not bracket_stack or bracket_stack.pop() != '{': break
                        elif c == ']':
                            if not bracket_stack or bracket_stack.pop() != '[': break
                        
                        if not bracket_stack:
                            # Balanced! Check if there's only whitespace after
                            if not s[j+1:].strip():
                                is_balanced = True
                            break
                    
                    if is_balanced:
                        return start_idx
            return -1

        import re
        while True:
            split_at = find_last_balanced_block(text)
            if split_at != -1:
                text = text[:split_at].strip()
            else:
                break

        if text.startswith("{") and text.endswith("}"):
            try:
                data = json.loads(text)
                return _normalize_reply_text(data)
            except Exception:
                pass
        return text

    if isinstance(value, list):
        parts = []
        for item in value:
            norm = _normalize_reply_text(item)
            if norm:
                parts.append(norm)
        return "\n".join(parts).strip()

    if isinstance(value, dict):
        # Handle common chunk formats
        text = value.get("text") or value.get("content") or value.get("body")
        if text and isinstance(text, str):
            return text.strip()
        
        # If it's a dict but has no obvious text field, and it's full of metadata (extras, signature, etc.), IGNORE it.
        metadata_keys = {"extras", "signature", "index", "type", "metadata"}
        if any(k in value for k in metadata_keys) and not text:
            return ""
            
        # Fallback for other dicts: only return if it doesn't look like tech-metadata
        return ""

    return ""

class StandardInput:
    def __init__(self, user_input: str, channel: str, sender_id: str, has_files: bool = False, files: list = None, is_voice: bool = False):
        self.user_input = user_input
        self.channel = channel
        self.sender_id = sender_id
        self.has_files = has_files
        self.files = files or []
        self.is_voice = is_voice

def from_telegram(update_data: Dict[str, Any]) -> StandardInput:
    """
    Normalizes Telegram update to StandardInput.
    """
    message = update_data.get("message", {})
    user_input = message.get("text", "")
    sender_id = str(message.get("from", {}).get("id", ""))
    
    has_files = False
    files = []
    is_voice = False
    
    # Handle Voice Messages
    if "voice" in message:
        is_voice = True
        has_files = True
        files.append({"type": "voice", "file_id": message["voice"]["file_id"]})
        # Process voice to text later in the flow
    elif "document" in message:
        has_files = True
        files.append({"type": "document", "file_id": message["document"]["file_id"]})
    elif "photo" in message:
        has_files = True
        files.append({"type": "photo", "file_id": message["photo"][-1]["file_id"]})
        
    return StandardInput(user_input, "telegram", sender_id, has_files, files, is_voice)

def from_whatsapp(payload: Dict[str, Any]) -> StandardInput:
    """
    Normalizes WhatsApp payload to StandardInput.
    """
    user_input = payload.get("body", "")
    sender_id = payload.get("from", "")
    has_files = payload.get("hasMedia", False)
    files = []
    is_voice = False
    
    if has_files:
        media = payload.get("media") or {}
        mimetype = media.get("mimetype", "")
        logger.info(f"[WhatsApp] Incoming media with mimetype: {mimetype}")
        if "audio" in mimetype:
            is_voice = True
            files.append({"type": "voice", "data": media})
        else:
            files.append({"type": "media", "data": media})
        
    return StandardInput(user_input, "whatsapp", sender_id, has_files, files, is_voice)


def materialize_whatsapp_uploads(std_input: StandardInput) -> None:
    """
    WhatsApp bridge sends media as base64 dicts. Downstream agents expect filesystem paths.
    Writes decoded bytes under get_uploads_dir() and replaces std_input.files with paths.
    """
    if std_input.channel != "whatsapp" or not std_input.files:
        return
    from config.config import get_uploads_dir

    mime_to_ext = {
        "image/jpeg": ".jpg",
        "image/jpg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
        "image/gif": ".gif",
        "application/pdf": ".pdf",
        "audio/ogg": ".ogg",
        "audio/mpeg": ".mp3",
        "audio/wav": ".wav",
    }
    out: list = []
    for item in std_input.files:
        if isinstance(item, str):
            out.append(item)
            continue
        if not isinstance(item, dict) or item.get("type") not in ["media", "voice"]:
            continue
        media = item.get("data") or {}
        if not isinstance(media, dict):
            continue
        raw_b64 = media.get("data")
        if not raw_b64:
            continue
        try:
            raw = base64.b64decode(raw_b64)
        except Exception:
            logger.warning("WhatsApp media: invalid base64 payload")
            continue
        if not raw:
            continue
        mimetype = (media.get("mimetype") or "application/octet-stream").split(";")[0].strip().lower()
        ext = mime_to_ext.get(mimetype) or (mimetypes.guess_extension(mimetype) or ".bin")
        uploads = Path(get_uploads_dir())
        uploads.mkdir(parents=True, exist_ok=True)
        dest = uploads / f"wa_{uuid.uuid4().hex}{ext}"
        dest.write_bytes(raw)
        logger.info(f"[WhatsApp] Materialized file: {dest}")
        out.append(str(dest))
    if out:
        std_input.files = out
        std_input.has_files = True
    elif std_input.has_files and all(isinstance(x, dict) for x in std_input.files):
        std_input.files = []
        std_input.has_files = False


# ─── Typing Indicators ───────────────────────────────────────────

async def send_typing_telegram(chat_id: str):
    """Sends 'typing...' action to Telegram so user sees Rafiq is working."""
    try:
        from dotenv import dotenv_values
        from pathlib import Path
        env = dotenv_values(Path(__file__).resolve().parent.parent / "config" / "envs" / "services.env")
        token = env.get("TELEGRAM_BOT_TOKEN") or os.getenv("TELEGRAM_BOT_TOKEN")
        if not token:
            return
        import httpx
        async with httpx.AsyncClient(timeout=5) as client:
            await client.post(
                f"https://api.telegram.org/bot{token}/sendChatAction",
                json={"chat_id": chat_id, "action": "typing"}
            )
    except Exception as e:
        logger.debug(f"Typing indicator (Telegram) failed: {e}")


async def send_typing_whatsapp(chat_id: str):
    """Sends 'typing...' state to WhatsApp via the Node bridge."""
    try:
        import httpx
        wa_port = os.getenv("WHATSAPP_SERVICE_PORT", "3001")
        async with httpx.AsyncClient(timeout=5) as client:
            await client.post(
                f"http://localhost:{wa_port}/typing",
                json={"to": chat_id}
            )
    except Exception as e:
        logger.debug(f"Typing indicator (WhatsApp) failed: {e}")


async def send_typing(channel: str, sender_id: str):
    """Universal typing indicator — dispatches to the right channel."""
    if channel == "telegram":
        await send_typing_telegram(sender_id)
    elif channel == "whatsapp":
        await send_typing_whatsapp(sender_id)


# ─── Response Dispatch ────────────────────────────────────────────

async def send_response(result: Dict[str, Any], channel: str, sender_id: str):
    """
    Sends the response back to the appropriate channel.
    Supports voice response if the input was voice.
    """
    reply_text = _normalize_reply_text(result.get("chat_reply", ""))
    # The reply and the recipient are not logged: the log is kept longer
    # than the conversation and the handle is a phone number on WhatsApp.
    logger.info(
        "[ChannelAdapter] Reply ready for %s (%d characters)",
        channel,
        len(reply_text or ""),
    )
    if reply_text and not reply_text.startswith("[Rafiq]"):
        reply_text = f"[Rafiq]\n{reply_text}"
        
    voice_path = result.get("voice_reply_path")
    
    if channel == "telegram":
        from integrations.telegram.sender import send_message, send_voice
        if voice_path:
            await send_voice(sender_id, voice_path, reply_text)
        else:
            file_to_send = result.get("attachment") or result.get("report_path_pdf")
            await send_message(sender_id, reply_text, file_to_send)
    elif channel == "whatsapp":
        import httpx
        wa_port = os.getenv("WHATSAPP_SERVICE_PORT", "3001")
        wa_url = f"http://localhost:{wa_port}/send"
        file_to_send = result.get("attachment") or result.get("report_path_pdf")
        media_path = voice_path or file_to_send
        # WhatsApp document captions are capped (~1024); long LLM replies can break send.
        caption = reply_text or ""
        if media_path and len(caption) > 1000:
            caption = caption[:980].rstrip() + "\n…"

        timeout = httpx.Timeout(180.0, connect=15.0)
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                if file_to_send:
                    logger.info(f"ChannelAdapter: Attempting to send file {file_to_send} to WhatsApp")
                resp = await client.post(
                    wa_url,
                    json={
                        "to": sender_id,
                        "body": caption if media_path else reply_text,
                        "media_path": media_path,
                    },
                )
        except Exception as exc:
            logger.error("WhatsApp bridge unreachable while sending: %s", exc)
            return
        async with httpx.AsyncClient(timeout=timeout) as client:
            if resp.status_code >= 400:
                logger.error(f"WhatsApp send failed ({resp.status_code}): {resp.text}")
                detail = (resp.text or "")[:600]
                err_reply = (
                    "[Rafiq]\n"
                    "تعذّر إرسال الملف عبر جسر واتساب. راجع الطرفية أو السجل لسطر ‎[WA] Send error‎.\n"
                    f"HTTP {resp.status_code}: {detail}"
                )
                try:
                    await client.post(wa_url, json={"to": sender_id, "body": err_reply})
                except Exception as exc:
                    logger.error(f"WhatsApp follow-up error text failed: {exc}")
            else:
                logger.info("ChannelAdapter: Response sent to WhatsApp successfully")
