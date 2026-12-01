"""A small tool registry: one place to register tools and call them the same way.

Every call returns a ToolResult (never raises), is timed, and checks that
required arguments are present. Nothing in Rafiq calls this yet; new tools
can use it, existing agents are unchanged.
"""
import inspect
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Optional, Tuple

from utils.trace import trace_step


@dataclass
class ToolResult:
    ok: bool
    data: Any = None
    error: Optional[str] = None
    ms: int = 0


@dataclass
class _Tool:
    fn: Callable
    description: str = ""
    required: Tuple[str, ...] = field(default_factory=tuple)


class ToolRegistry:
    def __init__(self):
        self._tools: Dict[str, _Tool] = {}

    def register(self, name: str, fn: Callable, description: str = "", required=()) -> None:
        if name in self._tools:
            raise ValueError(f"tool already registered: {name}")
        self._tools[name] = _Tool(fn, description, tuple(required))

    def names(self):
        return sorted(self._tools)

    def describe(self) -> Dict[str, str]:
        return {n: t.description for n, t in self._tools.items()}

    def _check(self, name: str, kwargs: dict) -> Optional[str]:
        tool = self._tools.get(name)
        if tool is None:
            return f"unknown tool: {name}"
        missing = [r for r in tool.required if r not in kwargs]
        if missing:
            return f"missing arguments for {name}: {', '.join(missing)}"
        return None

    def call(self, name: str, /, **kwargs) -> ToolResult:
        problem = self._check(name, kwargs)
        if problem:
            return ToolResult(False, error=problem)
        start = time.perf_counter()
        try:
            with trace_step(f"tool.{name}"):
                data = self._tools[name].fn(**kwargs)
            return ToolResult(True, data, ms=int((time.perf_counter() - start) * 1000))
        except Exception as exc:  # noqa: BLE001
            return ToolResult(False, error=f"{type(exc).__name__}: {exc}",
                              ms=int((time.perf_counter() - start) * 1000))

    async def acall(self, name: str, /, **kwargs) -> ToolResult:
        problem = self._check(name, kwargs)
        if problem:
            return ToolResult(False, error=problem)
        start = time.perf_counter()
        try:
            with trace_step(f"tool.{name}"):
                data = self._tools[name].fn(**kwargs)
                if inspect.isawaitable(data):
                    data = await data
            return ToolResult(True, data, ms=int((time.perf_counter() - start) * 1000))
        except Exception as exc:  # noqa: BLE001
            return ToolResult(False, error=f"{type(exc).__name__}: {exc}",
                              ms=int((time.perf_counter() - start) * 1000))
