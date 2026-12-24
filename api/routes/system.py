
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


# ── What this machine can actually run ───────────────────────────────────
# Three checks the Intelligence tab shows. Each answer is 'available',
# 'unavailable' or 'unknown'. Nothing here starts a container, installs
# anything or touches the network, and the answer carries no version, path or
# environment value: a boolean state and, for docker, which backend the code
# agent would pick.

def _docker_state():
    """(state, backend) for the code agent's sandbox."""
    try:
        from agents.code_agent.tools.sandbox_manager import SandboxManager
    except Exception:
        return "unknown", "unknown"
    try:
        manager = SandboxManager()
    except Exception:
        return "unknown", "unknown"
    backend = getattr(manager, "default_backend", "local")
    available = bool(getattr(manager, "docker_available", False))
    return ("available" if available else "unavailable"), backend


def _screen_state():
    """Whether screen capture can run: Pillow and a display server."""
    try:
        from agents.computer_use_agent.tools.screen import _check_screenshot_deps
    except Exception:
        return "unknown"
    try:
        ok, _reason = _check_screenshot_deps()
    except Exception:
        return "unknown"
    # The reason can name a version or an environment variable, so it is not
    # passed on: only whether the check passed.
    return "available" if ok else "unavailable"


def _browser_state():
    """Whether Playwright is importable and a browser is present."""
    try:
        import playwright  # noqa: F401
    except Exception:
        return "unavailable"
    try:
        from shutil import which
        import os
        for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
            if which(name):
                return "available"
        # Playwright keeps its own browsers here when none is installed system-wide.
        if os.path.isdir(os.path.expanduser("~/.cache/ms-playwright")):
            return "available"
        return "unavailable"
    except Exception:
        return "unknown"


# A check that hangs must not hold the request open.
_RUNTIME_CHECK_TIMEOUT = 5.0


@router.get("/runtime")
async def api_system_runtime():
    """What the Intelligence tab may show, and nothing more."""
    try:
        docker_state, backend = await asyncio.wait_for(
            asyncio.to_thread(_docker_state), timeout=_RUNTIME_CHECK_TIMEOUT
        )
    except Exception:
        docker_state, backend = "unknown", "unknown"
    try:
        screen_state = await asyncio.wait_for(
            asyncio.to_thread(_screen_state), timeout=_RUNTIME_CHECK_TIMEOUT
        )
    except Exception:
        screen_state = "unknown"
    try:
        browser_state = await asyncio.wait_for(
            asyncio.to_thread(_browser_state), timeout=_RUNTIME_CHECK_TIMEOUT
        )
    except Exception:
        browser_state = "unknown"
    return {
        "docker": {"state": docker_state, "backend": backend},
        "screen": {"state": screen_state},
        "browser": {"state": browser_state},
    }

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

COMPANION_MATCH = "desktop_ui"


def _companion_pids():
    """PIDs of a running desktop companion, or [] when none is running."""
    try:
        res = subprocess.run(
            ["pgrep", "-f", COMPANION_MATCH], capture_output=True, text=True, timeout=_RUNTIME_CHECK_TIMEOUT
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
