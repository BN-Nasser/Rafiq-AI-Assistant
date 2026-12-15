"""Inbound webhook authentication.

/webhook/* sits outside the /api/* API token, because Telegram and a local
WhatsApp bridge cannot be expected to send the user's API token. That left both
endpoints open to anything that can reach the port, and in particular to any web
page the user visits: a cross-origin POST of this shape needs no CORS preflight,
and ``request.json()`` parses the body whatever its Content-Type, so a page could
hand the assistant a message and pick the sender it appears to come from.

Two independent checks, both additive for real callers:

1. Browser-origin check (always on). A request carrying ``Origin`` is accepted
   only when that origin is a loopback host, and a request that declares itself
   ``Sec-Fetch-Site: cross-site`` / ``same-site`` is refused. A server-to-server
   bridge sends neither header, so it is unaffected. The allowed origin is
   matched against a fixed loopback list, never against the request's own Host
   header, so DNS rebinding cannot make an attacker's origin look local.
2. Shared secret (when configured). ``TELEGRAM_WEBHOOK_SECRET``,
   ``WHATSAPP_WEBHOOK_SECRET`` or ``RAFIQ_WEBHOOK_SECRET`` for both; accepted in
   ``X-Telegram-Bot-Api-Secret-Token`` (the header Telegram itself sends) or
   ``X-Rafiq-Webhook-Secret``. Compared in constant time. Set one before
   exposing the server beyond this machine; when none is set the endpoints still
   work for local callers and the server says so once in the log.

Bodies are read with a size cap so a caller cannot make the server buffer an
arbitrary amount of memory, and the payload must be a JSON object.
"""
import hmac
import json
import logging
import os
from typing import Optional
from urllib.parse import urlsplit

from fastapi import HTTPException, Request

logger = logging.getLogger("Rafiq.WebhookAuth")

MAX_BODY_BYTES = 1_000_000

# Loopback only. "null" (sandboxed frame, file://) is deliberately not here.
LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")

SECRET_HEADERS = ("x-telegram-bot-api-secret-token", "x-rafiq-webhook-secret")
PLATFORM_SECRET_ENV = {
    "telegram": ("TELEGRAM_WEBHOOK_SECRET",),
    "whatsapp": ("WHATSAPP_WEBHOOK_SECRET",),
}
SHARED_SECRET_ENV = "RAFIQ_WEBHOOK_SECRET"

_warned_no_secret = set()


def secret_for(platform: str) -> str:
    """The configured shared secret for a platform, or "" when none is set."""
    names = PLATFORM_SECRET_ENV.get(platform, ()) + (SHARED_SECRET_ENV,)
    for name in names:
        value = (os.getenv(name) or "").strip()
        if value:
            return value
    return ""


def origin_is_local(origin: Optional[str]) -> bool:
    """True when an Origin header value points at this machine."""
    if not origin:
        return False
    try:
        host = (urlsplit(origin).hostname or "").lower()
    except ValueError:
        return False
    return host in LOCAL_HOSTS


def _warn_no_secret_once(platform: str) -> None:
    if platform in _warned_no_secret:
        return
    _warned_no_secret.add(platform)
    logger.warning(
        "[Webhook/%s] No webhook secret configured (%s); only loopback callers are "
        "accepted. Set one before exposing this server beyond this machine.",
        platform,
        " / ".join(PLATFORM_SECRET_ENV.get(platform, ()) + (SHARED_SECRET_ENV,)),
    )


def verify_browser_origin(request: Request, label: str) -> None:
    """Refuse a request that a web page made from another origin.

    This is anti-CSRF, not authentication: it says which page sent a request,
    never which process. A loopback peer can still be a proxy for someone else,
    so this check must not be the only one on a deployment that is exposed.
    """
    fetch_site = (request.headers.get("sec-fetch-site") or "").strip().lower()
    if fetch_site in ("cross-site", "same-site"):
        logger.warning("[Webhook/%s] Refused cross-site call (%s)", label, fetch_site)
        raise HTTPException(status_code=403, detail="cross-site calls are not allowed")

    origin = request.headers.get("origin")
    if origin is not None and not origin_is_local(origin):
        logger.warning("[Webhook/%s] Refused call from a non-local origin", label)
        raise HTTPException(status_code=403, detail="calls from another origin are not allowed")


def verify_caller(request: Request, platform: str) -> None:
    """Raise HTTPException unless the request came from an allowed caller."""
    verify_browser_origin(request, platform)

    expected = secret_for(platform)
    if not expected:
        _warn_no_secret_once(platform)
        return

    given = ""
    for name in SECRET_HEADERS:
        value = request.headers.get(name)
        if value:
            given = value
            break
    if not given or not hmac.compare_digest(given.encode("utf-8"), expected.encode("utf-8")):
        logger.warning("[Webhook/%s] Refused call with a missing or wrong secret", platform)
        raise HTTPException(status_code=401, detail="invalid or missing webhook secret")


async def read_json(request: Request, platform: str) -> dict:
    """Verify the caller, then return its JSON object body.

    Raises HTTPException(403/401) for a caller that is not allowed,
    HTTPException(413) for a body over MAX_BODY_BYTES and HTTPException(400) for
    a body that is not a JSON object.
    """
    verify_caller(request, platform)

    declared = (request.headers.get("content-length") or "").strip()
    if declared.isdigit() and int(declared) > MAX_BODY_BYTES:
        raise HTTPException(status_code=413, detail="webhook payload too large")

    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > MAX_BODY_BYTES:
            raise HTTPException(status_code=413, detail="webhook payload too large")

    if not body:
        raise HTTPException(status_code=400, detail="empty webhook payload")
    try:
        payload = json.loads(bytes(body))
    except Exception:
        raise HTTPException(status_code=400, detail="webhook payload is not JSON")
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="webhook payload must be a JSON object")
    return payload
