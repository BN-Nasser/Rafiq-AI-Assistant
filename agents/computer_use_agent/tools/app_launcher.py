import subprocess
import os
import sys
import logging

logger = logging.getLogger(__name__)

def _get_psutil():
    try:
        import psutil
        return psutil
    except ImportError:
        return None

def open_app(app_name):
    """
    Attempts to open an application by name.
    """
    try:
        if sys.platform == "linux":
            # Try to launch using common paths or just command
            subprocess.Popen([app_name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            return f"Launched {app_name} on Linux."
        elif sys.platform == "darwin":
            subprocess.run(["open", "-a", app_name])
            return f"Launched {app_name} on macOS."
        elif sys.platform == "win32":
            os.startfile(app_name)
            return f"Launched {app_name} on Windows."
    except Exception as e:
        return f"Error launching {app_name}: {str(e)}"
    return "Unsupported platform"

def close_app(app_name):
    """
    Closes an application more professionally using psutil.
    """
    psutil = _get_psutil()
    if not psutil:
        # Fallback to pkill
        if sys.platform != "win32":
            subprocess.run(["pkill", "-f", app_name])
            return f"Attempted to close {app_name} using pkill."
        return "psutil not available to close app on Windows."

    closed_count = 0
    for proc in psutil.process_iter(['name', 'cmdline']):
        try:
            # Check if app_name is in process name or command line
            if app_name.lower() in proc.info['name'].lower() or \
               (proc.info['cmdline'] and any(app_name.lower() in arg.lower() for arg in proc.info['cmdline'])):
                proc.terminate()
                closed_count += 1
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    
    return f"Closed {closed_count} instances of {app_name}." if closed_count > 0 else f"No active instances of {app_name} found."
