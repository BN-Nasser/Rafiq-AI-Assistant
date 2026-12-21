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
        # The generator's exception can quote the request it was rendering, so
        # only the category is logged and the user gets a fixed sentence.
        logger.error("Presentation preview failed (error category: %s)", type(e).__name__)
        return JSONResponse(
            status_code=500,
            content={"error": "The presentation could not be built. Nothing was saved."},
        )

@router.post("/api/presentation/render")
async def presentation_render(req: PresentationRenderRequest):
    try:
        from agents.presentation_agent.agent import PresentationAgent
        agent = PresentationAgent()
        result = agent.render_final(req.slides_json, req.template, req.export_format)
        return result
    except Exception as e:
        logger.error("Presentation render failed (error category: %s)", type(e).__name__)
        # No "nothing was saved" here: a render can fail after MarpTool wrote a
        # temp markdown, or after marp wrote part of the output, so the reply
        # says only what is certain.
        return JSONResponse(
            status_code=500,
            content={"error": "The presentation could not be rendered."},
        )

@router.get("/api/presentation/download/{filename}")
async def presentation_download(filename: str):
    from fastapi.responses import FileResponse
    import os
    # Ask the generator where it writes; the old path pointed inside config/.
    from agents.presentation_agent.core import PresentationCore
    safe_name = os.path.basename(filename)
    file_path = str(PresentationCore().get_output_path(safe_name))
    if safe_name and os.path.exists(file_path):
        return FileResponse(file_path)
    return JSONResponse(status_code=404, content={"error": "File not found"})

# Mount Static UI
