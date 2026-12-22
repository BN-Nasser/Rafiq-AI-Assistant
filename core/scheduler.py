"""Proactive scheduler design (pure planning layer).

Rafiq already has APScheduler wiring (agents/services/cron_scheduler.py).
This module adds the premium layer on top: named proactive checks with
quiet hours and dedupe, so Rafiq can surface useful things (briefings,
reminders, health) without spamming. Planning is pure; execution stays
with the existing cron service.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import os
from datetime import datetime, time


@dataclass(frozen=True)
class ProactiveCheck:
    name: str
    cron: str                 # standard 5-field cron expression
    description: str
    quiet_hours: tuple[time, time] | None = (time(23, 0), time(7, 0))
    dedupe_key: str = ""      # same key => notify once per window


@dataclass
class ProactivePlanner:
    checks: list[ProactiveCheck] = field(default_factory=list)
    _seen: set[str] = field(default_factory=set)

    def add(self, check: ProactiveCheck) -> None:
        if any(c.name == check.name for c in self.checks):
            raise ValueError(f"duplicate check: {check.name}")
        self.checks.append(check)

    @staticmethod
    def in_quiet_hours(check: ProactiveCheck, when: datetime) -> bool:
        if not check.quiet_hours:
            return False
        start, end = check.quiet_hours
        now = when.time()
        if start <= end:
            return start <= now < end
        return now >= start or now < end  # wraps midnight

    def should_notify(self, check: ProactiveCheck, when: datetime) -> bool:
        if self.in_quiet_hours(check, when):
            return False
        key = check.dedupe_key or check.name
        stamp = f"{key}:{when:%Y-%m-%d}"
        if stamp in self._seen:
            return False
        self._seen.add(stamp)
        return True


def proactive_enabled(env=None) -> bool:
    """Proactive checks are opt-in: RAFIQ_PROACTIVE=1 enables them."""
    env = os.environ if env is None else env
    return str(env.get("RAFIQ_PROACTIVE", "")).strip().lower() in ("1", "true", "yes")


def default_checks() -> list[ProactiveCheck]:
    return [
        ProactiveCheck("morning-briefing", "0 8 * * *",
                       "Daily briefing: calendar, tasks, important mail"),
        ProactiveCheck("evening-review", "0 21 * * *",
                       "Evening review: done today, tomorrow preview"),
        ProactiveCheck("health-check", "*/30 * * * *",
                       "Service health; notify only on degradation",
                       quiet_hours=None),
    ]
