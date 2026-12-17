"""A tool error must reach the user as an error, not through a formatter.

mcp_node called the tool, then handed the result to a second LLM call told to
"provide a helpful, professional response". Given an error payload, that
invitation can produce a confident description of success. The error path now
answers directly.
"""
import asyncio
import json

import graph.nodes as nodes_module
import services.mcp.server as mcp_module
import utils.llm as llm_module


class _Server:
    def __init__(self, result):
        self.result = result
        self.calls = []

    async def list_tools(self):
        return [{"name": "github_list_repos", "description": "List repositories"}]

    async def call_tool(self, name, arguments):
        self.calls.append((name, arguments))
        return self.result


def _run(monkeypatch, result, formatted="formatted reply"):
    server = _Server(result)
    monkeypatch.setattr(mcp_module, "mcp_server", server)
    llm_calls = []

    def fake_chat(messages, **kwargs):
        llm_calls.append(messages)
        if len(llm_calls) == 1:
            return json.dumps({"tool": "github_list_repos", "arguments": {}})
        return formatted

    monkeypatch.setattr(llm_module, "chat_with_messages", fake_chat)
    state = {"user_input": "list my repositories", "current_step": "mcp"}
    out = asyncio.run(nodes_module.mcp_node(state))
    return server, llm_calls, out


def test_a_tool_error_is_reported_as_an_error(monkeypatch):
    server, llm_calls, out = _run(monkeypatch, {"error": "Listing repositories failed: HTTP 401"})

    assert server.calls == [("github_list_repos", {})]
    assert "HTTP 401" in out["chat_reply"]
    assert "failed" in out["current_action"]
    # No second, "be helpful" formatting pass over an error payload.
    assert len(llm_calls) == 1


def test_a_successful_tool_result_is_still_formatted(monkeypatch):
    server, llm_calls, out = _run(monkeypatch, [{"name": "repo-one"}], formatted="You have 1 repository.")

    assert len(llm_calls) == 2
    assert out["chat_reply"] == "You have 1 repository."


def test_a_result_without_an_error_key_is_not_treated_as_a_failure(monkeypatch):
    _, llm_calls, out = _run(monkeypatch, {"items": [], "total": 0}, formatted="Nothing found.")

    assert len(llm_calls) == 2
    assert out["chat_reply"] == "Nothing found."
