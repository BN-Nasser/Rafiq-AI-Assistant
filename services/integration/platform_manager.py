import asyncio
import os
import subprocess

import httpx
import logging

logger = logging.getLogger(__name__)

COMPANION_MATCH = "desktop_ui"


def _companion_running(timeout: float = 2.0) -> bool:
    """Whether a desktop companion process is running.

    Blocking and bounded: callers await it through asyncio.to_thread, so a slow
    or missing pgrep cannot stall the event loop, and a probe that never answers
    gives up instead of holding the request open.
    """
    try:
        res = subprocess.run(
            ["pgrep", "-f", COMPANION_MATCH], capture_output=True, text=True, timeout=timeout
        )
    except Exception as e:
        logger.warning("Companion probe failed: %s", e)
        return False
    return res.returncode == 0 and bool(res.stdout.strip())

class IntegrationService:
    async def get_all_status(self):
        """Checks actual connection status for all platforms."""
        from dotenv import load_dotenv
        load_dotenv(dotenv_path="config/envs/services.env", override=True)
        
        status = {
            "whatsapp": "disconnected",
            "telegram": "disconnected",
            "gmail": "disconnected",
            "calendar": "disconnected",
            "drive": "disconnected",
            "docs": "disconnected",
            "spotify": "disconnected",
            "mcp": "disconnected",
            "github": "disconnected",
            "notion": "disconnected"
        }

        # 1. WhatsApp (Bridge check)
        wa = await self.get_whatsapp_status()
        if wa.get("status") in ("CONNECTED", "ready"):
            status["whatsapp"] = "connected"

        # 2. Telegram (Token check)
        if os.getenv("TELEGRAM_BOT_TOKEN"):
            status["telegram"] = "connected"

        # 3. Gmail/Calendar (Credentials check)
        token_path = os.path.join("data", "gmail_token.json")
        if os.path.exists(token_path):
            status["gmail"] = "connected"
            # Check for calendar scope in token if possible
            try:
                import json
                with open(token_path, 'r', encoding="utf-8") as f:
                    creds = json.load(f)
                    if any("calendar" in s for s in creds.get("scopes", [])):
                        status["calendar"] = "connected"
            except Exception:
                pass

        # 4. GitHub
        if os.getenv("GITHUB_TOKEN"):
            status["github"] = "connected"

        # 5. Notion (MCP Gateway)
        if os.getenv("NOTION_API_KEY"):
            status["notion"] = "connected"
            status["mcp"] = "connected"

        # 6. Spotify
        if os.getenv("SPOTIFY_CLIENT_ID") or os.getenv("SPOTIFY_ACCESS_TOKEN"):
            status["spotify"] = "connected"

        # 7. Slack
        if os.getenv("SLACK_BOT_TOKEN"):
            status["slack"] = "connected"

        # 8. Discord
        if os.getenv("DISCORD_BOT_TOKEN"):
            status["discord"] = "connected"

        # 9. Home Assistant
        if os.getenv("HASS_TOKEN"):
            status["homeassistant"] = "connected"

        # 10. Airtable
        if os.getenv("AIRTABLE_TOKEN"):
            status["airtable"] = "connected"

        # 11. Linear
        if os.getenv("LINEAR_API_KEY"):
            status["linear"] = "connected"

        # 12. Feishu
        if os.getenv("FEISHU_APP_ID"):
            status["feishu"] = "connected"

        # 13. Desktop Companion Status
        companion_running = await asyncio.to_thread(_companion_running)

        autostart_file = os.path.expanduser("~/.config/autostart/rafiq-desktop.desktop")
        autostart_enabled = os.path.exists(autostart_file)

        status["companion"] = {
            "connected": companion_running,
            "autostart": autostart_enabled
        }

        return status

    async def get_calendar_events(self):
        """Fetches events for the professional calendar UI.

        Returns the tool's own verdict with the events, because an empty list
        means two different things: a calendar with nothing in it, and a read
        that never reached Google. The calendar used to draw both the same way.
        """
        from agents.tools.google.calendar_tool import CalendarTool
        cal = CalendarTool()
        result = cal.get_upcoming_events_result(limit=100)
        if result.get("error"):
            # "Fetched 0 events" was printed whether the calendar was empty or
            # Google was never reached. Say which one it was.
            logger.warning(f"Google Calendar read problem: {result['error']}")
        logger.info(f"Fetched {len(result['events'])} events from Google Calendar")
        return {
            "events": result.get("events") or [],
            "ok": bool(result.get("ok")),
            "configured": bool(result.get("configured", True)),
        }

    async def get_whatsapp_status(self):
        try:
            async with httpx.AsyncClient() as client:
                res = await client.get("http://localhost:3001/status", timeout=2)
                return res.json()
        except Exception:
            return {"status": "error"}

    async def reset_whatsapp(self):
        try:
            async with httpx.AsyncClient() as client:
                res = await client.post("http://localhost:3001/reset", timeout=5)
                return res.json()
        except Exception as e:
            return {"status": "error", "message": str(e)}

    def authenticate_google(self):
        from agents.email_agent.agent import GmailClient
        client = GmailClient()
        client.authenticate()
