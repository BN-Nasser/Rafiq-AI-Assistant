# Lazy imports to prevent circular/missing-dependency crashes.
# web_search_agent imports search_tool directly and should not
# trigger the full ScoutAgent + FilterTool chain.

def __getattr__(name):
    if name == "ScoutAgent":
        from agents.scout_agent.agent import ScoutAgent
        return ScoutAgent
    if name == "run":
        from agents.scout_agent.agent import run
        return run
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

__all__ = ["ScoutAgent", "run"]