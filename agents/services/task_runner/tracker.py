import json
import os
import time
import logging
from datetime import datetime, date

logger = logging.getLogger(__name__)

TRACKER_FILE = "data/tasks/.tracker.json"


class TaskTracker:
    """
    Tracks task execution stats and history.
    Persists to data/tasks/.tracker.json.
    Used by the dashboard to show productivity stats.
    """

    def __init__(self):
        self._data = self._load()

    def _load(self) -> dict:
        if not os.path.exists(TRACKER_FILE):
            return {
                "sessions": [],
                "totals": {
                    "done": 0,
                    "failed": 0,
                    "skipped": 0
                }
            }
        try:
            with open(TRACKER_FILE, "r",
                      encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {"sessions": [], "totals": {}}

    def _save(self):
        os.makedirs(
            os.path.dirname(TRACKER_FILE),
            exist_ok=True
        )
        import tempfile
        fd, tmp = tempfile.mkstemp(
            dir=os.path.dirname(TRACKER_FILE)
        )
        try:
            with os.fdopen(fd, "w",
                           encoding="utf-8") as f:
                json.dump(self._data, f,
                          ensure_ascii=False,
                          indent=2)
            os.replace(tmp, TRACKER_FILE)
        except Exception as e:
            if os.path.exists(tmp):
                os.remove(tmp)
            logger.error(f"Tracker save failed: {e}")

    def record_step(self,
                    task_id: str,
                    task_title: str,
                    task_type: str,
                    status: str,
                    elapsed: float,
                    error: str = None):
        """
        Called after each task step completes.
        status: done | failed | skipped
        """
        entry = {
            "task_id": task_id,
            "title": task_title[:60],
            "type": task_type,
            "status": status,
            "elapsed": round(elapsed, 2),
            "timestamp": datetime.utcnow().isoformat(),
            "date": date.today().isoformat()
        }
        if error:
            entry["error"] = error[:200]

        self._data.setdefault("sessions", [])
        self._data["sessions"].append(entry)

        # Keep only last 500 entries
        if len(self._data["sessions"]) > 500:
            self._data["sessions"] = \
                self._data["sessions"][-500:]

        # Update totals
        totals = self._data.setdefault("totals", {})
        totals[status] = totals.get(status, 0) + 1

        self._save()

    def get_today_stats(self) -> dict:
        """Returns stats for today's tasks."""
        today = date.today().isoformat()
        today_entries = [
            e for e in self._data.get("sessions", [])
            if e.get("date") == today
        ]

        total = len(today_entries)
        done = sum(
            1 for e in today_entries
            if e["status"] == "done"
        )
        failed = sum(
            1 for e in today_entries
            if e["status"] == "failed"
        )
        skipped = sum(
            1 for e in today_entries
            if e["status"] == "skipped"
        )

        by_type = {}
        for e in today_entries:
            t = e.get("type", "manual")
            by_type.setdefault(t, 0)
            by_type[t] += 1

        avg_time = 0
        if today_entries:
            avg_time = round(
                sum(
                    e.get("elapsed", 0)
                    for e in today_entries
                ) / len(today_entries), 1
            )

        completion_rate = 0
        if total > 0:
            completion_rate = round(
                (done / total) * 100
            )

        return {
            "date": today,
            "total": total,
            "done": done,
            "failed": failed,
            "skipped": skipped,
            "completion_rate": f"{completion_rate}%",
            "avg_execution_time": f"{avg_time}s",
            "by_type": by_type,
            "recent": today_entries[-5:]
        }

    def get_all_time_stats(self) -> dict:
        totals = self._data.get("totals", {})
        total = sum(totals.values())
        return {
            "total_tasks_run": total,
            "total_done": totals.get("done", 0),
            "total_failed": totals.get("failed", 0),
            "total_skipped": totals.get("skipped", 0),
            "success_rate": (
                f"{round((totals.get('done',0)/total)*100)}%"
                if total > 0 else "0%"
            )
        }
