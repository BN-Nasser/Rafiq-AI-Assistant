"""
protocol.py — Unified Message Protocol for Rafiq Gateway.
Every channel (WhatsApp, Telegram, Discord, etc.) converts its native
format into UnifiedMessage before the Gateway processes it.
"""
import uuid
import logging
from datetime import datetime
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any
from enum import Enum

logger = logging.getLogger(__name__)


class ChannelType(str, Enum):
    WHATSAPP = "whatsapp"
    TELEGRAM = "telegram"
    DISCORD = "discord"
    SLACK = "slack"
    SIGNAL = "signal"
    WEBCHAT = "webchat"
    EMAIL = "email"
    API = "api"


class MediaType(str, Enum):
    IMAGE = "image"
    AUDIO = "audio"
    VIDEO = "video"
    DOCUMENT = "document"
    VOICE = "voice"
    STICKER = "sticker"


@dataclass
class MediaAttachment:
    """Normalized media attachment from any channel."""
    media_type: MediaType
    file_path: Optional[str] = None
    file_id: Optional[str] = None
    raw_data: Optional[bytes] = None
    mimetype: str = ""
    filename: str = ""
    size_bytes: int = 0

    @property
    def is_voice(self) -> bool:
        return self.media_type in (MediaType.VOICE, MediaType.AUDIO)

    @property
    def is_materialized(self) -> bool:
        return self.file_path is not None


@dataclass
class UnifiedMessage:
    """
    The single message format that flows through the entire Rafiq system.
    Every channel adapter produces this; every handler consumes this.
    """
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    channel: ChannelType = ChannelType.API
    sender_id: str = ""
    content: str = ""
    media: List[MediaAttachment] = field(default_factory=list)
    is_voice: bool = False
    session_id: str = ""
    timestamp: datetime = field(default_factory=datetime.utcnow)
    metadata: Dict[str, Any] = field(default_factory=dict)
    reply_to_message_id: Optional[str] = None

    @property
    def has_media(self) -> bool:
        return len(self.media) > 0

    @property
    def channel_name(self) -> str:
        return self.channel.value


@dataclass
class UnifiedResponse:
    """
    The single response format that the Gateway dispatches back to channels.
    """
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    text: str = ""
    media: List[MediaAttachment] = field(default_factory=list)
    voice_path: Optional[str] = None
    attachment_path: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None
    requires_confirmation: bool = False
    confirmation_message: str = ""

    @classmethod
    def from_pipeline_result(cls, result: Dict[str, Any]) -> "UnifiedResponse":
        """Convert a LangGraph pipeline result dict into a UnifiedResponse."""
        from integrations.channel_adapter import _normalize_reply_text

        text = _normalize_reply_text(result.get("chat_reply", ""))
        if text and not text.startswith("[Rafiq]"):
            text = f"[Rafiq]\n{text}"

        return cls(
            text=text,
            voice_path=result.get("voice_reply_path"),
            attachment_path=result.get("attachment") or result.get("report_path_pdf"),
            requires_confirmation=result.get("requires_confirmation", False),
            confirmation_message=result.get("confirmation_message", ""),
        )
