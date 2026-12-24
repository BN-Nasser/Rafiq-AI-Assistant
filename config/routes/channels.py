from pathlib import Path
import json
from fastapi import Request
from fastapi.responses import JSONResponse
from fastapi import APIRouter

from utils.atomic_json import write_json_atomic

router = APIRouter()

def _config_path() -> Path:
    """The config file these endpoints read and write."""
    return Path(__file__).resolve().parent / "config.json"


@router.get("/api/config/channels")
async def get_channels():
    config_path = _config_path()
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
    
    config_path = _config_path()
    config = {}
    if config_path.exists():
        with open(config_path, encoding="utf-8") as f:
            config = json.load(f)

    config["channels"] = new_channels
    # One writer for this, shared with the rest of the app.
    write_json_atomic(config_path, config)
    
    # Reload server or main process would be better, but for now we just save
    return {"status": "success", "channels": new_channels}
