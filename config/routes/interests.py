import logging

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)

router = APIRouter()

@router.get("/api/interests")
def get_interests():
    from agents.scout_agent.tools.source_manager_tool import SourceManagerTool
    sm = SourceManagerTool()
    config = sm.get_interests_config()
    if sm.load_error:
        # The file exists but could not be read, so the defaults would show an
        # empty interest list as if that were what the user had saved.
        logger.warning("interests read failed: %s", sm.load_error)
        return JSONResponse(
            status_code=500,
            content={"status": "error", "error": "Your interests could not be read just now."},
        )
    return config

@router.post("/api/interests")
async def save_interests(request: Request):
    data = await request.json()
    interests = data.get("interests", [])
    max_topics = data.get("max_topics", 20)
    try:
        max_topics = int(max_topics)
    except Exception:
        max_topics = 20
    from agents.scout_agent.tools.source_manager_tool import SourceManagerTool
    sm = SourceManagerTool()
    if not sm.set_interests_config(interests, max_topics):
        # The save returned False: the file was not written, so saying
        # "success" would tell the user their interests were saved when the
        # settings page would still show the old ones.
        reason = sm.load_error or "the sources file could not be written"
        return JSONResponse(
            status_code=500,
            content={"status": "error", "error": f"Interests were not saved: {reason}"},
        )
    return {"status": "success", "interests": interests, "max_topics": max_topics}
