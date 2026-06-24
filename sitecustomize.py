import os
import sys


os.environ.setdefault("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")

sys.path[:] = [
    path
    for path in sys.path
    if not path.startswith("/opt/ros/")
]