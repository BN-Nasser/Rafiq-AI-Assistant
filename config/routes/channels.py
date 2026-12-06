from pathlib import Path
import json
from fastapi import Request
from fastapi.responses import JSONResponse

from fastapi import APIRouter

router = APIRouter()

@router.get("/api/config/channels")
async def get_channels():
    from pathlib import Path
    config_path = Path(__file__).resolve().parent / "config.json"
    config = {}
    if config_path.exists():
        with open(config_path, encoding="utf-8") as f:
            config = json.load(f)
    return config.get("channels", {})

@router.post("/api/config/channels")
async def update_channels(request: Request):
    data = await request.json()
    new_channels = data.get("channels")
    if not new_channels:
        return JSONResponse(status_code=400, content={"error": "No channels provided"})
    
    from pathlib import Path
    config_path = Path(__file__).resolve().parent / "config.json"
    config = {}
    if config_path.exists():
        with open(config_path, encoding="utf-8") as f:
            config = json.load(f)
    
    config["channels"] = new_channels
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2)
    
    # Reload server or main process would be better, but for now we just save
    return {"status": "success", "channels": new_channels}
