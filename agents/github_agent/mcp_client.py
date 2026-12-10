import asyncio
import json
import logging
import os

logger = logging.getLogger(__name__)

RPC_TIMEOUT_SECONDS = 60

DOCKER_IMAGE = "ghcr.io/github/github-mcp-server"

TOOLSETS = [
    "context",
    "repos",
    "issues",
    "pull_requests",
    "actions",
    "notifications",
    "labels",
    "discussions",
    "projects",
    "gists",
    "stargazers",
    "users",
    "code_security",
    "dependabot",
    "secret_protection",
    "git",
]


def _server_env() -> dict:
    """Environment for the Docker MCP server.

    The setup UI and the integrations page store the token as GITHUB_TOKEN;
    older installs used GITHUB_PAT. Accept both, otherwise a configured token
    is silently ignored and every GitHub call runs unauthenticated.
    """
    token = os.getenv("GITHUB_PAT") or os.getenv("GITHUB_TOKEN") or ""
    return {**os.environ, "GITHUB_PERSONAL_ACCESS_TOKEN": token}


class GitHubMCPClient:
    def __init__(self, read_only: bool = False):
        self.read_only = read_only
        self._process = None
        self._request_id = 0

    async def start(self):
        toolsets_str = ",".join(TOOLSETS)
        env_args = [
            "-e", "GITHUB_PERSONAL_ACCESS_TOKEN",
            "-e", f"GITHUB_TOOLSETS={toolsets_str}",
        ]
        if self.read_only:
            env_args += ["-e", "GITHUB_READ_ONLY=1"]

        cmd = ["docker", "run", "-i", "--rm", *env_args, DOCKER_IMAGE]

        env = _server_env()

        self._process = await asyncio.create_subprocess_exec(
            *cmd,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=env,
            limit=1024 * 1024, # 1MB buffer
        )

        await self._rpc("initialize", {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "rafiq", "version": "1.0"},
        })

    async def list_tools(self) -> list[dict]:
        result = await self._rpc("tools/list", {})
        return result.get("tools", [])

    async def call_tool(self, name: str, arguments: dict) -> dict:
        result = await self._rpc("tools/call", {"name": name, "arguments": arguments})
        return result

    async def stop(self):
        if self._process:
            try:
                self._process.stdin.close()
                await asyncio.wait_for(self._process.wait(), timeout=5)
            except Exception:
                self._process.kill()
            self._process = None

    async def _rpc(self, method: str, params: dict) -> dict:
        self._request_id += 1
        payload = {
            "jsonrpc": "2.0",
            "id": self._request_id,
            "method": method,
            "params": params,
        }
        line = json.dumps(payload) + "\n"
        self._process.stdin.write(line.encode())
        await self._process.stdin.drain()

        while True:
            try:
                raw = await asyncio.wait_for(self._process.stdout.readline(), timeout=RPC_TIMEOUT_SECONDS)
            except asyncio.TimeoutError:
                # A hung server used to block the whole chat turn forever.
                raise RuntimeError(f"GitHub MCP server did not answer within {RPC_TIMEOUT_SECONDS}s")
            if not raw:
                raise RuntimeError("GitHub MCP server closed unexpectedly")
            try:
                response = json.loads(raw.decode())
            except json.JSONDecodeError:
                continue
            if response.get("id") == self._request_id:
                if "error" in response:
                    raise RuntimeError(f"MCP error: {response['error']}")
                return response.get("result", {})
