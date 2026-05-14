import subprocess
import json
import os
import logging

logger = logging.getLogger(__name__)


class NotionTool:
    """
    Fetches tasks and pages from Notion API.
    Zero LLM calls. Pure API requests only.
    Called by: task_aggregator, briefing_agent.
    """

    BRIDGE_PATH = os.path.join(
        os.path.dirname(__file__),
        "notion_bridge.js"
    )

    def fetch_tasks(self, config: dict) -> list:
        """
        Fetches tasks from Notion database.
        Returns list of unified task dicts.
        """
        notion_cfg = config.get(
            "integrations", {}
        ).get("notion", {})

        if not notion_cfg.get("enabled", False):
            logger.info("Notion integration disabled")
            return []

        api_key = notion_cfg.get("api_key", "")
        db_id = notion_cfg.get("task_database_id", "")
        statuses = notion_cfg.get(
            "filter_status", ["In Progress", "Todo"]
        )

        if not api_key or not db_id:
            logger.warning(
                "Notion api_key or database_id missing"
            )
            return []

        try:
            result = subprocess.run(
                [
                    "node",
                    self.BRIDGE_PATH,
                    "--api-key", api_key,
                    "--database-id", db_id,
                    "--statuses", ",".join(statuses)
                ],
                capture_output=True,
                text=True,
                timeout=10
            )
            data = json.loads(result.stdout)
            if "error" in data:
                logger.error(
                    f"Notion bridge error: {data['error']}"
                )
                return []
            return [
                self._normalize(page)
                for page in data
            ]
        except subprocess.TimeoutExpired:
            logger.warning("Notion bridge timed out")
            return []
        except Exception as e:
            logger.error(f"Notion fetch failed: {e}")
            return []

    def _normalize(self, page: dict) -> dict:
        return {
            "id": page.get("id", ""),
            "title": page.get("title", "Untitled"),
            "source": "notion",
            "priority": self._map_priority(
                page.get("priority", "")
            ),
            "due": page.get("due_date"),
            "status": self._map_status(
                page.get("status", "")
            ),
            "subtasks": [],
            "tags": page.get("tags", []),
            "agent_insight": None,
            "notion_url": page.get("url", "")
        }

    def _map_priority(self, p: str) -> str:
        mapping = {
            "high": "high", "urgent": "high",
            "medium": "medium", "normal": "medium",
            "low": "low"
        }
        return mapping.get(p.lower(), "medium")

    def _map_status(self, s: str) -> str:
        if s.lower() in ("done", "complete", "finished"):
            return "done"
        if s.lower() in ("in progress", "doing",
                          "in_progress"):
            return "in_progress"
        return "pending"

    def search_objects(self, config: dict, query: str = "") -> list:
        """
        Searches all Notion objects (pages/databases) shared with the integration.
        """
        notion_cfg = config.get("integrations", {}).get("notion", {})
        api_key = notion_cfg.get("api_key", "")
        if not api_key:
            return []

        try:
            result = subprocess.run(
                [
                    "node",
                    self.BRIDGE_PATH,
                    "--api-key", api_key,
                    "--search", query
                ],
                capture_output=True,
                text=True,
                timeout=15
            )
            return json.loads(result.stdout)
        except Exception as e:
            logger.error(f"Notion search failed: {e}")
            return []
