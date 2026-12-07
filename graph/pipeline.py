"""graph/pipeline.py - builds the LangGraph state machine that handles every request.

What it does:
    Registers one node per agent, then wires the edges:
    parallel_init -> router -> (one agent node) -> skill_extraction -> memory_store -> END.

Main pieces:
    parallel_init_node - runs memory recall and skill retrieval at the same time.
    route_after_router - maps the router's chosen "block" to the next node name.
    route_after_email / route_after_file - optional follow-up hops after those agents.
    build_pipeline - creates and compiles the graph (called once at startup).

Depends on: graph/nodes.py (node functions), graph/state.py (GraphState).
"""
from langgraph.graph import StateGraph, END
from graph.state import GraphState
from graph.nodes import (
    memory_recall_node, router_agent_node, memory_store_node,
    chat_node, briefing_node, email_node, file_node, meeting_node,
    memory_op_node, dynamic_node, computer_use_node, code_node,
    task_aggregator_node, task_planner_node,
    scout_setup_node, scout_search_node, scout_filter_node, scout_report_node,
    skill_retrieval_node, skill_extraction_node,
    spotify_node, wallet_node, swe_node, mcp_node, gamification_node, github_node,
    presentation_agent_node
)
import asyncio
import inspect
import logging

from utils.trace import trace_step
from utils.recovery import call_node_async, call_node_sync

logger = logging.getLogger(__name__)


# ── Parallel Init Node ─────────────────────────────────────────────────────────
# Runs memory_recall and skill_retrieval concurrently to save ~500ms-1s per request

async def parallel_init_node(state: GraphState) -> dict:
    """
    Fan-out: runs memory_recall and skill_retrieval concurrently.
    Merges results into the state before passing to the router.
    """
    async def _safe_memory(s):
        try:
            return await memory_recall_node(s)
        except Exception as e:
            logger.warning(f"[ParallelInit] memory_recall failed: {e}")
            return {}

    async def _safe_skills(s):
        try:
            return await skill_retrieval_node(s)
        except Exception as e:
            logger.warning(f"[ParallelInit] skill_retrieval failed: {e}")
            return {}

    # Run both concurrently
    memory_result, skill_result = await asyncio.gather(
        _safe_memory(state),
        _safe_skills(state)
    )

    # Merge results (memory first, then skills overlay)
    merged = {}
    if memory_result:
        merged.update(memory_result)
    if skill_result:
        merged.update(skill_result)
    
    merged["current_step"] = "parallel_init_done"
    return merged
def route_after_router(state: GraphState) -> str:
    """Return the name of the node that handles the router's selected block ("done" if unknown)."""
    block = state.get("selected_block")
    BLOCK_TO_NODE = {
        # Core Blocks (Standard Router Vocabulary)
        "chat":              "chat",
        "github":            "github",
        "email":             "email",
        "meeting":           "meeting",
        "computer_use":      "computer_use",
        "code_execution":    "code",
        "file_intelligence": "file",
        "daily_briefing":    "task_aggregator",
        "task_execution":    "task_planner",
        "topic_report":      "scout_setup",
        "deep_report":       "scout_setup",
        "spotify":           "spotify",
        "wallet":            "wallet",
        "swe_runner":        "swe_runner",
        "mcp":               "mcp",
        "gamification":      "gamification",
        "presentation":      "presentation",
        
        # Legacy / Alias Mappings
        "meeting_notes":     "meeting",
        "file_analysis":     "file",
        "code_generation":   "code",
        "scout":             "scout_setup",
        "briefing":          "briefing",
        "dynamic_agent":     "dynamic",
        "task_approve":      "task_planner",
        "task_edit":         "task_planner",
    }
    if block == "deep_report":
        return "file" if state.get("uploaded_files") else "scout_setup"
    return BLOCK_TO_NODE.get(block, "done")


def route_after_email(state: GraphState) -> str:
    """After email: continue to the scout chain for a daily briefing, otherwise finish."""
    return "scout_setup" if state.get("selected_block") == "daily_briefing" else "done"


def route_after_file(state: GraphState) -> str:
    """After file analysis: deep reports go to scout, file analysis goes to memory_op, else finish."""
    block = state.get("selected_block")
    if block == "deep_report":
        return "scout_setup"
    if block == "file_analysis":
        return "memory_op"
    return "done"


def _traced(name: str, fn):
    """Wrap a node so every run logs one line: step name, status, milliseconds."""
    if inspect.iscoroutinefunction(fn):
        async def wrapper(state):
            with trace_step(f"node.{name}", run_id=(state or {}).get("session_id")):
                return await call_node_async(name, fn, state)
    else:
        def wrapper(state):
            with trace_step(f"node.{name}", run_id=(state or {}).get("session_id")):
                return call_node_sync(name, fn, state)
    wrapper.__name__ = getattr(fn, "__name__", name)
    return wrapper


def build_pipeline():
    """Build and compile the full request graph; the compiled graph is what the server invokes."""
    g = StateGraph(GraphState)

    # Every node added below is traced (see _traced). Behavior is unchanged.
    _add_node = g.add_node
    g.add_node = lambda name, fn, *a, **k: _add_node(name, _traced(name, fn), *a, **k)

    # ── Phase 1: Parallel Init (memory + skills concurrently) ──
    g.add_node("parallel_init",  parallel_init_node)
    g.add_node("router",         router_agent_node)

    # ── Phase 2: Agent Nodes ──
    g.add_node("chat",            chat_node)
    g.add_node("briefing",        briefing_node)
    g.add_node("task_aggregator", task_aggregator_node)
    g.add_node("email",           email_node)
    g.add_node("file",            file_node)
    g.add_node("meeting",         meeting_node)
    g.add_node("memory_op",       memory_op_node)
    g.add_node("dynamic",         dynamic_node)
    g.add_node("computer_use",    computer_use_node)
    g.add_node("code",            code_node)
    g.add_node("scout_setup",     scout_setup_node)
    g.add_node("scout_search",    scout_search_node)
    g.add_node("scout_filter",    scout_filter_node)
    g.add_node("scout_report",    scout_report_node)
    g.add_node("spotify",         spotify_node)
    g.add_node("wallet",          wallet_node)
    g.add_node("swe_runner",      swe_node)
    g.add_node("mcp",             mcp_node)
    g.add_node("github",          github_node)
    g.add_node("task_planner",    task_planner_node)
    g.add_node("gamification",    gamification_node)
    g.add_node("presentation",    presentation_agent_node)

    # ── Phase 3: Post-processing ──
    g.add_node("skill_extraction", skill_extraction_node)
    g.add_node("memory_store",     memory_store_node)

    # ── Edges ──
    # Entry: parallel_init (memory + skills run together) → router
    g.set_entry_point("parallel_init")
    g.add_edge("parallel_init", "router")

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
        "chat":            "chat",
        "spotify":         "spotify",
        "wallet":          "wallet",
        "swe_runner":      "swe_runner",
        "mcp":             "mcp",
        "github":          "github",
        "gamification":    "gamification",
        "task_planner":    "task_planner",
        "presentation":    "presentation",
        "done":            "skill_extraction",
    })

    g.add_edge("scout_setup",     "scout_search")
    g.add_edge("scout_search",    "scout_filter")
    g.add_edge("scout_filter",    "scout_report")

    g.add_edge("task_aggregator", "briefing")

    g.add_conditional_edges("email", route_after_email, {
        "scout_setup": "scout_setup",
        "done":        "skill_extraction",
    })
    g.add_conditional_edges("file", route_after_file, {
        "scout_setup": "scout_setup",
        "memory_op":   "memory_op",
        "done":        "skill_extraction",
    })

    for node in ("chat", "meeting", "memory_op", "dynamic", "computer_use", "code", "spotify", "wallet", "swe_runner", "mcp", "github", "gamification", "task_planner", "presentation"):
        g.add_edge(node, "skill_extraction")

    g.add_edge("scout_report",    "skill_extraction")
    g.add_edge("briefing",        "skill_extraction")
    g.add_edge("skill_extraction", "memory_store")
    g.add_edge("memory_store", END)

    return g.compile()


# ── Shared compiled instance ─────────────────────────────────────────────────
# Compiling the graph costs time and allocations; do it once per process.
_pipeline_instance = None
import threading as _threading
_pipeline_lock = _threading.Lock()


def get_pipeline():
    """Return the shared compiled pipeline, building it once per process."""
    global _pipeline_instance
    if _pipeline_instance is None:
        with _pipeline_lock:
            if _pipeline_instance is None:
                _pipeline_instance = build_pipeline()
    return _pipeline_instance
