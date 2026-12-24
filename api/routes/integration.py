

import asyncio
import logging
import os
import subprocess

from fastapi import APIRouter, BackgroundTasks
from fastapi.responses import JSONResponse
from services.integration.platform_manager import IntegrationService

logger = logging.getLogger("Rafiq.IntegrationsAPI")

router = APIRouter(prefix="/api/integrations", tags=["integrations"])
integ_svc = IntegrationService()

_SERVICES = ("google", "notion", "telegram", "whatsapp", "github")


def merge_integration_status(flat: dict, rich: dict, companion: dict) -> dict:
    """One status document that satisfies both pages that read it.

    connections.js wants {service: {connected: bool}}. The older flat shape,
    {service: {enabled: bool, status: 'connected'|'disconnected'}}, is still
    produced because it is a stable part of the response; its only UI reader
    was the deleted settings page. The flat map from IntegrationService is kept
    under "services" for anything else.
    """
    flat = flat or {}
    rich = rich or {}

    def connected_for(name: str) -> bool:
        entry = rich.get(name)
        if isinstance(entry, dict) and "connected" in entry:
            return bool(entry.get("connected"))
        if name == "google":
            return flat.get("gmail") == "connected" or flat.get("calendar") == "connected"
        return flat.get(name) == "connected"

    out = {}
    for name in _SERVICES:
        connected = connected_for(name)
        entry = {
            "connected": connected,
            "enabled": True,
            "status": "connected" if connected else "disconnected",
        }
        rich_entry = rich.get(name)
        if isinstance(rich_entry, dict):
            for key, value in rich_entry.items():
                if key not in entry:
                    entry[key] = value
        out[name] = entry

    out["companion"] = {
        "connected": bool((companion or {}).get("connected")),
        "enabled": True,
        "status": "connected" if (companion or {}).get("connected") else "disconnected",
        "autostart": bool((companion or {}).get("autostart")),
    }
    out["services"] = flat
    return out


def _companion_state() -> dict:
    """Whether the desktop companion is running and whether it starts on login."""
    running = False
    try:
        res = subprocess.run(["pgrep", "-f", "desktop_ui"], capture_output=True, text=True, timeout=2)
        running = res.returncode == 0 and bool(res.stdout.strip())
    except Exception:
        running = False
    autostart = os.path.exists(os.path.expanduser("~/.config/autostart/rafiq-desktop.desktop"))
    return {"connected": running, "autostart": autostart}


@router.get("/status")
async def api_integrations_status():
    try:
        flat = await integ_svc.get_all_status()
    except Exception as e:
        logger.warning("Integration service status failed: %s", e)
        flat = {}

    rich = {}
    try:
        from config.routes.integrations import get_integrations_status as rich_status
        rich = await rich_status()
    except Exception as e:
        logger.warning("Detailed integration status failed: %s", e)

    # pgrep is a blocking subprocess; keep it off the event loop so a status
    # poll cannot stall every other request while it runs.
    companion = await asyncio.to_thread(_companion_state)
    return merge_integration_status(flat, rich, companion)

@router.get("/whatsapp/qr")
async def api_integrations_whatsapp_qr():
    return await integ_svc.get_whatsapp_status()

@router.post("/whatsapp/reset")
async def api_integrations_whatsapp_reset():
    return await integ_svc.reset_whatsapp()

from fastapi.responses import RedirectResponse

from pydantic import BaseModel
from typing import Dict
from utils.config_manager import update_env_variable

class ConfigUpdate(BaseModel):
    platform: str
    config: Dict[str, str]

@router.post("/save-config")
async def api_integrations_save_config(update: ConfigUpdate):
    """Saves credentials for a specific platform to services.env.

    All the keys go in one write. Writing them one by one meant a failure on a
    later key left the earlier ones saved, while the reply said only "error" -
    the page could not tell a half-saved configuration from a failed one. The
    exception text is not sent back: it is a credential file.
    """
    from utils.env_store import write_values

    try:
        written = write_values(dict(update.config or {}))
    except (ValueError, OSError) as e:
        logger.error(
            "Integration config for %s was not saved (error category: %s)",
            update.platform, type(e).__name__,
        )
        return {"status": "error", "message": "The configuration was not saved."}

    return {
        "status": "success",
        "message": f"Configuration for {update.platform} updated.",
        "saved": list(written),
    }

@router.get("/google/login")
async def api_integrations_google_login():
    return RedirectResponse(url="/api/gmail/auth")

@router.get("/calendar/events")
async def api_integrations_calendar_events():
    result = await integ_svc.get_calendar_events()
    if not result.get("ok"):
        # The calendar UI reads a list as real events, so a failed read must not
        # come back as one: it drew a month with nothing in it. The code says
        # which failure it was; no error text reaches the browser.
        return JSONResponse(status_code=502, content={
            "error": "calendar_read_failed" if result.get("configured", True) else "calendar_not_connected",
        })
    return result.get("events") or []
