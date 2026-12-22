import asyncio
import requests
from datetime import datetime
from agents.memory_agent.agent import get_memory_manager

from fastapi import APIRouter

router = APIRouter()

from core.health import aggregate
from core.retry import CircuitBreaker, retry_call

_whatsapp_breaker = CircuitBreaker(failures=3, cooldown=60.0)


def _mcp_state(server) -> str:
    """What the in-process MCP server can actually do.

    There is no MCP child process: tools are registered in this process. The
    old check polled a _server_process attribute that never existed, so the
    health endpoint reported "error" for a server that was working.
    """
    try:
        tools = getattr(server, "tools", None) or {}
        count = len(tools)
    except Exception:
        return "error"
    return f"ready ({count} tools)" if count else "no_tools"


@router.get("/api/health")
async def health_check():
    """System-wide health check for Rafiq components."""
    from utils.model_router import get_model_router
    from services.mcp.server import mcp_server
    
    health = {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "services": {
            "llm": "unknown",
            "memory": "unknown",
            "whatsapp": "unknown",
            "mcp": "unknown"
        }
    }
    
    # 1. LLM Check
    try:
        router = get_model_router()
        llm = router.get_llm_for_task("chat")
        health["services"]["llm"] = "ready"
    except Exception:
        health["services"]["llm"] = "error"
        health["status"] = "degraded"

    # 2. Memory Check
    try:
        manager = get_memory_manager()
        if manager:
            health["services"]["memory"] = "ready"
    except Exception:
        health["services"]["memory"] = "error"
        health["status"] = "degraded"

    # 3. WhatsApp Bridge Check
    try:
        wa_res = await asyncio.to_thread(
            lambda: _whatsapp_breaker.call(lambda: retry_call(
                lambda: requests.get("http://localhost:3001/status", timeout=2),
                attempts=2, base_delay=0.2)))
        if wa_res.status_code == 200:
            # Only a status the bridge actually reported is reported on: a body
            # without one is unknown, not "connected".
            health["services"]["whatsapp"] = wa_res.json().get("status") or "unknown"
        else:
            health["services"]["whatsapp"] = f"bridge_http_{wa_res.status_code}"
    except Exception:
        health["services"]["whatsapp"] = "not_running"

    # 4. MCP Check
    health["services"]["mcp"] = _mcp_state(mcp_server)
    if health["services"]["mcp"] in ("error", "no_tools"):
        health["status"] = "degraded"

    # Honest aggregation via core: worst component wins, unknown never
    # upgrades to healthy. Legacy fields (status/timestamp/services) kept.
    aggregated = aggregate(health["services"])
    health["components"] = aggregated["components"]
    if aggregated["status"] in ("degraded", "error"):
        health["status"] = aggregated["status"]
    elif health["status"] == "healthy" and aggregated["status"] == "unknown":
        health["status"] = "unknown"
    return health
