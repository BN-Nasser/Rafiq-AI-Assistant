"""Progress as the engine actually holds it, for the Growth tab.

The tab used to show fixed numbers. This route reports what the engine has: the
XP it counted, the level that XP implies, how far into the current level that
is, how many messages it has counted and which achievements it holds. The bar in
the tab is drawn from these numbers, so it cannot drift from the level.

Read-only: nothing here adds XP or writes the file.
"""
from fastapi import APIRouter

router = APIRouter(prefix="/api/gamification", tags=["gamification"])

# The engine's own rule: one level per 1,000 XP.
XP_PER_LEVEL = 1000


@router.get("/status")
async def api_gamification_status():
    from services.gamification.engine import gamification_engine as engine

    state = getattr(engine, "state", None) or {}
    try:
        xp = int(state.get("xp", 0) or 0)
    except (TypeError, ValueError):
        xp = 0
    if xp < 0:
        xp = 0
    try:
        stored_level = int(state.get("level", 1) or 1)
    except (TypeError, ValueError):
        stored_level = 1
    # The level follows the XP, so a stale stored level cannot disagree with the
    # bar drawn next to it.
    level = max(stored_level, xp // XP_PER_LEVEL + 1)

    achievements = state.get("achievements") or []
    names = [
        str(a.get("name"))
        for a in achievements
        if isinstance(a, dict) and a.get("name")
    ]
    stats = state.get("stats") or {}
    try:
        messages = int(stats.get("messages", 0) or 0)
    except (TypeError, ValueError):
        messages = 0

    try:
        warning = engine.storage_warning() or ""
    except Exception:
        warning = ""

    return {
        "xp": xp,
        "level": level,
        "xp_into_level": xp % XP_PER_LEVEL,
        "xp_per_level": XP_PER_LEVEL,
        "messages": max(0, messages),
        "achievements": {"count": len(names), "names": names},
        "stored": not warning,
        "storage_warning": warning,
    }
