"""Retry with exponential backoff + jitter, and a tiny circuit breaker.

Use for flaky external calls (LLM, HTTP, bridges). Never retry
non-idempotent destructive actions automatically: pass
`idempotent=False` and the first failure is raised immediately.
"""
from __future__ import annotations

import random
import time
from typing import Callable, TypeVar

T = TypeVar("T")


def retry_call(fn: Callable[[], T], *, attempts: int = 3,
               base_delay: float = 0.5, max_delay: float = 8.0,
               idempotent: bool = True,
               retry_on: tuple[type[BaseException], ...] = (Exception,),
               sleep: Callable[[float], None] = time.sleep) -> T:
    if attempts < 1:
        raise ValueError("attempts must be >= 1")
    if not idempotent:
        attempts = 1
    last: BaseException | None = None
    for attempt in range(attempts):
        try:
            return fn()
        except retry_on as exc:  # noqa: BLE001 - re-raised below
            last = exc
            if attempt == attempts - 1:
                break
            delay = min(max_delay, base_delay * (2 ** attempt))
            sleep(delay + random.uniform(0, delay * 0.25))
    assert last is not None
    raise last


class CircuitBreaker:
    """Open after `failures` consecutive errors; half-open after cooldown."""

    def __init__(self, *, failures: int = 5, cooldown: float = 60.0,
                 clock: Callable[[], float] = time.monotonic):
        self.failures = failures
        self.cooldown = cooldown
        self.clock = clock
        self._count = 0
        self._opened_at: float | None = None

    @property
    def is_open(self) -> bool:
        if self._opened_at is None:
            return False
        if self.clock() - self._opened_at >= self.cooldown:
            self._opened_at = None
            self._count = 0
            return False
        return True

    def call(self, fn: Callable[[], T]) -> T:
        if self.is_open:
            raise RuntimeError("circuit breaker open")
        try:
            result = fn()
        except Exception:
            self._count += 1
            if self._count >= self.failures:
                self._opened_at = self.clock()
            raise
        self._count = 0
        return result
