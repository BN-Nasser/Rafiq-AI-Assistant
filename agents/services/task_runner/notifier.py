import asyncio
import logging
from typing import Optional

logger = logging.getLogger(__name__)


class TaskNotifier:
    """
    Syncs task status back to all original sources.
    Called after each task completes.
    Never raises — failures are logged silently.
    """

    async def notify_all(self,
                          task: dict,
                          status: str,
                          result: dict = None):
        """
        Updates task status in all its sources.
        Runs all updates in parallel.
        """
        sources = task.get("source", [])
        coros = []

        if "notion" in sources:
            coros.append(
                self._update_notion(task, status)
            )

        if "local" in sources:
            coros.append(
                self._update_md_file(task, status)
            )

        # Always emit SSE for UI
        coros.append(
            self._emit_sse(task, status, result)
        )

        if coros:
            await asyncio.gather(
                *coros,
                return_exceptions=True
            )

    async def _update_notion(self,
                              task: dict,
                              status: str):
        """Updates task status in Notion."""
        notion_url = task.get("notion_url")
        if not notion_url:
            return

        # Map to Notion status names
        STATUS_MAP = {
            "done": "Done",
            "in_progress": "In Progress",
            "failed": "Blocked",
            "pending": "Todo"
        }
        notion_status = STATUS_MAP.get(status, "Todo")

        try:
            from agents.tools.notion import NotionTool
            # NotionTool needs an update_task method
            # Add it if not present
            tool = NotionTool()
            if hasattr(tool, "update_status"):
                await asyncio.to_thread(
                    tool.update_status,
                    task.get("id", ""),
                    notion_status
                )
                logger.info(
                    f"Notion updated: "
                    f"{task['title'][:40]} → {notion_status}"
                )
        except Exception as e:
            logger.warning(
                f"Notion update failed "
                f"for '{task.get('title', '')}': {e}"
            )

    async def _update_md_file(self,
                               task: dict,
                               status: str):
        """Updates task status in local MD file."""
        filepath = task.get(
            "raw", {}
        ).get("filepath")
        if not filepath:
            return

        try:
            from agents.services.task_runner.engine \
                import TaskExecutionEngine
            engine = TaskExecutionEngine()
            engine.update_step_status(
                filepath,
                task.get("id", "").split("_")[-1],
                status
            )
            logger.info(
                f"MD updated: "
                f"{task['title'][:40]} → {status}"
            )
        except Exception as e:
            logger.warning(
                f"MD update failed: {e}"
            )

    async def _emit_sse(self,
                         task: dict,
                         status: str,
                         result: dict = None):
        """Emits SSE event to update the UI in real-time."""
        try:
            status_icons = {
                "done": "✅",
                "failed": "❌",
                "in_progress": "⏳",
                "skipped": "⏭️"
            }
            icon = status_icons.get(status, "•")
            action = (
                f"{icon} {task.get('title','')[:50]} "
                f"— {status}"
            )
            # Use existing SSE mechanism
            from graph.agent_types.base import emit_event
            emit_event(
                job_id=task.get("job_id", "task_runner"),
                step="task_runner",
                status="running" if status == "in_progress"
                       else "done",
                action=action
            )
        except Exception as e:
            logger.debug(f"SSE emit failed: {e}")
