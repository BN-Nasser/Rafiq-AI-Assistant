"""
gateway.py — Rafiq Unified Gateway.
The single entry point for ALL messages from ALL channels.
Handles: security → session → pipeline → dispatch.
"""
import os
import asyncio
import logging
from typing import Dict, Any, Optional

from integrations.gateway.protocol import (
    UnifiedMessage, UnifiedResponse, ChannelType,
)
from integrations.gateway.session import SessionManager, SessionTrust
from integrations.gateway.security import SecurityGuard

logger = logging.getLogger(__name__)


class RafiqGateway:
    """
    Central Gateway — the brain of Rafiq's messaging infrastructure.
    
    Flow:
    1. Channel adapter converts native message → UnifiedMessage
    2. Gateway.handle(message) is called
    3. Security check (rate limit + authorization + DM pairing)
    4. Session lookup/create
    5. Voice transcription (if voice message)
    6. Route to LangGraph pipeline
    7. Convert pipeline result → UnifiedResponse
    8. Dispatch response back to the originating channel
    """

    def __init__(self, config: dict):
        self.config = config
        self.security = SecurityGuard(config)
        self.sessions = SessionManager(
            owner_ids=self.security._owner_ids
        )
        self._channels: Dict[str, Any] = {}  # channel_name -> channel dispatcher
        self._pipeline = None
        logger.info("[Gateway] Initialized")

    def register_channel(self, name: str, dispatcher):
        """Register a channel's response dispatcher."""
        self._channels[name] = dispatcher
        logger.info(f"[Gateway] Registered channel: {name}")

    async def handle(self, message: UnifiedMessage) -> Optional[UnifiedResponse]:
        """
        Main entry point — process a message from any channel.
        Returns UnifiedResponse or None if blocked.
        """
        channel_name = message.channel_name
        sender_id = message.sender_id

        # 1. Security check
        allowed, reason = self.security.check_access(channel_name, sender_id)
        if not allowed:
            if reason.startswith("pairing:"):
                code = reason.split(":", 1)[1]
                pairing_msg = (
                    f"مرحباً! أنا رفيق — مساعد ذكي خاص.\n"
                    f"للتواصل معي، أرسل رمز الاقتران التالي للمالك:\n"
                    f"🔑 الرمز: {code}"
                )
                response = UnifiedResponse(text=pairing_msg)
                await self._dispatch(channel_name, sender_id, response)
                return response
            elif reason == "rate_limited":
                logger.warning("[Gateway] Rate limited on %s", channel_name)
                return None
            else:
                logger.warning("[Gateway] Unauthorized on %s (%s)", channel_name, reason)
                return None

        # 2. Session management
        session = self.sessions.get_or_create(channel_name, sender_id)
        if session.trust == SessionTrust.BLOCKED:
            return None

        # 3. Send typing indicator
        await self._send_typing(channel_name, sender_id)

        # 4. Handle voice input
        if message.is_voice and message.has_media:
            await self._transcribe_voice(message)

        # 5. Process through pipeline
        try:
            result = await self._run_pipeline(message, session)
            response = UnifiedResponse.from_pipeline_result(result)
        except Exception as e:
            logger.error(f"[Gateway] Pipeline error: {e}", exc_info=True)
            response = UnifiedResponse(
                text="[Rafiq]\nعذراً، حدث خطأ أثناء معالجة طلبك. يرجى المحاولة مرة أخرى.",
                error=str(e),
            )

        # 6. Handle voice output
        if message.is_voice and response.text:
            await self._synthesize_voice(response, result)

        # 7. Dispatch response back to the channel
        await self._dispatch(channel_name, sender_id, response)

        logger.info(
            "[Gateway] %s → replied (%d characters)",
            channel_name,
            len(response.text or ""),
        )
        return response

    async def _run_pipeline(self, message: UnifiedMessage, session) -> Dict[str, Any]:
        """Run the LangGraph pipeline."""
        from graph.state_factory import create_initial_state
        from graph.pipeline import get_pipeline

        uploaded_files = []
        has_files = message.has_media
        for media in message.media:
            if media.file_path:
                uploaded_files.append(media.file_path)
            elif media.file_id:
                uploaded_files.append({"type": media.media_type.value, "file_id": media.file_id})

        pipeline = get_pipeline()
        initial_state = create_initial_state(
            user_input=message.content,
            sender_id=message.sender_id,
            channel=message.channel_name,
            has_files=has_files,
            uploaded_files=uploaded_files,
            is_voice_call=message.is_voice
        )
        return await pipeline.ainvoke(initial_state)

    async def _transcribe_voice(self, message: UnifiedMessage):
        """Transcribe voice media to text."""
        try:
            from agents.tools.voice.stt import transcribe_audio
            for media in message.media:
                if media.is_voice and media.file_path:
                    text = transcribe_audio(media.file_path)
                    if text and not text.startswith("Error"):
                        message.content = text
                        logger.info(
                            "[Gateway] Voice note transcribed (%d characters)",
                            len(text or ""),
                        )
                        return
        except Exception as e:
            logger.error(f"[Gateway] Voice transcription failed: {e}")

    async def _synthesize_voice(self, response: UnifiedResponse, state: Dict[str, Any] = None):
        """Generate voice reply."""
        try:
            import uuid as _uuid
            from agents.tools.voice.tts import text_to_speech, usable_audio
            voice_path = f"data/reports/reply_{_uuid.uuid4().hex}.mp3"
            pref_voice = state.get("preferred_voice", "default") if state else "default"
            saved = await text_to_speech(response.text, voice_path, voice_profile=pref_voice)
            ready = usable_audio(saved)
            if ready:
                response.voice_path = ready
        except Exception as e:
            logger.error(f"[Gateway] TTS failed: {e}")

    async def _send_typing(self, channel: str, sender_id: str):
        """Send typing indicator to the channel."""
        try:
            from integrations.channel_adapter import send_typing
            await send_typing(channel, sender_id)
        except Exception as e:
            logger.debug(f"[Gateway] Typing indicator failed: {e}")

    async def _dispatch(self, channel: str, sender_id: str, response: UnifiedResponse):
        """Dispatch response back to the originating channel."""
        try:
            from integrations.channel_adapter import send_response
            result_dict = {
                "chat_reply": response.text,
                "voice_reply_path": response.voice_path,
                "attachment": response.attachment_path,
            }
            if response.requires_confirmation:
                result_dict["requires_confirmation"] = True
                result_dict["confirmation_message"] = response.confirmation_message
            await send_response(result_dict, channel, sender_id)
        except Exception as e:
            logger.error(f"[Gateway] Dispatch to {channel} failed: {e}")

    def approve_pairing(self, channel: str, code: str) -> Optional[str]:
        """Approve a DM pairing code. Returns sender_id if successful."""
        sender_id = self.security.dm_pairing.approve_code(channel, code)
        if sender_id:
            self.sessions.approve(channel, sender_id)
        return sender_id

    def get_status(self) -> Dict[str, Any]:
        """Get gateway status for monitoring."""
        return {
            "active_sessions": self.sessions.active_count(),
            "registered_channels": list(self._channels.keys()),
            "sessions": [
                {
                    "id": s.id,
                    "channel": s.channel,
                    "trust": s.trust.value,
                    "messages": s.message_count,
                }
                for s in self.sessions.list_active()
            ],
        }


# Singleton gateway instance
_gateway_instance: Optional[RafiqGateway] = None


def get_gateway(config: Optional[dict] = None) -> RafiqGateway:
    """Get or create the singleton gateway instance."""
    global _gateway_instance
    if _gateway_instance is None:
        if config is None:
            import json
            from pathlib import Path
            config_path = Path(__file__).resolve().parent.parent.parent / "config" / "config.json"
            if config_path.exists():
                with open(config_path, encoding="utf-8") as f:
                    config = json.load(f)
            else:
                config = {}
        _gateway_instance = RafiqGateway(config)
    return _gateway_instance
