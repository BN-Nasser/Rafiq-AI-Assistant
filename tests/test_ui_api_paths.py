"""Every API path the UI calls must exist on the server.

A UI call to a route that was never added fails quietly: fetch resolves with a
404 body, the code reads a missing field, and the button does nothing. That is
how /api/models/status shipped broken while the server offered
/api/system/models/status.

This reads the route table from tests/test_server_routes.py (the canonical list
of what the app serves) and the fetch paths out of ui/.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent

# Known gaps, each with the reason it is still here. Emptying this list is the goal.
KNOWN_MISSING = {
    "/api/memory/clear/all": (
        "no server route exists; the settings 'clear all memory' button therefore does "
        "nothing. Building a destructive clear-all endpoint is a product decision, so the "
        "call is left visible here instead of being fixed silently."
    ),
}


def _server_routes():
    src = (ROOT / "tests" / "test_server_routes.py").read_text(encoding="utf-8")
    body = re.search(r"EXPECTED = \[(.*?)\]", src, re.S).group(1)
    return {path for _method, path in re.findall(r"\('([A-Z]+)', '([^']+)'\)", body)}


def _ui_paths():
    paths = set()
    for p in (ROOT / "ui").rglob("*.js"):
        if "node_modules" in p.parts:
            continue
        text = p.read_text(errors="ignore")
        for m in re.finditer(r"""['"`](/api/[^'"`\s?]*)""", text):
            paths.add(m.group(1).rstrip("/"))
    return paths


def _matches_route(ui_path, routes):
    if ui_path in routes:
        return True
    # A base path that the UI appends to, like '/api/whatsapp' + path.
    if any(r.startswith(ui_path + "/") for r in routes):
        return True
    # Template routes such as /api/message-status/{message_id}.
    pattern = "^" + re.sub(r"\{[^}]+\}", "[^/]+", re.escape(ui_path)).replace(r"\{x\}", "[^/]+")
    pattern = pattern.replace(r"\$", "")
    for r in routes:
        rx = "^" + re.sub(r"\\\{[^}]*\\\}", "[^/]+", re.escape(r)) + "$"
        rx = rx.replace(r"\{", "{").replace(r"\}", "}")
        try:
            if re.match(rx, ui_path):
                return True
        except re.error:
            continue
    return False


def test_every_ui_api_path_exists_on_the_server():
    routes = _server_routes()
    missing = sorted(
        p for p in _ui_paths()
        if not _matches_route(p, routes) and p not in KNOWN_MISSING
    )

    assert missing == [], (
        "UI calls these API paths but the server has no matching route: "
        + ", ".join(missing)
    )


def test_the_known_gap_list_is_still_accurate():
    """When a gap is fixed, its entry must go, so the list cannot rot."""
    routes = _server_routes()
    now_served = [p for p in KNOWN_MISSING if _matches_route(p, routes)]

    assert now_served == [], (
        "These paths are in KNOWN_MISSING but the server now serves them: "
        + ", ".join(now_served)
    )


def test_the_model_status_call_points_at_the_real_route():
    """The regression this file was written for."""
    app_js = (ROOT / "ui" / "js" / "app.js").read_text(encoding="utf-8")

    assert "/api/system/models/status" in app_js
    assert "'/api/models/status'" not in app_js
