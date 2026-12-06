from pathlib import Path
import json
from datetime import datetime

from fastapi import APIRouter

router = APIRouter()

@router.get("/api/onboarding/status")
async def get_onboarding_status():
    from pathlib import Path
    import json
    setup_file = Path(__file__).resolve().parent / "SETUP_COMPLETE.json"
    if not setup_file.exists():
        return {"complete": False}
    
    with open(setup_file, encoding="utf-8") as f:
        try:
            data = json.load(f)
            # Consider it complete if either UI says complete or terminal setup is complete
            is_complete = data.get("ui_complete", False) or data.get("status") == "complete"
            return {"complete": is_complete}
        except Exception:
            return {"complete": False}

@router.post("/api/onboarding/complete")
async def complete_onboarding():
    from pathlib import Path
    import json
    setup_file = Path(__file__).resolve().parent / "SETUP_COMPLETE.json"
    
    data = {"status": "complete", "date": datetime.now().isoformat(), "ui_complete": True}
    
    if setup_file.exists():
        with open(setup_file, "r", encoding="utf-8") as f:
            try:
                existing = json.load(f)
                existing.update(data)
                data = existing
            except Exception:
                pass
                
    with open(setup_file, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        
    return {"status": "success"}

@router.post("/api/onboarding/reset")
async def reset_onboarding():
    from pathlib import Path
    import json
    setup_file = Path(__file__).resolve().parent / "SETUP_COMPLETE.json"
    if setup_file.exists():
        with open(setup_file, "r", encoding="utf-8") as f:
            try:
                data = json.load(f)
                data["ui_complete"] = False
                with open(setup_file, "w", encoding="utf-8") as f2:
                    json.dump(data, f2, indent=2)
            except Exception:
                pass
    return {"status": "success"}
