"""
utils/model_fallback.py — Model Fallback Chain
Inspired by OpenClaw's model-fallback.ts.
Provides automatic failover when a model is rate-limited, down, or timing out.
"""

import time
import logging
from typing import Optional

logger = logging.getLogger(__name__)

# Default fallback chains per task type
DEFAULT_CHAINS = {
    "chat":    ["gemini-2.0-flash", "gemini-2.0-flash-lite", "qwen3:4b"],
    "router":  ["gemini-2.0-flash-lite", "qwen3:4b"],
    "scout":   ["gemini-2.0-flash", "gemini-2.0-flash-lite"],
    "code":    ["gemini-2.0-flash", "qwen3:4b"],
    "summary": ["gemini-2.0-flash-lite", "qwen3:4b"],
}

# Cooldown tracking: model_name -> (fail_time, cooldown_seconds)
_cooldowns: dict[str, tuple[float, float]] = {}


class AllModelsFailedError(Exception):
    """Raised when every model in the fallback chain has failed."""
    def __init__(self, task: str, errors: list):
        self.task = task
        self.errors = errors
        summary = "; ".join(f"{e['model']}: {e['error']}" for e in errors)
        super().__init__(f"All models failed for task '{task}': {summary}")


def get_fallback_chain(task: str, config: Optional[dict] = None) -> list[str]:
    """Get the ordered list of fallback models for a task."""
    chains = config or DEFAULT_CHAINS
    chain = chains.get(task, chains.get("chat", ["gemini-2.0-flash"]))
    # Filter out models currently in cooldown
    now = time.time()
    available = []
    for model in chain:
        cd = _cooldowns.get(model)
        if cd is None or (now - cd[0]) > cd[1]:
            available.append(model)
            # Clear expired cooldown
            if cd and (now - cd[0]) > cd[1]:
                del _cooldowns[model]
        else:
            remaining = cd[1] - (now - cd[0])
            logger.debug(f"[Fallback] {model} in cooldown ({remaining:.0f}s remaining)")
    return available if available else chain  # if all in cooldown, try anyway


def mark_cooldown(model: str, duration: float = 60.0):
    """Put a model in cooldown after failure."""
    _cooldowns[model] = (time.time(), duration)
    logger.warning(f"[Fallback] {model} marked for {duration}s cooldown")


def clear_cooldown(model: str):
    """Manually clear a model's cooldown (e.g., after successful probe)."""
    if model in _cooldowns:
        del _cooldowns[model]
        logger.info(f"[Fallback] {model} cooldown cleared")


def clear_all_cooldowns():
    """Reset all cooldowns."""
    _cooldowns.clear()


async def invoke_with_fallback(task: str, messages: list, create_llm_fn, config: Optional[dict] = None):
    """
    Try each model in the fallback chain until one succeeds.

    Args:
        task: Task type (e.g., "chat", "router")
        messages: The messages to send
        create_llm_fn: Callable(model_name) -> LLM instance with .ainvoke()
        config: Optional custom fallback chains

    Returns:
        The successful LLM response

    Raises:
        AllModelsFailedError if every model fails
    """
    chain = get_fallback_chain(task, config)
    errors = []

    for model_name in chain:
        try:
            logger.info(f"[Fallback] Trying {model_name} for task '{task}'")
            llm = create_llm_fn(model_name)
            result = await llm.ainvoke(messages)

            # Success! Clear any cooldown for this model
            clear_cooldown(model_name)
            return result

        except Exception as e:
            error_str = str(e)
            errors.append({"model": model_name, "error": error_str})

            # Determine cooldown duration based on error type
            if "rate" in error_str.lower() or "429" in error_str:
                mark_cooldown(model_name, duration=120.0)  # 2 min for rate limits
            elif "timeout" in error_str.lower() or "timed out" in error_str.lower():
                mark_cooldown(model_name, duration=30.0)   # 30s for timeouts
            else:
                mark_cooldown(model_name, duration=60.0)   # 1 min default

            logger.warning(f"[Fallback] {model_name} failed: {error_str}")
            continue

    raise AllModelsFailedError(task, errors)


def get_health_status() -> dict:
    """Return current health status of all known models."""
    now = time.time()
    status = {}
    for model, (fail_time, duration) in _cooldowns.items():
        remaining = duration - (now - fail_time)
        status[model] = {
            "healthy": remaining <= 0,
            "cooldown_remaining": max(0, remaining),
        }
    return status
