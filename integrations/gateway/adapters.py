"""
adapters.py — Channel-specific adapters that convert native messages to UnifiedMessage.
Each adapter transforms a channel's raw payload into the standard UnifiedMessage format.
"""
import os
import uuid
import base64
import logging
import mimetypes
from pathlib import Path
from typing import Dict, Any

from integrations.gateway.protocol import (
    UnifiedMessage, ChannelType, MediaAttachment, MediaType,
)

logger = logging.getLogger(__name__)


def from_telegram_unified(update_data: Dict[str, Any]) -> UnifiedMessage:
    """Convert a Telegram update to UnifiedMessage."""
    message = update_data.get("message", {})
    content = message.get("text", "")
    sender_id = str(message.get("from", {}).get("id", ""))
    media = []
    is_voice = False

    if "voice" in message:
        is_voice = True
        media.append(MediaAttachment(
            media_type=MediaType.VOICE,
            file_id=message["voice"]["file_id"],
        ))
    elif "document" in message:
        media.append(MediaAttachment(
            media_type=MediaType.DOCUMENT,
            file_id=message["document"]["file_id"],
            filename=message["document"].get("file_name", ""),
        ))
    elif "photo" in message:
        media.append(MediaAttachment(
            media_type=MediaType.IMAGE,
            file_id=message["photo"][-1]["file_id"],
        ))
    elif "audio" in message:
        is_voice = True
        media.append(MediaAttachment(
            media_type=MediaType.AUDIO,
            file_id=message["audio"]["file_id"],
        ))
    elif "video" in message:
        media.append(MediaAttachment(
            media_type=MediaType.VIDEO,
            file_id=message["video"]["file_id"],
        ))

    return UnifiedMessage(
        channel=ChannelType.TELEGRAM,
        sender_id=sender_id,
        content=content,
        media=media,
        is_voice=is_voice,
        metadata={"update_id": update_data.get("update_id")},
    )


def from_whatsapp_unified(payload: Dict[str, Any]) -> UnifiedMessage:
    """Convert a WhatsApp payload to UnifiedMessage."""
    content = payload.get("body", "")
    sender_id = payload.get("from", "")
    has_media = payload.get("hasMedia", False)
    media = []
    is_voice = False

    if has_media:
        raw_media = payload.get("media") or {}
        mime = raw_media.get("mimetype", "")

        if "audio" in mime:
            is_voice = True
            media.append(MediaAttachment(
                media_type=MediaType.VOICE,
                mimetype=mime,
            ))
        elif "image" in mime:
            media.append(MediaAttachment(
                media_type=MediaType.IMAGE,
                mimetype=mime,
            ))
        elif "video" in mime:
            media.append(MediaAttachment(
                media_type=MediaType.VIDEO,
                mimetype=mime,
            ))
        else:
            media.append(MediaAttachment(
                media_type=MediaType.DOCUMENT,
                mimetype=mime,
            ))

        # Materialize base64 data to file if present
        _materialize_wa_media(media, raw_media)

    return UnifiedMessage(
        channel=ChannelType.WHATSAPP,
        sender_id=sender_id,
        content=content,
        media=media,
        is_voice=is_voice,
    )


def from_discord_unified(discord_message) -> UnifiedMessage:
    """Convert a discord.py Message object to UnifiedMessage."""
    media = []
    has_files = False

    if discord_message.attachments:
        has_files = True
        for att in discord_message.attachments:
            mt = MediaType.DOCUMENT
            if att.content_type:
                if "image" in att.content_type:
                    mt = MediaType.IMAGE
                elif "video" in att.content_type:
                    mt = MediaType.VIDEO
                elif "audio" in att.content_type:
                    mt = MediaType.AUDIO
            media.append(MediaAttachment(
                media_type=mt,
                filename=att.filename,
                mimetype=att.content_type or "",
            ))

    return UnifiedMessage(
        channel=ChannelType.DISCORD,
        sender_id=str(discord_message.author.id),
        content=discord_message.content,
        media=media,
        metadata={"channel_id": str(discord_message.channel.id)},
    )


def from_slack_unified(event: Dict[str, Any]) -> UnifiedMessage:
    """Convert a Slack event to UnifiedMessage."""
    return UnifiedMessage(
        channel=ChannelType.SLACK,
        sender_id=event.get("user", ""),
        content=event.get("text", ""),
        metadata={"channel_id": event.get("channel", "")},
    )


def _materialize_wa_media(media_list: list, raw_media: dict):
    """Write WhatsApp base64 media to disk and update file_path."""
    raw_b64 = raw_media.get("data")
    if not raw_b64:
        return

    mime_to_ext = {
        "image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp",
        "audio/ogg": ".ogg", "audio/mpeg": ".mp3", "audio/wav": ".wav",
        "application/pdf": ".pdf", "image/gif": ".gif",
    }

    try:
        raw = base64.b64decode(raw_b64)
    except Exception:
        logger.warning("[Adapter] WhatsApp media: invalid base64")
        return

    if not raw:
        return

    mimetype = (raw_media.get("mimetype") or "application/octet-stream").split(";")[0].strip().lower()
    ext = mime_to_ext.get(mimetype) or (mimetypes.guess_extension(mimetype) or ".bin")

    from config.config import get_uploads_dir
    uploads = Path(get_uploads_dir())
    uploads.mkdir(parents=True, exist_ok=True)
    dest = uploads / f"wa_{uuid.uuid4().hex}{ext}"
    dest.write_bytes(raw)
    logger.info(f"[Adapter] Materialized WhatsApp media: {dest}")

    if media_list:
        media_list[-1].file_path = str(dest)
