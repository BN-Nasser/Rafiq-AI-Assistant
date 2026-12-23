import asyncio
import logging
from typing import Optional

logger = logging.getLogger(__name__)


class TaskNotifier:
    """
    Syncs task status back to all original sources.
    Called after each task completes.
    Never raises: a failure is logged with its category, and a source that was
    not updated is reported as not updated.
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

            tool = NotionTool()
            if not hasattr(tool, "update_status"):
                # Say so: a silent skip looked like a sync that happened.
                logger.warning(
                    "Notion status not synced: this Notion tool has no "
                    "update_status, so the page keeps its old status"
                )
                return
            updated = await asyncio.to_thread(
                tool.update_status,
                task.get("id", ""),
                notion_status
            )
            # The task title is the user's own text, so it stays out of the
            # log; and the line only claims a sync when Notion accepted one.
            if updated:
                logger.info("Notion status updated")
            else:
                logger.warning("Notion status update was not accepted")
        except Exception as e:
            logger.warning("Notion status update failed (error category: %s)", type(e).__name__)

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
            logger.info("plan step status written (%s)", status)
        except Exception as e:
            logger.warning("plan step status write failed (error category: %s)", type(e).__name__)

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
