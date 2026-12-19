import json
import os
import shutil
import tempfile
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

    A tracker file that cannot be read is the user's history, not garbage: it is
    kept beside the file as ``.tracker.json.corrupt-<timestamp>`` before any new
    stats are written, and when it cannot even be kept aside the tracker refuses
    to save rather than replace it. A save that fails is reported to the caller
    instead of being dropped after a log line.
    """

    def __init__(self, data_file: str = ""):
        self._path = data_file or TRACKER_FILE
        # False once the file could not be read and could not be kept aside:
        # writing then would replace the only copy with empty stats.
        self._writable = True
        self._data = self._load()

    @staticmethod
    def _defaults() -> dict:
        return {
            "sessions": [],
            "totals": {
                "done": 0,
                "failed": 0,
                "skipped": 0
            }
        }

    def _backup_path(self) -> str:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        candidate = f"{self._path}.corrupt-{stamp}"
        n = 1
        while os.path.exists(candidate):
            candidate = f"{self._path}.corrupt-{stamp}-{n}"
            n += 1
        return candidate

    def _load(self) -> dict:
        path = self._path
        if not os.path.exists(path):
            return self._defaults()

        try:
            with open(path, "r", encoding="utf-8") as f:
                raw = f.read()
        except OSError as e:
            logger.error(
                f"tracker: cannot read {path} ({e}). Using empty stats in memory "
                f"and refusing to save, so the existing file is left untouched."
            )
            self._writable = False
            return self._defaults()

        problem = ""
        try:
            data = json.loads(raw)
        except ValueError as e:
            data = None
            problem = f"not valid JSON ({e})"
        else:
            if not isinstance(data, dict):
                problem = f"not a JSON object (found {type(data).__name__})"

        if problem:
            backup = self._backup_path()
            try:
                shutil.copy2(path, backup)
            except OSError as e:
                logger.error(
                    f"tracker: {path} is {problem} and could not be kept aside "
                    f"({e}). Refusing to save over it; starting empty in memory."
                )
                self._writable = False
                return self._defaults()
            logger.error(
                f"tracker: {path} is {problem}. Kept the original as {backup} "
                f"and started from empty stats."
            )
            return self._defaults()

        return data

    def _save(self) -> bool:
        """Write the tracker atomically. False means it was not written."""
        if not self._writable:
            logger.error(
                f"tracker: {self._path} could not be read and was not kept aside; "
                f"not overwriting it"
            )
            return False

        directory = os.path.dirname(os.path.abspath(self._path))
        tmp = ""
        try:
            os.makedirs(directory, exist_ok=True)
            fd, tmp = tempfile.mkstemp(
                dir=directory,
                prefix=f".{os.path.basename(self._path)}.",
                suffix=".tmp",
            )
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self._data, f, ensure_ascii=False, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self._path)
            tmp = ""
            return True
        except OSError as e:
            logger.error(f"tracker: could not save {self._path} ({e})")
            return False
        finally:
            if tmp and os.path.exists(tmp):
                try:
                    os.unlink(tmp)
                except OSError:
                    pass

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

        return self._save()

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
