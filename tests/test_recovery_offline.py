"""Offline checks for node recovery and the tool registry. No network, no keys.

Run:  python -m pytest tests/test_recovery_offline.py --noconftest
"""
import asyncio
import sys
import types

import pytest

import utils.recovery as rec
from utils.tool_registry import ToolRegistry


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    monkeypatch.setenv("RAFIQ_NODE_RETRY_DELAY", "0")


class Flaky:
    def __init__(self, fail_times, error=RuntimeError("glitch")):
        self.calls, self.fail_times, self.error = 0, fail_times, error

    async def __call__(self, state):
        self.calls += 1
        if self.calls <= self.fail_times:
            raise self.error
        return {"ok": True}


def test_off_by_default_error_still_raises(monkeypatch):
    monkeypatch.delenv("RAFIQ_NODE_RECOVERY", raising=False)
    node = Flaky(1)
    with pytest.raises(RuntimeError):
        asyncio.run(rec.call_node_async("chat", node, {}))
    assert node.calls == 1


def test_on_retries_then_succeeds(monkeypatch):
    monkeypatch.setenv("RAFIQ_NODE_RECOVERY", "1")
    node = Flaky(1)
    assert asyncio.run(rec.call_node_async("chat", node, {})) == {"ok": True}
    assert node.calls == 2


def test_on_gives_friendly_reply_after_retries(monkeypatch):
    monkeypatch.setenv("RAFIQ_NODE_RECOVERY", "1")
    node = Flaky(9)
    out = asyncio.run(rec.call_node_async("email", node, {}))
    assert out["chat_reply"] == rec.FRIENDLY and out["current_step"] == "email_failed"
    assert node.calls == 2


def test_on_bad_key_is_not_retried(monkeypatch):
    monkeypatch.setenv("RAFIQ_NODE_RECOVERY", "1")
    node = Flaky(9, error=RuntimeError("401 Unauthorized"))
    asyncio.run(rec.call_node_async("chat", node, {}))
    assert node.calls == 1


def test_cleanup_step_failure_is_swallowed(monkeypatch):
    monkeypatch.setenv("RAFIQ_NODE_RECOVERY", "1")
    assert asyncio.run(rec.call_node_async("memory_store", Flaky(9), {})) == {}


def test_sync_nodes_follow_the_same_rules(monkeypatch):
    monkeypatch.setenv("RAFIQ_NODE_RECOVERY", "1")
    calls = []

    def node(state):
        calls.append(1)
        if len(calls) < 2:
            raise RuntimeError("glitch")
        return {"ok": True}

    assert rec.call_node_sync("code", node, {}) == {"ok": True}


def test_tool_registry_ok_error_missing_unknown():
    reg = ToolRegistry()
    reg.register("add", lambda a, b: a + b, "adds", required=("a", "b"))
    reg.register("boom", lambda: 1 / 0)
    assert reg.call("add", a=1, b=2).data == 3
    assert "missing arguments" in reg.call("add", a=1).error
    assert "unknown tool" in reg.call("nope").error
    r = reg.call("boom")
    assert not r.ok and "ZeroDivisionError" in r.error
    assert reg.names() == ["add", "boom"]
    with pytest.raises(ValueError):
        reg.register("add", lambda: 0)


def test_tool_registry_async():
    async def hello(name):
        return f"hi {name}"

    reg = ToolRegistry()
    reg.register("hello", hello, required=("name",))
    assert asyncio.run(reg.acall("hello", name="x")).data == "hi x"


# --- through the real pipeline graph, fake nodes ---

@pytest.fixture()
def pipeline_with_failing_chat(monkeypatch):
    import tests.test_pipeline_offline as base  # noqa: F401  (reuses the fake node list)
    fake = types.ModuleType("graph.nodes")
    for n in base.NODE_NAMES:
        setattr(fake, n, base._fake(n))

    async def bad_chat(state):
        raise RuntimeError("chat exploded")

    async def router(state):
        return {"selected_block": "chat"}

    fake.chat_node, fake.router_agent_node = bad_chat, router
    monkeypatch.setitem(sys.modules, "graph.nodes", fake)
    sys.modules.pop("graph.pipeline", None)
    import graph.pipeline as pipeline
    yield pipeline
    sys.modules.pop("graph.pipeline", None)


def test_pipeline_default_still_crashes_like_before(pipeline_with_failing_chat, monkeypatch):
    monkeypatch.delenv("RAFIQ_NODE_RECOVERY", raising=False)
    with pytest.raises(Exception):
        asyncio.run(pipeline_with_failing_chat.build_pipeline().ainvoke({"user_input": "hi"}))


def test_pipeline_with_recovery_answers_politely(pipeline_with_failing_chat, monkeypatch):
    monkeypatch.setenv("RAFIQ_NODE_RECOVERY", "1")
    result = asyncio.run(pipeline_with_failing_chat.build_pipeline().ainvoke({"user_input": "hi"}))
    assert result["chat_reply"] == rec.FRIENDLY
