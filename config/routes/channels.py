from pathlib import Path
import json
import os
import tempfile
from fastapi import Request
from fastapi.responses import JSONResponse

from fastapi import APIRouter

router = APIRouter()

def _config_path() -> Path:
    """The config file these endpoints read and write."""
    return Path(__file__).resolve().parent / "config.json"


def _write_json_atomic(path: Path, data: dict) -> None:
    """Replace a config file in one step.

    The channel settings live in the same config.json the rest of the app
    reads. Writing it in place meant an interrupted write left invalid JSON
    and the next read failed.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
        tmp = ""
    finally:
        if tmp and os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass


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
    _write_json_atomic(config_path, config)
    
    # Reload server or main process would be better, but for now we just save
    return {"status": "success", "channels": new_channels}
