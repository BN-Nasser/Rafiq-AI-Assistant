
from fastapi import APIRouter
from utils.model_router import get_model_router
import os
import subprocess

router = APIRouter(prefix="/api/system", tags=["system"])

@router.get("/models/status")
async def api_models_status():
    return get_model_router().get_current_status()

@router.get("/models/providers")
async def api_models_providers():
    from utils.model_router import SUPPORTED_API_PROVIDERS
    return SUPPORTED_API_PROVIDERS

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

@router.post("/companion/toggle")
async def toggle_companion():
    # Check if running
    is_running = False
    try:
        res = subprocess.run(["pgrep", "-f", "desktop_ui"], capture_output=True, text=True)
        if res.returncode == 0 and res.stdout.strip():
            is_running = True
    except Exception:
        pass

    if is_running:
        # Kill electron and any subprocesses
        subprocess.run(["pkill", "-f", "desktop_ui"])
        return {"status": "success", "message": "Desktop companion stopped."}
    else:
        # Start electron
        try:
            # Run electron app in background
            subprocess.Popen(
                ["npx", "electron", os.path.join(PROJECT_ROOT, "desktop_ui")],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True
            )
            return {"status": "success", "message": "Desktop companion started."}
        except Exception as e:
            return {"status": "error", "message": f"Failed to start: {str(e)}"}

@router.post("/companion/toggle-autostart")
async def toggle_companion_autostart():
    autostart_dir = os.path.expanduser("~/.config/autostart")
    os.makedirs(autostart_dir, exist_ok=True)
    autostart_file = os.path.join(autostart_dir, "rafiq-desktop.desktop")
    
    if os.path.exists(autostart_file):
        try:
            os.remove(autostart_file)
            return {"status": "success", "message": "Autostart disabled successfully."}
        except Exception as e:
            return {"status": "error", "message": f"Failed to remove autostart file: {str(e)}"}
    else:
        content = f"""[Desktop Entry]
Type=Application
Name=Rafiq Desktop Companion
Exec=bash -c "cd {PROJECT_ROOT} && ./run start && sleep 5 && npx {PROJECT_ROOT}/desktop_ui/node_modules/.bin/electron {PROJECT_ROOT}/desktop_ui"
Hidden=false
NoDisplay=false
X-GNOME-Autostart-enabled=true
Comment=Start Rafiq Desktop Companion and Backend on boot
"""
        try:
            with open(autostart_file, "w", encoding="utf-8") as f:
                f.write(content)
            # Make the file executable
            os.chmod(autostart_file, 0o755)
            return {"status": "success", "message": "Autostart enabled successfully."}
        except Exception as e:
            return {"status": "error", "message": f"Failed to create autostart file: {str(e)}"}
