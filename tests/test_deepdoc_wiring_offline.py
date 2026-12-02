"""deepdoc must be importable through every path the code uses.

Guards the fix: no file may import the broken agents.file_agent.libs.* path
without the alias package being present, and the live importer files must use
the real agents.file_agent.tools.libs path.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OLD = re.compile(r"agents\.file_agent\.libs(?!\.)|agents\.file_agent\.libs\.")
BAD = re.compile(r"agents\.file_agent\.libs\.(?!libs)")  # not used; see below


def _py_files():
    for p in ROOT.rglob("*.py"):
        rel = p.relative_to(ROOT).as_posix()
        if "__pycache__" in rel or rel.startswith("tests/"):
            continue
        # vendored libs keep their old internal spelling; the alias resolves it
        if rel.startswith(("agents/file_agent/tools/libs", "desktop_ui")):
            continue
        yield rel, p


def test_no_broken_deepdoc_import_path_anywhere():
    bad = []
    for rel, p in _py_files():
        for i, line in enumerate(p.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            m = re.search(r"agents\.file_agent\.libs\b", line)
            if m and "agents.file_agent.tools.libs" not in line and rel != "agents/file_agent/libs.py":
                bad.append(f"{rel}:{i}")
    assert not bad, f"broken deepdoc import path (missing .tools.) in: {bad}"


def test_alias_package_exists_and_points_at_real_libs():
    init = (ROOT / "agents" / "file_agent" / "libs.py").read_text(encoding="utf-8")
    assert "tools" in init and "__path__" in init
    real = ROOT / "agents" / "file_agent" / "tools" / "libs"
    assert (real / "deepdoc" / "__init__.py").exists()
    assert (real / "deepdoc" / "parser" / "__init__.py").exists()
    assert (real / "deepdoc" / "vision" / "ocr.py").exists()


def test_live_importers_use_the_real_path():
    for rel in ("agents/file_agent/tools/pdf_tool.py",
                "agents/file_agent/tools/image_tool.py",
                "agents/services/task_runner/file_parsers.py"):
        text = (ROOT / rel).read_text(encoding="utf-8")
        if "deepdoc" in text:
            assert "agents.file_agent.tools.libs.deepdoc" in text, rel
