"""Generated code must not run on the host unless the user opted in."""
import asyncio

import pytest

from services.execution import backends


class _NoDockerBackend(backends.DockerBackend):
    def __init__(self):
        self.image = "x"
        self.client = None


def _manager(monkeypatch):
    mgr = backends.ExecutionManager.__new__(backends.ExecutionManager)
    mgr.backends = {"local": backends.LocalBackend(), "docker": _NoDockerBackend()}
    return mgr


def test_no_host_process_without_docker_by_default(monkeypatch):
    monkeypatch.delenv(backends.LOCAL_EXEC_ENV, raising=False)
    started = []

    async def fake_exec(*a, **k):
        started.append(a)
        raise AssertionError("host process must not start")

    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)
    mgr = _manager(monkeypatch)
    assert mgr.isolated_backend_available() is False
    for backend in (None, "docker", "local"):
        res = asyncio.run(mgr.run("print(1)", "python", backend))
        assert res.exit_code == 1
        assert backends.NO_SANDBOX_MARKER in res.stderr
        assert backends.LOCAL_EXEC_ENV in res.stderr
    assert started == []


def test_opt_in_runs_locally(monkeypatch):
    monkeypatch.setenv(backends.LOCAL_EXEC_ENV, "1")
    mgr = _manager(monkeypatch)
    assert mgr.isolated_backend_available() is True
    res = asyncio.run(mgr.run("print(2+3)", "python"))
    assert res.exit_code == 0 and res.stdout.strip() == "5"


def test_code_agent_replies_with_clear_message(monkeypatch):
    monkeypatch.delenv(backends.LOCAL_EXEC_ENV, raising=False)
    from agents.code_agent import agent as code_agent_mod
    ag = code_agent_mod.CodeAgent()
    monkeypatch.setattr(ag.core, "can_execute", lambda: False)
    monkeypatch.setattr(ag.core, "write_code", lambda *a, **k: pytest.fail("LLM must not be called"))
    out = asyncio.run(ag._run_direct("write a python script that prints hello"))
    assert backends.LOCAL_EXEC_ENV in out["chat_reply"]


def test_api_execute_route_fails_closed_and_does_not_crash(monkeypatch):
    monkeypatch.delenv(backends.LOCAL_EXEC_ENV, raising=False)
    from services.execution.sandbox_manager import SandboxService
    svc = SandboxService()
    monkeypatch.setattr(backends.execution_manager.backends["docker"], "client", None)
    out = asyncio.run(svc.execute("print(1)", "python"))
    assert out["exit_code"] == 1
    assert backends.NO_SANDBOX_MARKER in out["stderr"]
