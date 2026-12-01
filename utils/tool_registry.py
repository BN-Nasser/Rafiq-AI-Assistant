"""A small tool registry: one place to register tools and call them the same way.

Every call returns a ToolResult (never raises), is timed, and checks that
required arguments are present.

One real path uses it: the web search node in graph/nodes.py. It is OFF by
default. Turn it on with the environment variable  RAFIQ_TOOL_REGISTRY=1.
When off, the node calls the search tool directly, exactly as before.
"""
import inspect
import os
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


def registry_enabled() -> bool:
    return os.getenv("RAFIQ_TOOL_REGISTRY", "").strip().lower() in ("1", "true", "yes", "on")


_default: Optional[ToolRegistry] = None
_web_search_tool = None


def _web_search(query: str, max_results: int = 5):
    global _web_search_tool
    if _web_search_tool is None:
        from agents.tools.web_search import WebSearch
        _web_search_tool = WebSearch()
    return _web_search_tool.search(query, max_results=max_results)


def get_default_registry() -> ToolRegistry:
    """The shared registry. Tools are added here as more agents move onto it."""
    global _default
    if _default is None:
        reg = ToolRegistry()
        reg.register("web_search", _web_search, "Search the open web", required=("query",))
        _default = reg
    return _default
