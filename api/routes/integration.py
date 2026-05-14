
from fastapi import APIRouter, BackgroundTasks
from services.integration.platform_manager import IntegrationService

router = APIRouter(prefix="/api/integrations", tags=["integrations"])
integ_svc = IntegrationService()

@router.get("/status")
async def api_integrations_status():
    return await integ_svc.get_all_status()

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
    """Saves credentials for a specific platform to services.env."""
    try:
        for key, value in update.config.items():
            update_env_variable(key, value)
        return {"status": "success", "message": f"Configuration for {update.platform} updated."}
    except Exception as e:
        return {"status": "error", "message": str(e)}

@router.get("/google/login")
async def api_integrations_google_login():
    return RedirectResponse(url="/api/gmail/auth")

@router.get("/calendar/events")
async def api_integrations_calendar_events():
    return await integ_svc.get_calendar_events()
