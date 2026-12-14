"""Tracked fire-and-forget background tasks.

asyncio keeps only a weak reference to a task, so a task created with
asyncio.create_task() and not stored anywhere can be garbage collected
mid-flight: the work silently never happens and nobody finds out. spawn()
keeps a strong reference until the task finishes and logs failures instead
of losing them in "Task exception was never retrieved" at collection time.
"""
import asyncio
import logging

logger = logging.getLogger(__name__)

_tasks = set()


def spawn(coro, label="task"):
    """Run coro in the background, keeping it alive until it completes."""
    task = asyncio.create_task(coro)
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)

    def _report(t):
        if t.cancelled():
            logger.warning("[bg] %s was cancelled", label)
        elif t.exception() is not None:
            logger.error("[bg] %s failed: %s", label, t.exception())

    task.add_done_callback(_report)
    return task


def pending_count():
    """How many background tasks are still running (for diagnostics)."""
    return len(_tasks)
