from fastapi import Request
from fastapi.responses import JSONResponse

from fastapi import APIRouter

router = APIRouter()

@router.get("/api/interests")
def get_interests():
    from agents.scout_agent.tools.source_manager_tool import SourceManagerTool
    sm = SourceManagerTool()
    return sm.get_interests_config()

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
