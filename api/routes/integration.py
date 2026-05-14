
from fastapi import APIRouter, BackgroundTasks
from services.integration.platform_manager import IntegrationService

router = APIRouter(prefix="/api/integrations", tags=["integrations"])
integ_svc = IntegrationService()

@router.get("/whatsapp/qr")
async def api_integrations_whatsapp_qr():
    return await integ_svc.get_whatsapp_status()

@router.post("/whatsapp/reset")
async def api_integrations_whatsapp_reset():
    return await integ_svc.reset_whatsapp()

@router.post("/google/login")
async def api_integrations_google_login(background_tasks: BackgroundTasks):
    background_tasks.add_task(integ_svc.authenticate_google)
    return {"status": "started", "message": "Google Login flow started."}
