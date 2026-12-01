"""Offline: a reply-ON group contact gets a clean context. The owner path is unchanged (fake agents)."""
import asyncio
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

PERSONA = {"group_id": "g", "group_name": "Family", "personality": "friendly", "display_name": "", "custom_prompt": ""}


def _fake(monkeypatch):
    calls = []
    mem = types.ModuleType("agents.memory_agent.agent")

    async def recall(state):
        calls.append("recall")
        return {"memory_context": "OWNER SECRET", "memory_results": [1]}

    class Mgr:
        def get_conversation_buffer(self):
            calls.append("buffer")
            return ["owner said X"]

        def add_to_buffer(self, *a):
            calls.append("add_to_buffer")

    async def bg(state):
        calls.append("bg_store")

    mem.memory_recall_node = recall
    mem.memory_store_node = bg
    mem.get_memory_manager = lambda: Mgr()
    skills = types.ModuleType("agents.skill_agent.skill_manager")

    class SM:
        def find_relevant_skills(self, t):
            calls.append("skills")
            return [{"content": "owner skill"}]

        def extract_skill(self, **k):
            calls.append("extract")
    skills.skill_manager = SM()
    rt = types.ModuleType("agents.router_agent.core")
    rt.run = lambda state: (calls.append("router") or {"selected_block": "email", "intent": "email"})
    for n in ("agents", "agents.memory_agent", "agents.skill_agent", "agents.router_agent"):
        monkeypatch.setitem(sys.modules, n, sys.modules.get(n) or types.ModuleType(n))
    monkeypatch.setitem(sys.modules, "agents.memory_agent.agent", mem)
    monkeypatch.setitem(sys.modules, "agents.skill_agent.skill_manager", skills)
    monkeypatch.setitem(sys.modules, "agents.router_agent.core", rt)
    return calls


def _run(coro):
    return asyncio.run(coro)


def test_group_contact_gets_clean_context(monkeypatch):
    calls = _fake(monkeypatch)
    from graph import nodes
    st = {"user_input": "hi", "group_persona": PERSONA}
    r = _run(nodes.memory_recall_node(dict(st)))
    assert r["memory_context"] == "" and r["memory_results"] == []
    _run(nodes.skill_retrieval_node(dict(st)))
    r = _run(nodes.router_agent_node(dict(st)))
    assert r["selected_block"] == "chat" and r["intent"] == "chat"
    _run(nodes.memory_store_node({**st, "chat_reply": "hello"}))
    _run(nodes.skill_extraction_node({**st, "task_successful": True}))
    assert calls == [], f"owner data touched: {calls}"


def test_owner_path_unchanged(monkeypatch):
    calls = _fake(monkeypatch)
    from graph import nodes
    st = {"user_input": "hi"}
    r = _run(nodes.memory_recall_node(dict(st)))
    assert r["memory_context"] == "OWNER SECRET"
    _run(nodes.skill_retrieval_node(dict(st)))
    r = _run(nodes.router_agent_node(dict(st)))
    assert r["selected_block"] == "email"
    _run(nodes.skill_extraction_node({**st, "task_successful": True}))
    assert {"recall", "skills", "router", "extract"} <= set(calls)
