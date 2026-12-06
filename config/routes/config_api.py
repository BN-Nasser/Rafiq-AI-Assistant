import os
from pathlib import Path
from fastapi import Request, Form
from fastapi.responses import JSONResponse
from config.config import get_active_profile, get_active_profile_name, get_available_models, load_model_profile

from fastapi import APIRouter

router = APIRouter()

@router.get("/api/config")
async def get_config():
    profile = get_active_profile()
    return {
        "env_type": "local" if profile.get("client_type") == "local" else "cloud",
        "model": get_active_profile_name(),
        "raw_model": profile.get("model_name")
    }

@router.get("/api/models")
async def get_models():
    return {"models": get_available_models()}

@router.get("/api/personalities")
async def get_personalities():
    """List all available personality presets."""
    from config.personalities import get_all_personalities
    from agents.memory_agent.tools.user_profile import UserProfile
    profile = UserProfile().load()
    return {
        "personalities": get_all_personalities(),
        "current": profile.get("personality", "friendly"),
        "nickname": profile.get("nickname", ""),
    }

@router.post("/api/profile/update")
async def update_profile(
    nickname: str = Form(None),
    personality: str = Form(None),
):
    """Update user nickname and/or personality from the UI."""
    from agents.memory_agent.tools.user_profile import UserProfile
    from config.personalities import PERSONALITIES
    profile_mgr = UserProfile()
    profile = profile_mgr.load()
    changed = False
    
    if nickname is not None and nickname.strip():
        profile["nickname"] = nickname.strip()
        profile["nickname_asked"] = True
        changed = True
    
    if personality and personality in PERSONALITIES:
        profile["personality"] = personality
        changed = True
    
    if changed:
        profile_mgr.save(profile)
    
    return {
        "status": "updated" if changed else "no_change",
        "nickname": profile.get("nickname", ""),
        "personality": profile.get("personality", "friendly"),
    }

@router.post("/api/config/env")
async def update_env(request: Request):
    data = await request.json()
    key = data.get("key")
    value = data.get("value")
    
    if not key or value is None:
        return JSONResponse(status_code=400, content={"error": "Key and value are required"})
    
    from pathlib import Path
    env_path = Path(__file__).resolve().parent / "envs" / "services.env"
    env_path.parent.mkdir(parents=True, exist_ok=True)
    
    lines = []
    if env_path.exists():
        with open(env_path, "r", encoding="utf-8") as f:
            lines = f.readlines()
            
    found = False
    new_lines = []
    for line in lines:
        if line.startswith(f"{key}="):
            new_lines.append(f"{key}={value}\n")
            found = True
        else:
            new_lines.append(line)
            
    if not found:
        new_lines.append(f"{key}={value}\n")
        
    with open(env_path, "w", encoding="utf-8") as f:
        f.writelines(new_lines)
        
    # Update current process environment
    os.environ[key] = value
    
    return {"status": "success"}

@router.get("/api/models/active")
async def get_active_model():
    return {"model": get_active_profile_name()}

@router.post("/api/models/load")
async def load_model(request: Request):
    data = await request.json()
    model = data.get("model")
    if model:
        try:
            load_model_profile(model)
            # Return detailed info about the switch
            from config.config import get_active_profile, detect_provider_from_profile
            profile = get_active_profile()
            provider = detect_provider_from_profile(profile)
            return {
                "status": "success",
                "model": model,
                "provider": provider,
                "model_name": profile.get("model_name", ""),
                "mode": "local_only" if provider == "local" else "api_only"
            }
        except Exception as e:
            return JSONResponse(status_code=400, content={"error": str(e)})
    return JSONResponse(status_code=400, content={"error": "No model provided"})
