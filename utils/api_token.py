"""Optional API token guard.

When API_TOKEN is set in the environment, every /api/* call must send it as
"Authorization: Bearer <token>" or an "X-API-Token" header. When it is not
set (the default), nothing changes. The health check stays open.
"""
import hmac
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
    if not given:
        return False
    # Constant-time compare so a wrong token cannot be guessed byte by byte.
    return hmac.compare_digest(given.encode("utf-8"), token.encode("utf-8"))
