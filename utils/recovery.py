"""Optional node recovery for the pipeline. OFF by default.

Turn on with the environment variable  RAFIQ_NODE_RECOVERY=1.
When off, nodes run exactly as before and any error stops the request.
When on, a failing node is retried, and if it still fails the user gets a
short friendly reply instead of a crash. Extra settings:
  RAFIQ_NODE_ATTEMPTS  total tries per node (default 2)
  RAFIQ_NODE_RETRY_DELAY  seconds to wait between tries (default 0.5)
"""
import asyncio
import inspect
import logging
import os
import time

logger = logging.getLogger("Rafiq.Recovery")

# Clean-up steps: if they fail, the answer is still fine, so just log and go on.
POST_STEPS = {"skill_extraction", "memory_store", "parallel_init"}
FRIENDLY = "Sorry, I hit a problem with that step. Please try again in a moment."
_PERMANENT = ("401", "403", "invalid_api_key", "invalid api key", "unauthorized", "quota exceeded")


def recovery_enabled() -> bool:
    return os.getenv("RAFIQ_NODE_RECOVERY", "").strip().lower() in ("1", "true", "yes", "on")


def _settings():
    attempts = max(1, int(os.getenv("RAFIQ_NODE_ATTEMPTS", "2")))
    delay = max(0.0, float(os.getenv("RAFIQ_NODE_RETRY_DELAY", "0.5")))
    return attempts, delay


def _is_permanent(exc: Exception) -> bool:
    text = str(exc).lower()
    return any(m in text for m in _PERMANENT)


def failure_update(name: str, exc: Exception) -> dict:
    """What the graph gets when a node gave up."""
    logger.error("node %s failed after retries: %s: %s", name, type(exc).__name__, exc)
    if name in POST_STEPS:
        return {}
    return {"chat_reply": FRIENDLY, "current_step": f"{name}_failed"}


async def call_node_async(name, fn, state):
    if not recovery_enabled():
        return await fn(state)
    attempts, delay = _settings()
    last = None
    for i in range(1, attempts + 1):
        try:
            return await fn(state)
        except Exception as exc:  # noqa: BLE001
            last = exc
            if _is_permanent(exc) or i == attempts:
                break
            logger.warning("node %s try %d/%d failed: %s", name, i, attempts, exc)
            await asyncio.sleep(delay)
    return failure_update(name, last)


def call_node_sync(name, fn, state):
    if not recovery_enabled():
        return fn(state)
    attempts, delay = _settings()
    last = None
    for i in range(1, attempts + 1):
        try:
            return fn(state)
        except Exception as exc:  # noqa: BLE001
            last = exc
            if _is_permanent(exc) or i == attempts:
                break
            logger.warning("node %s try %d/%d failed: %s", name, i, attempts, exc)
            time.sleep(delay)
    return failure_update(name, last)
