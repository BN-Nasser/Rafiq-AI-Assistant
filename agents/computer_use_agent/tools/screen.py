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
    Analyzes the current screenshot using DeepDoc OCR.
    """
    try:
        import numpy as np
        from agents.file_agent.tools.libs.deepdoc.vision import OCR
        
        screenshot = take_screenshot()
        if screenshot is None:
            return f"[Screen capture failed] Task: {instruction}"
            
        # Convert PIL Image to OpenCV format (BGR)
        img = np.array(screenshot)
        img = img[:, :, ::-1].copy()
        
        ocr = OCR()
        results = ocr(img)
        
        if not results:
            return f"Task: {instruction}\nScreen state: No text detected."
            
        # Format results (limit to first 50 to avoid token bloat)
        lines = [f"Task: {instruction}", "Screen Content (OCR):"]
        for i, (box, (text, score)) in enumerate(results):
            if i >= 50:
                lines.append(f"... and {len(results) - 50} more items.")
                break
            lines.append(f"- {text.strip()}")
            
        return "\n".join(lines)
        
    except Exception as e:
        logger.error(f"DeepDoc analysis failed: {e}")
        return f"[Screen analysis error: {str(e)}] Task: {instruction}"
