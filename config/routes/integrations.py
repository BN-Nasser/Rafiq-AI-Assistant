import asyncio
import os
import requests
from pathlib import Path
import json
from fastapi import Request
from fastapi.responses import JSONResponse

from fastapi import APIRouter

router = APIRouter()

@router.get("/api/integrations/status")
async def get_integrations_status():
    """Checks connection status for all external services."""
    BASE_DIR = Path(__file__).resolve().parent.parent
    SERVICES_ENV = BASE_DIR / "config" / "envs" / "services.env"
    
    # Ensure env variables are loaded from the latest services.env
    if SERVICES_ENV.exists():
        with open(SERVICES_ENV, "r", encoding="utf-8") as f:
            for line in f:
                if "=" in line:
                    p = line.strip().split("=", 1)
                    if len(p) == 2: os.environ[p[0]] = p[1]

    status = {
        "google": {"connected": False, "scopes": [], "expiry": None},
        "notion": {"connected": False, "database": None},
        "telegram": {"connected": False},
        "whatsapp": {"connected": False},
        "github": {"connected": False}
    }
    
    # 1. Check Google
    token_path = BASE_DIR / "data" / "gmail_token.json"
    if token_path.exists():
        try:
            with open(token_path, 'r', encoding="utf-8") as f:
                creds = json.load(f)
            status["google"]["connected"] = True
            status["google"]["scopes"] = creds.get("scopes", [])
            status["google"]["expiry"] = creds.get("expiry")
            status["google"]["has_calendar"] = any("calendar" in s for s in status["google"]["scopes"])
        except Exception as e:
            print(f"[Debug] Google status check failed: {e}")

    # 2. Check Notion
    notion_key = os.environ.get("NOTION_API_KEY")
    notion_db = os.environ.get("NOTION_DATABASE_ID")
    
    if notion_key and len(notion_key) > 10:
        status["notion"]["connected"] = True
        if notion_db:
            try:
                import requests
                url = f"https://api.notion.com/v1/databases/{notion_db}"
                headers = {
                    "Authorization": f"Bearer {notion_key}",
                    "Notion-Version": "2022-06-28"
                }
                resp = await asyncio.to_thread(requests.get, url, headers=headers, timeout=5)
                if resp.status_code == 200:
                    db_data = resp.json()
                    title_list = db_data.get("title", [])
                    status["notion"]["database"] = title_list[0].get("plain_text", "Untitled") if title_list else "Database Found"
            except Exception as e:
                pass

    # 3. Check Telegram
    tg_token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if tg_token and len(tg_token) > 10:
        status["telegram"]["connected"] = True

    # 4. Check WhatsApp (Live Status)
    wa_session = BASE_DIR / "integrations" / "whatsapp" / ".wwebjs_auth"
    if wa_session.exists():
        status["whatsapp"]["connected"] = True
        
        # Verify with live bridge if possible
        try:
            import httpx
            # Run sync because we are in async endpoint but let's use httpx.AsyncClient safely
            async with httpx.AsyncClient() as client:
                res = await client.get("http://localhost:3001/status", timeout=1.0)
                wa_data = res.json()
                if wa_data.get("status") != "ready":
                    status["whatsapp"]["connected"] = False
        except Exception:
            pass

    # 5. Check GitHub
    gh_token = os.environ.get("GITHUB_TOKEN")
    if gh_token and len(gh_token) > 10:
        status["github"]["connected"] = True

    return status

SETUP_FIELDS = {
    "notion": {"apiKey": "NOTION_API_KEY", "databaseId": "NOTION_DATABASE_ID"},
    "telegram": {"botToken": "TELEGRAM_BOT_TOKEN"},
    "github": {"token": "GITHUB_TOKEN"},
}
REQUIRED_SETUP_FIELDS = {"notion": ("apiKey",), "telegram": ("botToken",), "github": ("token",)}


@router.post("/api/integrations/setup")
async def setup_integration(request: Request):
    """Save integration credentials to services.env (the file the app loads)."""
    data = await request.json()
    service = str(data.get("service") or "").strip()
    creds = data.get("credentials") or {}

    if not service:
        return JSONResponse(status_code=400, content={"error": "Service name is required"})

    fields = SETUP_FIELDS.get(service)
    if not fields:
        supported = ", ".join(sorted(SETUP_FIELDS))
        return JSONResponse(status_code=400, content={
            "error": f"Unknown service '{service}'. Supported: {supported}.",
        })

    missing = [f for f in REQUIRED_SETUP_FIELDS[service] if not str(creds.get(f) or "").strip()]
    if missing:
        return JSONResponse(status_code=400, content={
            "error": f"Missing required field(s) for {service}: {', '.join(missing)}",
        })

    updates = {
        env_key: str(creds[field]).strip()
        for field, env_key in fields.items()
        if str(creds.get(field) or "").strip()
    }

    from utils.env_store import write_values

    try:
        written = write_values(updates)
    except (ValueError, OSError) as e:
        return JSONResponse(status_code=500, content={
            "status": "error",
            "error": f"Could not save credentials: {e}",
        })

    return {
        "status": "success",
        "message": f"Integration {service} configured successfully",
        "saved": written,
    }
