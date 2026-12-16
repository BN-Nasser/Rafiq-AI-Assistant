import asyncio
import requests
from datetime import datetime
from agents.memory_agent.agent import get_memory_manager

from fastapi import APIRouter

router = APIRouter()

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
        wa_res = await asyncio.to_thread(requests.get, "http://localhost:3001/status", timeout=2)
        if wa_res.status_code == 200:
            # Only a status the bridge actually reported is reported on: a body
            # without one is unknown, not "connected".
            health["services"]["whatsapp"] = wa_res.json().get("status") or "unknown"
        else:
            health["services"]["whatsapp"] = f"bridge_http_{wa_res.status_code}"
    except Exception:
        health["services"]["whatsapp"] = "not_running"

    # 4. MCP Check
    try:
        if mcp_server._server_process and mcp_server._server_process.poll() is None:
            health["services"]["mcp"] = "running"
        else:
            health["services"]["mcp"] = "idle"
    except Exception:
        health["services"]["mcp"] = "error"

    return health
