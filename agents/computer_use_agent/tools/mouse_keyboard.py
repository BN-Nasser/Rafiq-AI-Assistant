import logging
import time

logger = logging.getLogger(__name__)

def _get_pyautogui():
    try:
        import pyautogui
        pyautogui.FAILSAFE = True
        return pyautogui
    except ImportError:
        logger.warning("pyautogui not installed. Mouse/Keyboard control disabled.")
        return None

def click(x, y, button='left', clicks=1):
    """Clicks at coordinates (x, y)."""
    pag = _get_pyautogui()
    if pag:
        pag.click(x=x, y=y, button=button, clicks=clicks)
        return f"Clicked {button} at ({x}, {y})"
    return "Error: pyautogui not available"

def type_text(text, interval=0.1):
    """Types text into the focused element."""
    pag = _get_pyautogui()
    if pag:
        pag.write(text, interval=interval)
        return f"Typed text: {text}"
    return "Error: pyautogui not available"

def press_key(key):
    """Presses a specific key."""
    pag = _get_pyautogui()
    if pag:
        pag.press(key)
        return f"Pressed key: {key}"
    return "Error: pyautogui not available"

def drag_to(x, y, duration=0.5):
    """Drags the mouse to (x, y)."""
    pag = _get_pyautogui()
    if pag:
        pag.dragTo(x, y, duration=duration)
        return f"Dragged to ({x}, {y})"
    return "Error: pyautogui not available"

def hotkey(*args):
    """Presses a combination of keys."""
    pag = _get_pyautogui()
    if pag:
        pag.hotkey(*args)
        return f"Pressed hotkey: {'+'.join(args)}"
    return "Error: pyautogui not available"
