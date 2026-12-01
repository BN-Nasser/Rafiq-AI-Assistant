"""GET /api/memory/graph: the real memory layers as a graph. Read only."""
from fastapi import APIRouter

from utils.memory_graph import build_graph

router = APIRouter(prefix="/api/memory", tags=["memory"])


def _manager():
    from agents.memory_agent.agent import get_memory_manager
    return get_memory_manager()


def _read_layers(manager, limit: int):
    layers = {}
    for key, col in (getattr(manager, "collections", {}) or {}).items():
        try:
            count = col.count()
            got = col.get(limit=limit, include=["documents", "metadatas"])
        except Exception:
            layers[key] = {"count": 0, "items": [], "error": True}
            continue
        ids = got.get("ids") or []
        docs = got.get("documents") or []
        metas = got.get("metadatas") or []
        items = []
        for i, _id in enumerate(ids):
            items.append({"id": _id, "text": docs[i] if i < len(docs) else "",
                          "meta": (metas[i] if i < len(metas) else None) or {}})
        layers[key] = {"count": count, "items": items}
    return layers


@router.get("/graph")
async def memory_graph(limit: int = 24):
    limit = max(1, min(int(limit), 60))
    try:
        layers = _read_layers(_manager(), limit)
    except Exception as e:  # memory not available (not installed / not started)
        return {"live": False, "error": f"{type(e).__name__}: {e}"[:200], "nodes": [], "edges": [],
                "counts": {}, "total": 0, "shown": 0, "truncated": False}
    g = build_graph(layers, max_per_layer=limit)
    g["live"] = True
    return g
