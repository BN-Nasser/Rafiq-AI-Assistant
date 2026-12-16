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

    def __init__(self):
        # Why the last read failed, if it did. An empty list and a failed read
        # look the same to a caller, so the reason is kept here.
        self.last_error = ""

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

        data = self._run_bridge(
            api_key,
            ["--database-id", db_id, "--statuses", ",".join(statuses)],
            timeout=10,
        )
        if not isinstance(data, list):
            if isinstance(data, dict) and data.get("error"):
                logger.error(f"Notion bridge error: {data['error']}")
            return []
        return [self._normalize(page) for page in data]

    def _run_bridge(self, api_key: str, args: list, timeout: int = 10):
        """Run the Node bridge, passing the API key through the environment.

        The key must never travel in argv: any local process can read another
        process's command line, so a key in argv leaks.
        """
        env = {**os.environ, "NOTION_API_KEY": api_key}
        try:
            result = subprocess.run(
                ["node", self.BRIDGE_PATH, *args],
                capture_output=True,
                text=True,
                timeout=timeout,
                env=env,
            )
        except subprocess.TimeoutExpired:
            logger.warning("Notion bridge timed out")
            self.last_error = "Notion bridge timed out"
            return None
        except Exception as e:
            logger.error(f"Notion bridge failed: {e}")
            self.last_error = f"Notion bridge failed: {type(e).__name__}"
            return None

        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "").strip()[:300]
            logger.error("Notion bridge exited %s: %s", result.returncode, detail)
            # A failed run's stdout is not an answer: do not parse it.
            self.last_error = f"Notion bridge exited {result.returncode}: {detail}".strip()
            return None
        try:
            return json.loads(result.stdout)
        except Exception as e:
            logger.error(f"Notion bridge returned unreadable output: {e}")
            self.last_error = f"Notion bridge returned unreadable output: {e}"
            return None

    def update_status(self, page_id: str, status: str, config: dict = None) -> bool:
        """Set a Notion page's Status. True only when Notion accepted the change."""
        notion_cfg = (config or {}).get("integrations", {}).get("notion", {})
        api_key = notion_cfg.get("api_key") or os.environ.get("NOTION_API_KEY", "")
        if not api_key:
            # The notifier calls this without a config dict; fall back to config.json.
            try:
                from config.config import get_config
                api_key = (get_config().get("integrations", {}).get("notion", {}) or {}).get("api_key", "") or ""
            except Exception:
                api_key = ""
        if not api_key or not page_id:
            logger.warning("Notion status update skipped: missing api key or page id")
            return False
        data = self._run_bridge(
            api_key,
            ["--update-page", page_id, "--status", status],
            timeout=15,
        )
        if isinstance(data, dict) and data.get("ok"):
            return True
        logger.warning(f"Notion status update failed: {data}")
        return False

    def _normalize(self, page: dict) -> dict:
        return {
            "id": page.get("id", ""),
            "title": page.get("title", "Untitled"),
            "source": ["notion"],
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
        return mapping.get((p or "").lower(), "medium")

    def _map_status(self, s: str) -> str:
        s = s or ""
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

        data = self._run_bridge(api_key, ["--search", query], timeout=15)
        if isinstance(data, list):
            return data
        if isinstance(data, dict) and data.get("error"):
            logger.error(f"Notion search error: {data['error']}")
        return []
