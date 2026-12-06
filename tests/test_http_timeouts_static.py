"""Static guard: live app code must not make unbounded HTTP calls.

`requests.*` and `urllib.request.urlopen` have NO default timeout, so a hung
remote endpoint would block the calling agent/tool forever. This test scans
all live source files and fails if any such call lacks an explicit timeout.
"""

import ast
import pathlib

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent

# Vendored libraries, tests, and throwaway scripts are out of scope.
EXCLUDED_PARTS = {"node_modules", "libs", "__pycache__", "tests", ".git"}
EXCLUDED_NAMES = {"test_api.py"}

UNBOUNDED_METHODS = {"get", "post", "put", "delete", "patch", "head"}


def _live_python_files():
    for path in REPO_ROOT.rglob("*.py"):
        parts = set(path.relative_to(REPO_ROOT).parts)
        if parts & EXCLUDED_PARTS or path.name in EXCLUDED_NAMES:
            continue
        yield path


def _unbounded_calls(path):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    hits = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        func = node.func
        has_timeout = any(kw.arg == "timeout" for kw in node.keywords)
        if has_timeout:
            continue
        # requests.get/post/...  (unbounded by default)
        if (
            func.attr in UNBOUNDED_METHODS
            and isinstance(func.value, ast.Name)
            and func.value.id == "requests"
        ):
            hits.append(f"{path.relative_to(REPO_ROOT)}:{node.lineno} requests.{func.attr}")
        # urllib.request.urlopen(...)  (unbounded by default)
        if func.attr == "urlopen":
            hits.append(f"{path.relative_to(REPO_ROOT)}:{node.lineno} urlopen")
    return hits


def test_no_unbounded_http_calls_in_live_code():
    offenders = []
    for path in _live_python_files():
        try:
            offenders.extend(_unbounded_calls(path))
        except SyntaxError:
            continue
    assert not offenders, (
        "HTTP calls without an explicit timeout can hang forever:\n"
        + "\n".join(offenders)
    )
