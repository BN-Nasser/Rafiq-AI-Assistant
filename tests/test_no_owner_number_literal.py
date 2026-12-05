"""The owner's personal number must never be a literal in tracked source."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PIECES = ("2010", "2765", "2773")


def test_owner_number_not_hardcoded():
    needle = "".join(PIECES)
    bad = []
    for p in ROOT.rglob("*.py"):
        rel = p.relative_to(ROOT).as_posix()
        if "__pycache__" in rel or rel.startswith(("agents/file_agent/tools/libs", "desktop_ui")):
            continue
        if needle in p.read_text(encoding="utf-8", errors="ignore"):
            bad.append(rel)
    assert not bad, f"owner number literal found in: {bad}"


def test_owner_env_has_no_default():
    routes_dir = ROOT / "config" / "routes"
    src = (ROOT / "config" / "server.py").read_text(encoding="utf-8")
    src += "\n".join(
        p.read_text(encoding="utf-8") for p in sorted(routes_dir.glob("*.py"))
    )
    assert 'WHATSAPP_OWNER_NUMBER", "")' in src
    assert "".join(PIECES) not in src
