"""LangGraph durability check: a run pauses for human approval and resumes.

Builds a tiny graph with a checkpointed interrupt, simulates a restart by
rebuilding the graph against the same checkpointer, then resumes with the
approval decision. No model, key, network or database is touched.

Run:  python -m pytest tests/test_langgraph_durability_offline.py --noconftest
"""
from typing import TypedDict

import pytest

pytest.importorskip("langgraph")

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, StateGraph
from langgraph.types import Command, interrupt


class _State(TypedDict, total=False):
    steps: list
    approved: bool


def _build(checkpointer):
    def plan(state):
        return {"steps": [*state.get("steps", []), "planned"]}

    def approve(state):
        decision = interrupt({"question": "Approve this action?"})
        return {"approved": bool(decision), "steps": [*state["steps"], "approved"]}

    def act(state):
        return {"steps": [*state["steps"], "acted" if state["approved"] else "skipped"]}

    graph = StateGraph(_State)
    graph.add_node("plan", plan)
    graph.add_node("approve", approve)
    graph.add_node("act", act)
    graph.set_entry_point("plan")
    graph.add_edge("plan", "approve")
    graph.add_edge("approve", "act")
    graph.add_edge("act", END)
    return graph.compile(checkpointer=checkpointer)


def test_run_waits_for_approval_and_resumes_after_rebuild():
    checkpointer = MemorySaver()
    config = {"configurable": {"thread_id": "durability-check"}}

    paused = _build(checkpointer).invoke({"steps": []}, config)
    assert paused["steps"] == ["planned"]
    assert "__interrupt__" in paused

    # Simulate a process restart: a fresh graph over the same checkpoints
    # must still see the pending approval and resume from it.
    resumed = _build(checkpointer).invoke(Command(resume=True), config)
    assert resumed["approved"] is True
    assert resumed["steps"] == ["planned", "approved", "acted"]


def test_rejected_approval_skips_the_action():
    checkpointer = MemorySaver()
    config = {"configurable": {"thread_id": "durability-reject"}}

    _build(checkpointer).invoke({"steps": []}, config)
    resumed = _build(checkpointer).invoke(Command(resume=False), config)
    assert resumed["approved"] is False
    assert resumed["steps"][-1] == "skipped"
