"""Every API call the UI makes must exist on the server, with the right method.

A UI call to a route that was never added, or to a route that only answers a
different verb, fails quietly: fetch resolves with an error body, the code reads
a missing field, and the control does nothing. That is how
/api/models/status shipped broken while the server offered
/api/system/models/status, and how the Google login button posts to a route that
only answers GET.

The route table comes from tests/test_server_routes.py, the canonical list of
what the app serves; the calls are read out of ui/.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent

# Known gaps: (path, method) -> why it is still here. Emptying this is the goal.
KNOWN_MISSING = {
    ("/api/memory/clear/all", "DELETE"): (
        "no such route exists, so the settings 'clear all memory' button does nothing. "
        "A destructive clear-all endpoint is a product decision (what it covers, whether "
        "it is recoverable, its confirmation flow), so it is recorded here, not fixed."
    ),
    ("/api/integrations/google/login", "POST"): (
        "the route exists as GET only (it redirects to /api/gmail/auth), so the settings "
        "'login to Google' button gets a 405 and does nothing. Starting the OAuth flow "
        "from the UI is a behaviour change that needs a decision: navigate the browser to "
        "the route, or open it in a new window."
    ),
}


def _server_routes():
    src = (ROOT / "tests" / "test_server_routes.py").read_text(encoding="utf-8")
    body = re.search(r"EXPECTED = \[(.*?)\]", src, re.S).group(1)
    routes = {}
    for method, path in re.findall(r"\('([A-Z]+)', '([^']+)'\)", body):
        routes.setdefault(path, set()).add(method)
    return routes


def _ui_calls():
    """(file, method, path) for every API call the UI makes."""
    calls = []
    for p in (ROOT / "ui").rglob("*.js"):
        if "node_modules" in p.parts:
            continue
        text = p.read_text(errors="ignore")
        for m in re.finditer(r"fetch\(\s*['\"`](/api/[^'\"`\s?]+)['\"`]\s*,\s*\{(.{0,200}?)\}", text, re.S):
            method = re.search(r"method:\s*['\"](\w+)['\"]", m.group(2))
            calls.append((p.name, (method.group(1).upper() if method else "GET"), m.group(1)))
        for m in re.finditer(r"fetch\(\s*['\"`](/api/[^'\"`\s?]+)['\"`]\s*\)", text):
            calls.append((p.name, "GET", m.group(1)))
        for m in re.finditer(r"api\.(get|post|put|delete|patch)\(\s*['\"`](/api/[^'\"`\s?]+)", text):
            calls.append((p.name, m.group(1).upper(), m.group(2)))
    return calls


def _route_for(path, routes):
    """The route pattern a call path resolves to, or None."""
    p = path.rstrip("/")
    for route_path in routes:
        if route_path == p:
            return route_path
        # A base path the UI appends to, like '/api/whatsapp' + path.
        if route_path.startswith(p + "/"):
            return route_path
        pattern = "^" + re.sub(r"\\\{[^}]*\\\}", "[^/]+", re.escape(route_path)) + "$"
        pattern = pattern.replace(r"\{", "{").replace(r"\}", "}")
        if re.match(pattern, p):
            return route_path
    return None


def test_every_ui_api_call_resolves_to_a_route_with_that_method():
    routes = _server_routes()
    problems = []
    for filename, method, path in _ui_calls():
        if (path, method) in KNOWN_MISSING:
            continue
        route_path = _route_for(path, routes)
        if route_path is None:
            problems.append(f"{filename}: {method} {path} (no such route)")
        elif method not in routes[route_path]:
            problems.append(
                f"{filename}: {method} {path} (route answers {sorted(routes[route_path])})"
            )

    assert problems == [], "UI calls that cannot work:\n  " + "\n  ".join(sorted(problems))


def test_the_known_gap_list_is_still_accurate():
    """When a gap is fixed, its entry must go, so the list cannot rot."""
    routes = _server_routes()
    fixed = []
    for (path, method) in KNOWN_MISSING:
        route_path = _route_for(path, routes)
        if route_path is not None and method in routes[route_path]:
            fixed.append(f"{method} {path}")

    assert fixed == [], "These are listed as missing but the server now serves them: " + ", ".join(fixed)


def test_the_model_status_call_points_at_the_real_route():
    """The regression this file was written for."""
    app_js = (ROOT / "ui" / "js" / "app.js").read_text(encoding="utf-8")

    assert "/api/system/models/status" in app_js
    assert "'/api/models/status'" not in app_js
