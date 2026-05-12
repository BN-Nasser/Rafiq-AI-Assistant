"""Screen capture tools for Computer Use agent.
All heavy imports are lazy to avoid crashing the server if dependencies are missing.
"""
import os
import base64
import logging
from io import BytesIO

logger = logging.getLogger(__name__)

# Track whether we've already warned about missing deps
_warned_missing_deps = False


def _check_screenshot_deps():
    """Check if screenshot dependencies are available. Returns (available: bool, reason: str)."""
    global _warned_missing_deps
    
    # Check Pillow
    try:
        from PIL import Image
        from packaging.version import Version
        import PIL
        if Version(PIL.__version__) < Version("9.2.0"):
            return False, f"Pillow version {PIL.__version__} is too old (need >= 9.2.0)"
    except ImportError:
        return False, "Pillow is not installed"
    except Exception:
        pass  # packaging might not be installed, try anyway
    
    # Check display availability (X11 or Wayland)
    display = os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")
    if not display:
        return False, "No display server available (DISPLAY/WAYLAND_DISPLAY not set)"
    
    return True, "ok"


def _get_pyautogui():
    """Lazy import for pyautogui — only loaded when actually needed."""
    try:
        import pyautogui
        return pyautogui
    except ImportError:
        logger.warning("pyautogui not installed. Screen capture disabled.")
        return None


def take_screenshot(save_path=None):
    """Takes a screenshot and returns it as a PIL image or saves it.
    Returns None safely if dependencies are missing."""
    available, reason = _check_screenshot_deps()
    if not available:
        global _warned_missing_deps
        if not _warned_missing_deps:
            logger.warning(f"Screenshot unavailable: {reason}")
            _warned_missing_deps = True
        return None
    
    pag = _get_pyautogui()
    if pag is None:
        return None
    
    try:
        screenshot = pag.screenshot()
        if save_path:
            screenshot.save(save_path)
        return screenshot
    except Exception as e:
        logger.warning(f"Screenshot failed: {e}")
        return None


def get_screenshot_base64():
    """Returns the current screenshot as a base64 encoded string for LLM analysis.
    Returns empty string safely if not available."""
    screenshot = take_screenshot()
    if screenshot is None:
        return ""
    buffered = BytesIO()
    screenshot.save(buffered, format="PNG")
    return base64.b64encode(buffered.getvalue()).decode('utf-8')


def analyze_screen_state(llm_client, instruction):
    """
    Sends the current screenshot to a multimodal LLM to describe the state.
    Returns a safe fallback if screenshot is not available.
    """
    # Vision models are not yet fully implemented for Rafiq.
    # We return the unavailable tag to prevent the Verifier from wasting 15s per step on an LLM call.
    return f"[Screen capture unavailable] Task: {instruction}"
