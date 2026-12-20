"""POST /api/memory/maintenance/preview and /run: Purge and Compact, with a preview first."""
import logging
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from utils import memory_maintenance as mm

logger = logging.getLogger("Rafiq.MemoryMaintenance")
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
        # The provider's own text can quote the memory it was reading, so only
        # its category goes to the log and the user gets a fixed sentence.
        logger.error(
            "memory maintenance: %s could not read memory (error category: %s)",
            body.action, type(e).__name__,
        )
        return _err(
            "memory_unavailable",
            "The memory store did not answer. Nothing was changed.",
            503,
        )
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
        # The provider's own text can quote the memory it was reading, so only
        # its category goes to the log and the user gets a fixed sentence.
        logger.error(
            "memory maintenance: %s could not read memory (error category: %s)",
            body.action, type(e).__name__,
        )
        return _err(
            "memory_unavailable",
            "The memory store did not answer. Nothing was changed.",
            503,
        )
    why = mm.check_token(body.action, hits, body.token)
    if why == "memory_changed":
        return _err("memory_changed", "Memory changed. Preview again.", 409)
    if why:
        return _err(why, "Preview again.", 400)
    removed = {}
    order = list(hits.keys())
    for pos, key in enumerate(order):
        ids = [i["id"] for i in hits[key]]
        if not ids:
            continue
        try:
            m.collections[key].delete(ids=ids)
        except Exception as e:
            # Stop here: after one layer fails the store is in an unknown state,
            # so the layers after it are not touched. The exception text is not
            # sent back and not logged with a traceback - both can quote the
            # memory the call was working on - but the answer still says exactly
            # what is known: what was removed, which layer failed with an
            # uncertain outcome, and what was never tried.
            logger.error(
                "memory maintenance: delete failed for layer %s (error category: %s)",
                key, type(e).__name__,
            )
            return JSONResponse(
                {
                    "action": body.action,
                    "status": "partial",
                    "removed": sum(removed.values()),
                    "per_layer": removed,
                    "failed": {"layer": key, "outcome": "uncertain"},
                    "not_attempted": [k for k in order[pos + 1:] if hits.get(k)],
                },
                status_code=500,
            )
        removed[key] = len(ids)

    return {
        "action": body.action,
        "removed": sum(removed.values()),
        "per_layer": removed,
    }
