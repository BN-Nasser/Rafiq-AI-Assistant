"""Static guard: text-mode open() must pass encoding="utf-8".

Without an explicit encoding, open() uses the platform default, which is
cp1252 on Windows. Rafiq stores Arabic user content in JSON/text files, so a
platform-default codec can crash or corrupt data on Windows desktops.
"""
import ast
import os

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = {".git", "__pycache__", "node_modules", "tests", "data", "outputs"}


def _iter_offenders():
    for root, dirs, files in os.walk(REPO_ROOT):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for fn in files:
            if not fn.endswith(".py"):
                continue
            path = os.path.join(root, fn)
            try:
                tree = ast.parse(open(path, encoding="utf-8").read())
            except Exception:
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ("read_text", "write_text"):
                    if not any(k.arg == "encoding" for k in node.keywords):
                        yield f"{os.path.relpath(path, REPO_ROOT)}:{node.lineno} {node.func.attr}"
                    continue
                if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "open"):
                    continue
                mode = None
                if len(node.args) > 1 and isinstance(node.args[1], ast.Constant):
                    mode = node.args[1].value
                for k in node.keywords:
                    if k.arg == "mode" and isinstance(k.value, ast.Constant):
                        mode = k.value.value
                if mode and "b" in str(mode):
                    continue
                if any(k.arg == "encoding" for k in node.keywords):
                    continue
                yield f"{os.path.relpath(path, REPO_ROOT)}:{node.lineno}"


def test_text_mode_io_has_utf8_encoding():
    offenders = list(_iter_offenders())
    assert not offenders, (
        "text-mode open() without explicit encoding:\n" + "\n".join(offenders)
    )
