import json
import asyncio
import inspect
import logging
import os
import sys
from typing import List, Dict, Any, Optional

logger = logging.getLogger(__name__)

class MCPServer:
    """
    Model Context Protocol (MCP) Server for Rafiq.
    Enables universal tool connectivity.
    """
    def __init__(self):
        self.tools = {}
        # Integration: Professional GitHub Agent Tools
        try:
            from agents.tools.cronjob_tool import cronjob
            self.register_tool("cronjob", "Manage scheduled background tasks (Cron jobs)", cronjob)
            from agents.github_agent import tools as gh_tools
            # We register them as 'github_*' to maintain compatibility and clarity
            self.register_tool("github_list_repos", "List your GitHub repositories (public and private)", gh_tools.list_repos)
            self.register_tool("github_get_me", "Get your GitHub profile and username", gh_tools.get_me)
            self.register_tool("github_search_repos", "Search for GitHub repositories", gh_tools.search_repositories)
            self.register_tool("github_list_issues", "List issues in a repository", gh_tools.list_issues)
            self.register_tool("github_create_issue", "Create a new issue", gh_tools.create_issue)
            self.register_tool("github_list_pull_requests", "List pull requests", gh_tools.list_pull_requests)
        except Exception as e:
            print(f"Failed to register GitHub tools in MCPServer: {e}")

        # Legacy/Custom tools registration
        try:
            from services.mcp.tools.notion import notion_tool
            self.register_tool("notion_list", "Lists Notion databases", notion_tool.list_databases)
        except Exception:
            pass

    def register_tool(self, name: str, description: str, handler: callable):
        self.tools[name] = {
            "description": description,
            "handler": handler,
            "is_external": False
        }

    async def call_tool(self, name: str, arguments: Dict[str, Any]):
        """Runs a registered tool and always returns its result or an error.

        Handlers are a mix of plain functions and coroutines, so the result is
        awaited only when it is awaitable. A handler that raises is reported as
        an error result instead of raising here: the callers put this result
        into the conversation, and an exception escaping left the chat with no
        tool result at all, so the reply read as if nothing had been attempted.
        """
        if name not in self.tools:
            return {"error": f"Tool {name} not found"}

        handler = self.tools[name]["handler"]
        try:
            result = handler(**arguments)
            if inspect.isawaitable(result):
                result = await result
            return result
        except Exception as e:
            logger.warning("MCP tool %s failed: %s", name, e)
            return {"error": f"Tool {name} failed: {type(e).__name__}: {e}"}

    async def list_tools(self) -> List[Dict]:
        return [
            {"name": k, "description": v["description"]}
            for k, v in self.tools.items()
        ]

mcp_server = MCPServer()
