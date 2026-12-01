"""Offline pipeline checks: the real routing graph, fake agent nodes.

Every agent node is replaced by a tiny fake that records its name, so no
model, key, network or database is touched.

Run:  python -m pytest tests/test_pipeline_offline.py --noconftest
"""
import asyncio
import sys
import types

import pytest

pytest.importorskip("langgraph")

NODE_NAMES = [
    "memory_recall_node", "router_agent_node", "memory_store_node",
    "chat_node", "briefing_node", "email_node", "file_node", "meeting_node",
    "memory_op_node", "dynamic_node", "computer_use_node", "code_node",
    "task_aggregator_node", "task_planner_node",
    "scout_setup_node", "scout_search_node", "scout_filter_node", "scout_report_node",
    "skill_retrieval_node", "skill_extraction_node",
    "spotify_node", "wallet_node", "swe_node", "mcp_node", "gamification_node", "github_node",
    "presentation_agent_node",
]


CALLS: list = []   # order in which fake nodes ran


def _fake(name):
    async def node(state):
        CALLS.append(name)
        return {}
    node.__name__ = name
    return node


@pytest.fixture()
def pipeline_module(monkeypatch):
    CALLS.clear()
    fake = types.ModuleType("graph.nodes")
    for n in NODE_NAMES:
        setattr(fake, n, _fake(n))
    monkeypatch.setitem(sys.modules, "graph.nodes", fake)
    sys.modules.pop("graph.pipeline", None)
    import graph.pipeline as pipeline
    yield pipeline
    sys.modules.pop("graph.pipeline", None)


def test_pipeline_builds(pipeline_module):
    assert pipeline_module.build_pipeline() is not None


def test_every_block_routes_to_a_real_node(pipeline_module):
    blocks = ["chat", "github", "email", "meeting", "computer_use", "code_execution",
              "file_intelligence", "daily_briefing", "task_execution", "topic_report",
              "spotify", "wallet", "swe_runner", "mcp", "gamification", "presentation",
              "scout", "dynamic_agent", "unknown_block"]
    graph = pipeline_module.build_pipeline().get_graph()
    names = set(graph.nodes)
    for b in blocks:
        target = pipeline_module.route_after_router({"selected_block": b})
        assert target in {"done", "chat", "github", "email", "meeting", "computer_use", "code",
                          "file", "task_aggregator", "task_planner", "scout_setup", "spotify",
                          "wallet", "swe_runner", "mcp", "gamification", "presentation",
                          "dynamic", "briefing"}, (b, target)
        # "done" is wired to skill_extraction, everything else is a node of the same name
        assert (target == "done") or (target in names), (b, target)


def _run(pipeline_module, block):
    async def fake_router(state):
        CALLS.append("router_agent_node")
        return {"selected_block": block}

    pipeline_module.router_agent_node = fake_router
    asyncio.run(pipeline_module.build_pipeline().ainvoke({"user_input": "hi"}))
    return list(CALLS)


def test_chat_message_goes_through_memory_and_skills(pipeline_module):
    calls = _run(pipeline_module, "chat")
    assert "router_agent_node" in calls and "chat_node" in calls
    assert calls.index("chat_node") < calls.index("skill_extraction_node") < calls.index("memory_store_node")


def test_unknown_block_skips_agents_but_still_stores_memory(pipeline_module):
    calls = _run(pipeline_module, "nothing_matches")
    assert "chat_node" not in calls
    assert calls[-1] == "memory_store_node"


def test_memory_and_skills_run_before_router(pipeline_module):
    calls = _run(pipeline_module, "chat")
    router_at = calls.index("router_agent_node")
    assert "memory_recall_node" in calls[:router_at] and "skill_retrieval_node" in calls[:router_at]


def test_every_node_run_is_traced(pipeline_module, caplog):
    caplog.set_level("INFO", logger="Rafiq.Trace")
    _run(pipeline_module, "chat")
    text = caplog.text
    for step in ("node.parallel_init", "node.router", "node.chat", "node.skill_extraction", "node.memory_store"):
        assert f"step={step} status=ok" in text, step
