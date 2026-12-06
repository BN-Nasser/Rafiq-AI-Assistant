"""Safe numeric parsing for values from external or user-editable sources.

int()/float() raise ValueError/TypeError on bad input. When the value comes
from a JSON state file, an external API response, or a query param, a single
bad value should not crash the caller — fall back to a default instead.
"""

from typing import Any


def safe_int(value: Any, default: int = 0) -> int:
    """Parse value as int, returning default when it is not numeric."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def safe_float(value: Any, default: float = 0.0) -> float:
    """Parse value as float, returning default when it is not numeric."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return default
