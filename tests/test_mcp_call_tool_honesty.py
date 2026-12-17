"""MCP call_tool ran only coroutine handlers and let handler errors escape.

cronjob is a plain function, so awaiting its result raised
"object str can't be used in 'await' expression" on every cronjob call, and
that exception was swallowed a level up: one caller logged a warning and sent
the model no tool result at all, the other answered with a generic error. A
handler that raises now comes back as an error result, sync and async handlers
both work, and mcp_node treats a plain "Error: ..." string as a failure rather
than handing it to a formatter told to be helpful.
"""
import asyncio
import json

import graph.nodes as nodes_module
import services.mcp.server as mcp_module
import utils.llm as llm_module
from config.routes.health import _mcp_state


def _server_with(handler):
    server = mcp_module.MCPServer()
    server.tools = {}
    server.register_tool("probe", "test tool", handler)
    return server


def test_a_sync_handler_works():
    server = _server_with(lambda action: {"ok": True, "action": action})
    out = asyncio.run(server.call_tool("probe", {"action": "list"}))
    assert out == {"ok": True, "action": "list"}


def test_a_sync_handler_returning_a_string_keeps_its_string():
    server = _server_with(lambda: "Error: schedule is required for action 'create'.")
    out = asyncio.run(server.call_tool("probe", {}))
    assert out == "Error: schedule is required for action 'create'."


def test_an_async_handler_is_awaited():
    async def handler(value):
        return {"value": value}

    server = _server_with(handler)
    out = asyncio.run(server.call_tool("probe", {"value": 7}))
    assert out == {"value": 7}


def test_a_raising_handler_becomes_an_error_result():
    def handler():
        raise RuntimeError("bridge is down")

    server = _server_with(handler)
    out = asyncio.run(server.call_tool("probe", {}))
    assert isinstance(out, dict)
    assert "bridge is down" in out["error"]
    assert "RuntimeError" in out["error"]


def test_unknown_tool_is_an_error_result():
    server = _server_with(lambda: {})
    out = asyncio.run(server.call_tool("missing", {}))
    assert out == {"error": "Tool missing not found"}


def test_arguments_reach_the_handler_unchanged():
    seen = {}

    def handler(**kwargs):
        seen.update(kwargs)
        return {}

    server = _server_with(handler)
    asyncio.run(server.call_tool("probe", {"action": "list"}))
    # The server no longer pretends to inject channel and chat_id itself.
    assert seen == {"action": "list"}


def test_health_reports_the_tools_it_has():
    server = _server_with(lambda: {})
    assert _mcp_state(server) == "ready (1 tools)"
    server.tools = {}
    assert _mcp_state(server) == "no_tools"


def test_health_does_not_claim_a_missing_process():
    """A server with tools is ready; there is no child process to poll."""

    class _NoProcess:
        tools = {"a": {}, "b": {}}

    assert _mcp_state(_NoProcess()) == "ready (2 tools)"


class _Server:
    def __init__(self, result):
        self.result = result
        self.calls = []

    async def list_tools(self):
        return [{"name": "cronjob", "description": "Manage scheduled tasks"}]

    async def call_tool(self, name, arguments):
        self.calls.append((name, arguments))
        return self.result


def _run_node(monkeypatch, result, formatted="formatted reply"):
    server = _Server(result)
    monkeypatch.setattr(mcp_module, "mcp_server", server)
    llm_calls = []

    def fake_chat(messages, **kwargs):
        llm_calls.append(messages)
        if len(llm_calls) == 1:
            return json.dumps({"tool": "cronjob", "arguments": {"action": "create"}})
        return formatted

    monkeypatch.setattr(llm_module, "chat_with_messages", fake_chat)
    state = {"user_input": "remind me every morning", "current_step": "mcp"}
    return server, llm_calls, asyncio.run(nodes_module.mcp_node(state))


def test_a_string_error_result_is_reported_as_an_error(monkeypatch):
    server, llm_calls, out = _run_node(
        monkeypatch, "Error: schedule is required for action 'create'."
    )
    assert server.calls == [("cronjob", {"action": "create"})]
    assert "schedule is required" in out["chat_reply"]
    assert "failed" in out["current_action"]
    # No second, "be helpful" formatting pass over an error string.
    assert len(llm_calls) == 1


def test_an_ordinary_string_result_is_still_formatted(monkeypatch):
    _, llm_calls, out = _run_node(monkeypatch, "Job created.", formatted="Done.")
    assert len(llm_calls) == 2
    assert out["chat_reply"] == "Done."
