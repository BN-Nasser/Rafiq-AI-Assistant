# Lazy imports to prevent a single missing dependency (e.g. scrapling)
# from crashing the entire scout_agent.tools package.

def __getattr__(name):
    """Lazy-load tools on first access."""
    _map = {
        "DevToTool": "agents.scout_agent.tools.devto_tool",
        "DailyDevTool": "agents.scout_agent.tools.dailydev_tool",
        "DuckDuckGoTool": "agents.scout_agent.tools.duckduckgo_tool",
        "FilterTool": "agents.scout_agent.tools.filter_tool",
        "HackerNewsTool": "agents.scout_agent.tools.hackernews_tool",
        "SchedulerTool": "agents.scout_agent.tools.scheduler_tool",
        "SearchTool": "agents.scout_agent.tools.search_tool",
        "SourceManagerTool": "agents.scout_agent.tools.source_manager_tool",
    }
    if name in _map:
        import importlib
        module = importlib.import_module(_map[name])
        return getattr(module, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

__all__ = [
    "SearchTool",
    "SourceManagerTool",
    "FilterTool",
    "SchedulerTool",
    "DailyDevTool",
    "DuckDuckGoTool",
    "HackerNewsTool",
    "DevToTool",
]