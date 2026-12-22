"""Health/status aggregation: one honest status object.

Each component reports ready/degraded/error/unknown; overall status is
the worst of them (unknown never upgrades to healthy). Pure logic so
/api/health and CLI status share the same truth.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Mapping

_ORDER = {"ready": 0, "unknown": 1, "degraded": 2, "error": 3}
_LABEL = {0: "healthy", 1: "unknown", 2: "degraded", 3: "error"}


def aggregate(components: Mapping[str, str]) -> dict:
    normalized = {}
    worst = 0
    for name, state in components.items():
        state = state if state in _ORDER else "unknown"
        normalized[name] = state
        worst = max(worst, _ORDER[state])
    if not normalized:
        worst = 1
    return {
        "status": _LABEL[worst],
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "components": normalized,
    }
