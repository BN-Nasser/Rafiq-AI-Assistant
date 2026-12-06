"""Static guard: subprocess.run/check_call/check_output/call must pass a timeout.

A subprocess without a timeout can hang the caller (and the event loop when
invoked from async code) forever. Interactive CLI launchers are exempt.
"""
import ast
import os

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SCAN_DIRS = ("agents", "api", "config", "services", "utils", "integrations", "desktop_ui", "graph")
SKIP_DIRS = {".git", "__pycache__", "node_modules", "tests", "legacy", "data"}
# Interactive launchers (setup wizard, $EDITOR) where a timeout would break
# legitimate long-running interactive use.
SKIP_FILES = {
    os.path.join("graph", "task.py"),
    os.path.join("graph", "rafiq.py"),
    os.path.join("graph", "setup.py"),
}
FAST_CMDS = {"pgrep", "pkill", "open", "true", "echo"}


def _first_literal_cmd(node):
    if node.args and isinstance(node.args[0], ast.List) and node.args[0].elts:
        first = node.args[0].elts[0]
        if isinstance(first, ast.Constant):
            return first.value
    return None


def _iter_offenders():
    for scan_dir in SCAN_DIRS:
        root_dir = os.path.join(REPO_ROOT, scan_dir)
        if not os.path.isdir(root_dir):
            continue
        for root, dirs, files in os.walk(root_dir):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            for fn in files:
                if not fn.endswith(".py"):
                    continue
                path = os.path.join(root, fn)
                rel = os.path.relpath(path, REPO_ROOT)
                if rel in SKIP_FILES:
                    continue
                try:
                    tree = ast.parse(open(path, encoding="utf-8").read())
                except Exception:
                    continue
                for node in ast.walk(tree):
                    if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
                        continue
                    if node.func.attr not in ("run", "check_call", "check_output", "call"):
                        continue
                    v = node.func.value
                    is_subprocess = (isinstance(v, ast.Name) and v.id == "subprocess") or \
                                    (isinstance(v, ast.Attribute) and v.attr == "subprocess")
                    if not is_subprocess:
                        continue
                    if any(k.arg == "timeout" for k in node.keywords):
                        continue
                    if _first_literal_cmd(node) in FAST_CMDS:
                        continue
                    if node.func.attr == "call" and _first_literal_cmd(node) is None:
                        continue  # variable argv, e.g. $EDITOR launch
                    yield f"{rel}:{node.lineno}"


def test_subprocess_calls_have_timeouts():
    offenders = list(_iter_offenders())
    assert not offenders, (
        "subprocess calls without timeout found:\n" + "\n".join(offenders)
    )
