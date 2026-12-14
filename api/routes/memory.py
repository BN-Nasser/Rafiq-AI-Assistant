
import asyncio
import logging

from fastapi import APIRouter
from services.memory.vector_store import MemoryService

logger = logging.getLogger("Rafiq.MemoryAPI")

router = APIRouter(prefix="/api/memory", tags=["memory"])
memory_svc = MemoryService()


@router.get("/stats")
async def api_memory_stats():
    """Memory stats for the settings page and the context-usage badge.

    This route is the one FastAPI actually serves for /api/memory/stats
    (config/routes/memory.py defines the same path later, so its richer
    response was never reachable). It now carries the context_usage block
    the badge reads, plus the flat "facts" count the settings page shows.
    """
    stats = memory_svc.get_stats()
    collections = stats.get("collections") or {}
    stats["facts"] = int((collections.get("rafiq_semantic") or {}).get("count", 0) or 0)

    try:
        from config.routes.memory import get_memory_stats as rich_memory_stats
        rich = await asyncio.wait_for(rich_memory_stats(), timeout=6)
        if isinstance(rich, dict) and rich.get("context_usage"):
            stats["context_usage"] = rich["context_usage"]
            stats["context_window"] = rich.get("context_window")
            stats["used_tokens"] = rich.get("used_tokens")
            stats["usage_percent"] = rich.get("usage_percent")
    except Exception as e:
        logger.warning("Context usage unavailable: %s", e)

    return stats

@router.post("/index")
async def index_document(data: dict):
    return memory_svc.index_document(data.get("filepath", ""), data.get("doc_name", ""))

@router.delete("/documents/{doc_id}")
async def delete_document(doc_id: str):
    return {"deleted": memory_svc.delete_document(doc_id)}
