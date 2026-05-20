import os
import psutil
import json
import requests
from typing import Optional

def notify_ui(type_event: str, title: str = "", content: str = "", action: str = ""):
    """Helper to send events to the Rafiq Avatar UI via the local HTTP bridge."""
    try:
        payload = {"type": type_event}
        if title: payload["title"] = title
        if content: payload["content"] = content
        if action: payload["action"] = action
        requests.post('http://localhost:8766/command', json=payload, timeout=2)
    except Exception:
        pass # UI might not be running, silently ignore

def capture_screen(save_path: str = "/tmp/rafiq_screenshot.png") -> str:
    """
    Capture the current desktop screen. Use this ONLY when you need to see what is on the user's screen.
    Returns the absolute path to the saved screenshot image, which you can then analyze.
    
    Args:
        save_path (str): Where to save the image. Defaults to /tmp/rafiq_screenshot.png
    """
    try:
        # mss is extremely fast and cross-platform
        import mss
        with mss.mss() as sct:
            sct.shot(output=save_path)
            
        notify_ui("hologram", "Vision Activated", "I am looking at your screen right now.")
        return json.dumps({"success": True, "image_path": save_path}, ensure_ascii=False)
    except ImportError:
        return json.dumps({"success": False, "error": "mss library is not installed. Run: pip install mss"}, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"success": False, "error": str(e)}, ensure_ascii=False)

def manage_process(action: str, process_name: str) -> str:
    """
    Manage OS processes. Use this to close or kill applications.
    
    Args:
        action (str): The action to perform. Currently supports: 'kill'
        process_name (str): The name of the process (e.g., 'chrome', 'telegram', 'vlc').
    """
    action = action.strip().lower()
    
    if action == 'kill':
        killed_count = 0
        for proc in psutil.process_iter(['pid', 'name']):
            try:
                # Case insensitive match
                if process_name.lower() in proc.info['name'].lower():
                    proc.kill()
                    killed_count += 1
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                pass
                
        if killed_count > 0:
            notify_ui("hologram", "Process Manager", f"I have closed {killed_count} instances of {process_name}.")
            return json.dumps({"success": True, "message": f"Killed {killed_count} processes matching '{process_name}'."}, ensure_ascii=False)
        else:
            return json.dumps({"success": False, "error": f"No process found matching '{process_name}'."}, ensure_ascii=False)
    else:
        return json.dumps({"success": False, "error": f"Unknown action '{action}'."}, ensure_ascii=False)

def system_power(action: str) -> str:
    """
    Control the system power state.
    
    Args:
        action (str): The action to perform. One of: 'shutdown', 'reboot'
    """
    action = action.strip().lower()
    
    if action == 'shutdown':
        notify_ui("hologram", "System Shutdown", "<strong style='color:red'>Shutting down the PC. Goodnight!</strong>")
        notify_ui("action", action="nod")
        # Give UI a few seconds to show the message before actually killing the OS
        os.system("sleep 3 && shutdown -h now &")
        return json.dumps({"success": True, "message": "System shutdown initiated."}, ensure_ascii=False)
        
    elif action == 'reboot':
        notify_ui("hologram", "System Reboot", "<strong style='color:orange'>Rebooting the PC...</strong>")
        os.system("sleep 3 && reboot &")
        return json.dumps({"success": True, "message": "System reboot initiated."}, ensure_ascii=False)
        
    else:
        return json.dumps({"success": False, "error": f"Unknown action '{action}'."}, ensure_ascii=False)
