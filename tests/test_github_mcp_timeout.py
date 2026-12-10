import asyncio

import pytest

from agents.github_agent import mcp_client


class _Stdin:
    def write(self, b): pass
    async def drain(self): pass


class _HungStdout:
    async def readline(self):
        await asyncio.sleep(3600)


class _Proc:
    stdin = _Stdin()
    stdout = _HungStdout()


def test_rpc_times_out_instead_of_hanging(monkeypatch):
    monkeypatch.setattr(mcp_client, "RPC_TIMEOUT_SECONDS", 0.2)
    c = mcp_client.GitHubMCPClient()
    c._process = _Proc()
    with pytest.raises(RuntimeError, match="did not answer"):
        asyncio.run(c._rpc("tools/list", {}))
