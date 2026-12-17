import os
import logging
from typing import Dict, Any

import httpx

logger = logging.getLogger(__name__)

NOTION_VERSION = "2022-06-28"


class NotionMCPTool:
    """
    Notion tool for the MCP Gateway.
    Uses the modern Notion API.
    """

    def _headers(self) -> Dict[str, str]:
        """Read the token at call time: it can be saved after this module loads."""
        token = os.getenv("NOTION_API_KEY") or ""
        return {
            "Authorization": f"Bearer {token}",
            "Notion-Version": NOTION_VERSION,
            "Content-Type": "application/json",
        }

    @staticmethod
    def _error(message: str) -> Dict[str, Any]:
        return {"error": message}

    async def _post(self, path: str, payload: Dict[str, Any], action: str) -> Dict[str, Any]:
        """POST to Notion and return either the body or an error dict.

        Notion reports failures in the body, so returning resp.json() whatever
        the status made a 401 ("API token is invalid") look like a database
        list to every caller.
        """
        token = os.getenv("NOTION_API_KEY") or ""
        if not token:
            # No request is sent: an unauthenticated call can only return 401.
            return self._error(
                f"{action} needs a Notion API key. Add one in Settings, then Integrations."
            )

        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.post(
                    f"https://api.notion.com/v1/{path}",
                    headers=self._headers(),
                    json=payload,
                )
        except Exception as e:
            logger.warning("Notion %s could not be reached: %s", action, e)
            return self._error(
                f"{action} failed: could not reach Notion ({type(e).__name__}: {e})"
            )

        if resp.status_code >= 400:
            detail = ""
            try:
                body = resp.json()
                detail = body.get("message") or body.get("code") or ""
            except Exception:
                detail = ""
            message = f"{action} failed: HTTP {resp.status_code}"
            if detail:
                message += f" ({detail})"
            logger.warning("Notion %s: %s", action, message)
            return self._error(message)

        try:
            return resp.json()
        except Exception as e:
            return self._error(f"{action} returned a response that was not JSON: {e}")

    async def list_databases(self):
        return await self._post(
            "search",
            {"filter": {"value": "database", "property": "object"}},
            "Listing Notion databases",
        )

    async def add_page(self, database_id: str, properties: Dict[str, Any]):
        return await self._post(
            "pages",
            {"parent": {"database_id": database_id}, "properties": properties},
            "Adding a Notion page",
        )


notion_tool = NotionMCPTool()
