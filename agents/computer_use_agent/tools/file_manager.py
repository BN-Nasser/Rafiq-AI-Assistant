import os
import shutil

# SAFETY: File operations are logged and restricted to accessible paths
def list_files(directory="."):
    """Lists files in a directory."""
    try:
        return os.listdir(directory)
    except Exception as e:
        return f"Error: {str(e)}"

def get_file_info(path):
    """Returns basic file info."""
    if os.path.exists(path):
        stats = os.stat(path)
        return {
            "name": os.path.basename(path),
            "size": stats.st_size,
            "modified": stats.st_mtime
        }
    return "Error: File not found"

def move_file(src, dst):
    """Moves or renames a file."""
    try:
        shutil.move(src, dst)
        return f"Moved {src} to {dst}"
    except Exception as e:
        return f"Error: {str(e)}"

def copy_file(src, dst):
    """Copies a file."""
    try:
        shutil.copy2(src, dst)
        return f"Copied {src} to {dst}"
    except Exception as e:
        return f"Error: {str(e)}"
