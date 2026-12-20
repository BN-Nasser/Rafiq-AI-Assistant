"""POST /api/memory/maintenance/preview and /run: Purge and Compact, with a preview first."""
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from utils import memory_maintenance as mm

router = APIRouter(prefix="/api/memory/maintenance", tags=["memory"])
READ_LIMIT = 5000


class Preview(BaseModel):
    action: str


class Run(BaseModel):
    action: str
    token: str


def _manager():
    from agents.memory_agent.agent import get_memory_manager
    return get_memory_manager()


def _ttls():
    from agents.memory_agent.tools.collections import COLLECTIONS
    return {k: v.get("ttl_days") for k, v in COLLECTIONS.items()}


def _read(manager):
    layers, totals = {}, {}
    for key, col in (getattr(manager, "collections", {}) or {}).items():
        got = col.get(limit=READ_LIMIT, include=["documents", "metadatas"])
        ids, docs, metas = got.get("ids") or [], got.get("documents") or [], got.get("metadatas") or []
        layers[key] = [{"id": _id, "text": docs[i] if i < len(docs) else "",
                        "meta": (metas[i] if i < len(metas) else None) or {}} for i, _id in enumerate(ids)]
        totals[key] = len(ids)
    return layers, totals


def _err(code, detail, status):
    return JSONResponse({"error": code, "detail": detail}, status_code=status)


@router.post("/preview")
async def preview(body: Preview):
    if body.action not in ("purge", "compact"):
        return _err("bad_action", "action must be purge or compact", 400)
    try:
        m = _manager()
        layers, totals = _read(m)
        hits = mm.plan(body.action, layers, _ttls())
    except Exception as e:
        return _err("memory_unavailable", f"{type(e).__name__}: {e}"[:200], 503)
    return mm.make_preview(body.action, hits, totals)


@router.post("/run")
async def run(body: Run):
    if body.action not in ("purge", "compact"):
        return _err("bad_action", "action must be purge or compact", 400)
    try:
        m = _manager()
        layers, _ = _read(m)
        hits = mm.plan(body.action, layers, _ttls())
    except Exception as e:
        return _err("memory_unavailable", f"{type(e).__name__}: {e}"[:200], 503)
    why = mm.check_token(body.action, hits, body.token)
    if why == "memory_changed":
        return _err("memory_changed", "Memory changed. Preview again.", 409)
    if why:
        return _err(why, "Preview again.", 400)
    removed = {}
    errors = {}
    for key, items in hits.items():
        ids = [i["id"] for i in items]
        if not ids:
            continue
        try:
            m.collections[key].delete(ids=ids)
        except Exception as e:
            # One layer failing must not stop the others, and it must not be
            # reported as a clean run: the user needs to know which layers were
            # actually emptied and which were not.
            errors[key] = f"{type(e).__name__}: {e}"[:200]
            continue
        removed[key] = len(ids)

    result = {
        "action": body.action,
        "removed": sum(removed.values()),
        "per_layer": removed,
    }
    if errors:
        result["status"] = "partial"
        result["errors"] = errors
        return JSONResponse(result, status_code=500)
    return result
