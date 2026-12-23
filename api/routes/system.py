
import asyncio
import os
import subprocess
import time

from fastapi import APIRouter

from utils.model_router import get_model_router

router = APIRouter(prefix="/api/system", tags=["system"])

@router.get("/models/status")
async def api_models_status():
    return get_model_router().get_current_status()

@router.get("/models/providers")
async def api_models_providers():
    from utils.model_router import SUPPORTED_API_PROVIDERS
    return SUPPORTED_API_PROVIDERS

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

COMPANION_MATCH = "desktop_ui"


def _companion_pids():
    """PIDs of a running desktop companion, or [] when none is running."""
    try:
        res = subprocess.run(
            ["pgrep", "-f", COMPANION_MATCH], capture_output=True, text=True, timeout=5
        )
    except Exception:
        return []
    if res.returncode != 0:
        return []
    return [int(x) for x in (res.stdout or "").split() if x.strip().isdigit()]


def _stop_companion():
    try:
        subprocess.run(["pkill", "-f", COMPANION_MATCH], capture_output=True, text=True, timeout=10)
    except Exception as e:
        return {"status": "error", "message": f"Failed to stop: {e}"}

    # pkill only sends the signal; confirm the process actually went away.
    for _ in range(20):
        pids = _companion_pids()
        if not pids:
            return {"status": "success", "message": "Desktop companion stopped."}
        time.sleep(0.25)
    return {
        "status": "error",
        "message": "Stop was requested but the companion is still running.",
        "pids": _companion_pids(),
    }


def _start_companion():
    try:
        subprocess.Popen(
            ["npx", "electron", os.path.join(PROJECT_ROOT, "desktop_ui")],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except Exception as e:
        return {"status": "error", "message": f"Failed to start: {str(e)}"}

    # A successful spawn is not a running app; wait for the process to show up.
    for _ in range(20):
        if _companion_pids():
            return {"status": "success", "message": "Desktop companion started."}
        time.sleep(0.25)
    return {
        "status": "error",
        "message": "Start was requested but no companion process appeared (check that npx and electron are installed).",
    }


@router.post("/companion/toggle")
async def toggle_companion():
    if await asyncio.to_thread(_companion_pids):
        return await asyncio.to_thread(_stop_companion)
    return await asyncio.to_thread(_start_companion)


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
Exec=bash -c "cd {PROJECT_ROOT} && scripts/run start && sleep 5 && npx {PROJECT_ROOT}/desktop_ui/node_modules/.bin/electron {PROJECT_ROOT}/desktop_ui"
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
