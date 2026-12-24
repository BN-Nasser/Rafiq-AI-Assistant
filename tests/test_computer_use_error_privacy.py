"""The computer-use agent keeps a tool's own error text out of replies and logs.

The fallback reply is already a plain sentence. What leaked was the log line on
a crash and the "Error: ..." string that goes into the step results, which the
meeting agent can hand back as the chat reply.
"""
import asyncio
import logging

import agents.computer_use_agent.agent as cu_agent
import agents.computer_use_agent.core as cu_core
import utils.llm as llm

SECRET = "provider said: quota for account someone@example.com"


def test_a_crash_reply_is_plain_and_the_log_keeps_the_class(monkeypatch):
    lines = []
    monkeypatch.setattr(llm, "log", lambda *a, **k: lines.append(a))

    class _Boom:
        def __init__(self, *a, **k):
            raise RuntimeError(SECRET)

    monkeypatch.setattr(cu_agent, "ComputerUseAgent", _Boom)
    result = asyncio.run(cu_agent.run_agent({"user_input": "open the browser"}))
    assert result["chat_reply"].startswith("عذراً، واجهت مشكلة")
    assert SECRET not in result["chat_reply"]
    logged = " ".join(str(part) for a in lines for part in a)
    assert SECRET not in logged
    assert "RuntimeError" in logged


def test_a_failed_tool_step_names_the_failure(monkeypatch, caplog):
    async def boom(*a, **k):
        raise RuntimeError(SECRET)

    monkeypatch.setattr(cu_core.shell, "run_shell", lambda *a, **k: (_ for _ in ()).throw(RuntimeError(SECRET)))
    core = cu_core.ComputerUseCore.__new__(cu_core.ComputerUseCore)
    with caplog.at_level(logging.WARNING):
        result = asyncio.run(
            core.execute_tool("run_shell", {"command": "ls"})
        )
    assert result == "Error: RuntimeError"
    assert SECRET not in result
    assert SECRET not in " ".join(r.getMessage() for r in caplog.records)
    assert "RuntimeError" in " ".join(r.getMessage() for r in caplog.records)


def test_the_failed_step_still_reads_as_a_failure(monkeypatch):
    """The step verifier must still see the step as failed."""
    monkeypatch.setattr(
        cu_core.shell, "run_shell",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError(SECRET)),
    )
    core = cu_core.ComputerUseCore.__new__(cu_core.ComputerUseCore)
    result = asyncio.run(core.execute_tool("run_shell", {"command": "ls"}))
    assert core._step_ok(result) is False
