"""
agents/meeting_agent/tools/live_join.py — Live Meeting Join Orchestrator.

Provides a unified interface for joining live meetings across platforms
(Jitsi, Google Meet, Zoom) using the JitsiBot or browser fallback.
"""
import asyncio
import logging
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)


class MeetingLiveJoin:
    """
    Unified live meeting joiner.
    
    Supported platforms:
    - Jitsi (native bot via JitsiBot — headless Chromium)
    - Google Meet / Zoom (browser fallback via computer_use_agent)
    """

    async def join_meeting(self, url: str, platform: str = "auto") -> Dict[str, Any]:
        """
        Join a meeting by URL.
        
        Args:
            url: Meeting URL (Jitsi, Meet, Zoom)
            platform: "jitsi", "google_meet", "zoom", or "auto" (detect from URL)
        
        Returns:
            Session info dict with status, session_id, etc.
        """
        if platform == "auto":
            platform = self._detect_platform(url)

        logger.info(f"[LiveJoin] Joining {platform} meeting: {url}")

        if platform == "jitsi":
            return await self._join_jitsi(url)
        else:
            return await self._join_browser_fallback(url, platform)

    async def leave_meeting(self, analyze: bool = True) -> Dict[str, Any]:
        """Leave the current meeting and optionally analyze the recording."""
        try:
            from agents.tools.jitsi.bot import get_jitsi_bot
            bot = get_jitsi_bot()
            if bot.is_active:
                return await bot.leave(analyze=analyze)
        except Exception as e:
            logger.error(f"[LiveJoin] Leave error: {e}")
        return {"error": "No active meeting to leave"}

    def get_status(self) -> Dict[str, Any]:
        """Get current meeting status."""
        try:
            from agents.tools.jitsi.bot import get_jitsi_bot
            return get_jitsi_bot().get_status()
        except Exception:
            return {"state": "idle", "active": False}

    # ── Internal ──────────────────────────────────────────────────────────────

    async def _join_jitsi(self, url: str) -> Dict[str, Any]:
        """Join via native JitsiBot (headless Chromium + WebRTC recording)."""
        try:
            from agents.tools.jitsi.bot import get_jitsi_bot
            bot = get_jitsi_bot()
            session = await bot.join(url)
            return {
                "status": "joined",
                "platform": "jitsi",
                "session_id": session.session_id,
                "room_url": url,
                "recording": True,
                "message": f"✅ رفيق دخل اجتماع Jitsi وبدأ التسجيل",
            }
        except Exception as e:
            logger.error(f"[LiveJoin] Jitsi join failed: {e}")
            return {"status": "error", "platform": "jitsi", "error": str(e)}

    async def _join_browser_fallback(self, url: str, platform: str) -> Dict[str, Any]:
        """Fallback: use computer_use_agent browser to navigate to meeting URL."""
        try:
            from agents.computer_use_agent.tools.browser import run_browser
            result = run_browser(action="navigate", url=url)
            return {
                "status": "opened",
                "platform": platform,
                "url": url,
                "recording": False,
                "message": f"تم فتح رابط الاجتماع في المتصفح. التسجيل التلقائي غير متاح لـ {platform}.",
                "browser_result": str(result)[:200],
            }
        except Exception as e:
            return {"status": "error", "platform": platform, "error": str(e)}

    @staticmethod
    def _detect_platform(url: str) -> str:
        """Auto-detect platform from URL."""
        url_lower = url.lower()
        if "jit.si" in url_lower or "jitsi" in url_lower:
            return "jitsi"
        elif "meet.google" in url_lower:
            return "google_meet"
        elif "zoom.us" in url_lower:
            return "zoom"
        else:
            # Default to Jitsi for unknown URLs (most flexible)
            return "jitsi"


# Singleton instance
meeting_live_join = MeetingLiveJoin()
