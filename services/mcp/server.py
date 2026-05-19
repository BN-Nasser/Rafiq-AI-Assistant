import json
import asyncio
import os
import sys
from typing import List, Dict, Any, Optional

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
            from agents.tools.cronjob_tool import cronjob
            self.register_tool("cronjob", "Manage scheduled background tasks (Cron jobs)", cronjob)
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
        if name in self.tools:
            tool_info = self.tools[name]
            if name == "cronjob" and "channel" not in arguments:
                # Attempt to dynamically inject channel and chat_id from current context if missing
                pass

            return await tool_info["handler"](**arguments)
        return {"error": f"Tool {name} not found"}

    async def list_tools(self) -> List[Dict]:
        return [
            {"name": k, "description": v["description"]}
            for k, v in self.tools.items()
        ]

mcp_server = MCPServer()
