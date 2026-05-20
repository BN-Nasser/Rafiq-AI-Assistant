import os
import httpx
from typing import Dict, Any

class NotionMCPTool:
    """
    Notion tool for the MCP Gateway.
    Uses the modern Notion API.
    """
    def __init__(self):
        self.token = os.getenv("NOTION_API_KEY")
        self.headers = {
            "Authorization": f"Bearer {self.token}",
            "Notion-Version": "2022-06-28",
            "Content-Type": "application/json"
        }

    async def list_databases(self):
        url = "https://api.notion.com/v1/search"
        async with httpx.AsyncClient() as client:
            resp = await client.post(url, headers=self.headers, json={"filter": {"value": "database", "property": "object"}})
            return resp.json()

    async def add_page(self, database_id: str, properties: Dict[str, Any]):
        url = "https://api.notion.com/v1/pages"
        async with httpx.AsyncClient() as client:
            resp = await client.post(url, headers=self.headers, json={"parent": {"database_id": database_id}, "properties": properties})
            return resp.json()

notion_tool = NotionMCPTool()
