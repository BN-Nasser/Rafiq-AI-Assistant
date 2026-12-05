from fastapi import Request
from fastapi.responses import JSONResponse

from fastapi import APIRouter

router = APIRouter()

@router.get("/api/gateway/status")
async def gateway_status():
    """Get Gateway status including active sessions and channels."""
    from integrations.gateway.gateway import get_gateway
    gw = get_gateway()
    return gw.get_status()

@router.post("/api/gateway/approve")
async def gateway_approve_pairing(request: Request):
    """Approve a DM pairing code."""
    data = await request.json()
    channel = data.get("channel", "")
    code = data.get("code", "")
    if not channel or not code:
        return JSONResponse(status_code=400, content={"error": "channel and code required"})
    from integrations.gateway.gateway import get_gateway
    gw = get_gateway()
    sender_id = gw.approve_pairing(channel, code)
    if sender_id:
        return {"status": "approved", "sender_id": sender_id}
    return JSONResponse(status_code=404, content={"error": "Invalid or expired code"})

@router.get("/api/gateway/sessions")
async def gateway_sessions():
    """List all active sessions."""
    from integrations.gateway.gateway import get_gateway
    gw = get_gateway()
    return {"sessions": [
        {"id": s.id, "channel": s.channel, "trust": s.trust.value,
         "messages": s.message_count, "last_active": s.last_active}
        for s in gw.sessions.list_active()
    ]}
