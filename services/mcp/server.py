import json
from typing import List, Dict, Any

class MCPServer:
    """
    Model Context Protocol (MCP) Server for Rafiq.
    Enables universal tool connectivity.
    """
    def __init__(self):
        self.tools = {}
        # Auto-register Notion if configured
        try:
            from services.mcp.tools.notion import notion_tool
            self.register_tool("notion_list", "Lists Notion databases", notion_tool.list_databases)
        except Exception:
            pass

    def register_tool(self, name: str, description: str, handler: callable):
        self.tools[name] = {
            "description": description,
            "handler": handler
        }

    async def call_tool(self, name: str, arguments: Dict[str, Any]):
        if name in self.tools:
            return await self.tools[name]["handler"](**arguments)
        return {"error": f"Tool {name} not found"}

    def list_tools(self) -> List[Dict]:
        return [
            {"name": k, "description": v["description"]}
            for k, v in self.tools.items()
        ]

mcp_server = MCPServer()
