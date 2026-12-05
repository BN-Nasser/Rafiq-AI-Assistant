import logging
import os
from fastapi.responses import JSONResponse, FileResponse

logger = logging.getLogger("Rafiq.Server")

from fastapi import APIRouter

router = APIRouter()

from pydantic import BaseModel
class PresentationPreviewRequest(BaseModel):
    user_request: str

class PresentationRenderRequest(BaseModel):
    slides_json: dict
    template: str
    export_format: str

@router.post("/api/presentation/preview")
async def presentation_preview(req: PresentationPreviewRequest):
    try:
        from agents.presentation_agent.agent import PresentationAgent
        agent = PresentationAgent()
        result = await agent.generate_presentation(req.user_request)
        return result
    except Exception as e:
        logger.error(f"Presentation preview error: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})

@router.post("/api/presentation/render")
async def presentation_render(req: PresentationRenderRequest):
    try:
        from agents.presentation_agent.agent import PresentationAgent
        agent = PresentationAgent()
        result = agent.render_final(req.slides_json, req.template, req.export_format)
        return result
    except Exception as e:
        logger.error(f"Presentation render error: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})

@router.get("/api/presentation/download/{filename}")
async def presentation_download(filename: str):
    from fastapi.responses import FileResponse
    import os
    base_dir = os.path.dirname(os.path.dirname(__file__))
    file_path = os.path.join(base_dir, "outputs", "presentations", filename)
    if os.path.exists(file_path):
        return FileResponse(file_path)
    return JSONResponse(status_code=404, content={"error": "File not found"})

# Mount Static UI
