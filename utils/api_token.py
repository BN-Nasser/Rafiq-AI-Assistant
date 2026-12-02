"""Optional API token guard.

When API_TOKEN is set in the environment, every /api/* call must send it as
"Authorization: Bearer <token>" or an "X-API-Token" header. When it is not
set (the default), nothing changes. The health check stays open.
"""
import os

from fastapi import Request

OPEN_PATHS = ("/api/health",)


def current_token() -> str:
    return os.getenv("API_TOKEN", "").strip()


def token_ok(request: Request) -> bool:
    token = current_token()
    if not token or not request.url.path.startswith("/api/"):
        return True
    if request.url.path.startswith(OPEN_PATHS):
        return True
    auth = request.headers.get("authorization", "")
    given = auth[7:] if auth.lower().startswith("bearer ") else request.headers.get("x-api-token", "")
    return bool(given) and given == token
