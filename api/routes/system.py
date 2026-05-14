
from fastapi import APIRouter
from utils.model_router import get_model_router

router = APIRouter(prefix="/api/system", tags=["system"])

@router.get("/models/status")
async def api_models_status():
    return get_model_router().get_current_status()

@router.get("/models/providers")
async def api_models_providers():
    from utils.model_router import SUPPORTED_API_PROVIDERS
    return SUPPORTED_API_PROVIDERS
