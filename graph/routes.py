"""
graph/routes.py — All routing logic for the pipeline.
Clean, deterministic routing functions.
"""
from graph.state import GraphState


def route_after_router(state: GraphState) -> str:
    """Main routing decision after the router agent."""
    block = state.get("selected_block")

    BLOCK_TO_NODE = {
        "daily_briefing": "briefing",
        "email":          "email",
        "meeting":        "meeting",
        "file_intelligence": "file",
        "dynamic":        "dynamic",
        "computer_use":   "computer_use",
        "code_execution": "code",
        "task_execution": "code",
        "task_approve":   "code",
        "task_edit":      "code",
        "github":         "github",
        "chat":           "chat",
    }

    if block == "deep_report":
        return "file" if state.get("uploaded_files") else "scout_setup"

    return BLOCK_TO_NODE.get(block, "done")





def route_after_email(state: GraphState) -> str:
    return "scout_setup" if state.get("selected_block") == "daily_briefing" else "done"


def route_after_file(state: GraphState) -> str:
    block = state.get("selected_block")
    if block == "deep_report":
        return "scout_setup"
    if block == "file_analysis":
        return "memory_op"
    return "done"
