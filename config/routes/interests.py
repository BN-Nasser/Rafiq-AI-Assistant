from fastapi import Request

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
    sm.set_interests_config(interests, max_topics)
    return {"status": "success", "interests": interests, "max_topics": max_topics}
