from langgraph.graph import StateGraph, END
from graph.state import GraphState
from graph.nodes import (
    memory_recall_node, router_agent_node, memory_store_node,
    chat_node, briefing_node, email_node, file_node, meeting_node,
    memory_op_node, github_node, dynamic_node, computer_use_node, code_node,
    task_aggregator_node,
    scout_setup_node, scout_search_node, scout_filter_node, scout_report_node,
)


def route_after_router(state: GraphState) -> str:
    block = state.get("selected_block")
    BLOCK_TO_NODE = {
        "daily_briefing":    "briefing",
        "email":             "email",
        "meeting":           "meeting",
        "file_intelligence": "file",
        "dynamic":           "dynamic",
        "computer_use":      "computer_use",
        "code_execution":    "code",
        "task_execution":    "code",
        "task_approve":      "code",
        "task_edit":         "code",
        "github":            "github",
        "chat":              "chat",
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


def build_pipeline():
    g = StateGraph(GraphState)

    g.add_node("memory_recall",   memory_recall_node)
    g.add_node("router",          router_agent_node)
    g.add_node("chat",            chat_node)
    g.add_node("briefing",        briefing_node)
    g.add_node("task_aggregator", task_aggregator_node)
    g.add_node("email",           email_node)
    g.add_node("file",            file_node)
    g.add_node("meeting",         meeting_node)
    g.add_node("memory_op",       memory_op_node)
    g.add_node("github",          github_node)
    g.add_node("dynamic",         dynamic_node)
    g.add_node("computer_use",    computer_use_node)
    g.add_node("code",            code_node)
    g.add_node("scout_setup",     scout_setup_node)
    g.add_node("scout_search",    scout_search_node)
    g.add_node("scout_filter",    scout_filter_node)
    g.add_node("scout_report",    scout_report_node)
    g.add_node("memory_store",    memory_store_node)

    g.set_entry_point("memory_recall")
    g.add_edge("memory_recall", "router")

    g.add_conditional_edges("router", route_after_router, {
        "briefing":        "briefing",
        "task_aggregator": "task_aggregator",
        "email":           "email",
        "scout_setup":     "scout_setup",
        "file":            "file",
        "meeting":         "meeting",
        "dynamic":         "dynamic",
        "computer_use":    "computer_use",
        "code":            "code",
        "github":          "github",
        "chat":            "chat",
        "done":            "memory_store",
    })

    g.add_edge("scout_setup",     "scout_search")
    g.add_edge("scout_search",    "scout_filter")
    g.add_edge("scout_filter",    "scout_report")
    g.add_edge("scout_report",    "memory_store")

    g.add_edge("task_aggregator", "briefing")
    g.add_edge("briefing",        "memory_store")

    g.add_conditional_edges("email", route_after_email, {
        "scout_setup": "scout_setup",
        "done":        "memory_store",
    })
    g.add_conditional_edges("file", route_after_file, {
        "scout_setup": "scout_setup",
        "memory_op":   "memory_op",
        "done":        "memory_store",
    })

    for node in ("chat", "meeting", "memory_op", "dynamic", "computer_use", "code", "github"):
        g.add_edge(node, "memory_store")

    g.add_edge("memory_store", END)

    return g.compile()
