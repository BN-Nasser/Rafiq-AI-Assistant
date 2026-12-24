import json
import os
import time
import logging
from typing import Optional

logger = logging.getLogger(__name__)

CACHE_FILE = "data/tasks/.aggregator_cache.json"
CACHE_TTL_SECONDS = 300  # 5 minutes


class TaskAggregator:
    """
    Fetches tasks from all external sources and unifies them.
    Zero LLM calls. Pure data fetching only.
    Sources: Notion, Calendar/Schedule, Local MD files.
    Called by: BriefingAgent, TaskRunner.
    """

    UNIFIED_SCHEMA = {
        "id": "",
        "title": "",
        "source": [],         # list: ["notion","calendar"]
        "priority": "medium", # high | medium | low
        "due": None,          # ISO string or None
        "status": "pending",  # pending|in_progress|done
        "subtasks": [],
        "tags": [],
        "agent_insight": None,
        "notion_url": None,
        "duration_minutes": None,
        "participants": [],
        "raw": {}             # original data for debugging
    }

    def __init__(self):
        self._cache = None
        self._cache_time = 0
        # Sources that could not be read during the last fetch. A caller that
        # only looks at the task list cannot tell "nothing to do" from
        # "nothing could be read", so the reasons are kept here.
        self.last_errors = []

    def fetch_all(self,
                  config: dict,
                  force_refresh: bool = False) -> list:
        """
        Main entry point.
        Returns unified task list from all sources.
        Uses cache if < 5 minutes old.
        """
        if not force_refresh and self._cache_valid():
            logger.info(
                "TaskAggregator: returning cached tasks"
            )
            return self._cache

        all_tasks = []
        errors = []

        # Source 1: Notion
        try:
            notion_tasks = self._fetch_notion(config)
            all_tasks.extend(notion_tasks)
            logger.info(
                f"Notion: {len(notion_tasks)} tasks"
            )
        except Exception as e:
            # These reasons are shown to the user under "Could not check:", and
            # the exception text can quote a page title or a token, so the reason
            # names the source and the log keeps the error type only.
            errors.append("Notion could not be read.")
            logger.error("Notion fetch error (%s)", type(e).__name__)

        # Source 2: Google Calendar / Schedule
        try:
            # 2a. Real-time Google Calendar
            try:
                from agents.tools.google.calendar_tool import CalendarTool
                google_cal = CalendarTool()
                google_result = google_cal.get_upcoming_events_result(limit=10)
                all_tasks.extend(google_result["events"])
                logger.info(f"Google Calendar: {len(google_result['events'])} events")
                # The tool returns [] when it cannot reach Google as well as
                # when nothing is scheduled. Keep the reason so the briefing
                # can say "could not check" instead of showing a clear day.
                # Not being connected is a setup hint, not a failed check, so
                # it stays out of last_errors.
                if google_result.get("error") and google_result.get("configured"):
                    if google_result.get("ok"):
                        errors.append("Some Google calendars could not be read.")
                    else:
                        errors.append("Google Calendar could not be read.")
                    logger.warning(
                        "Google Calendar read problem: %d event(s) read",
                        len(google_result.get("events") or []),
                    )
            except Exception as e:
                errors.append("Google Calendar could not be read.")
                logger.warning(
                    "Google Calendar direct fetch failed (%s)", type(e).__name__
                )

            # 2b. Legacy Schedule DB (Fallback)
            schedule_tasks = self._fetch_schedule(config)
            all_tasks.extend(schedule_tasks)
            if schedule_tasks:
                logger.info(f"Schedule DB: {len(schedule_tasks)} tasks")
        except Exception as e:
            errors.append("The schedule could not be read.")
            logger.error("Calendar/Schedule fetch error (%s)", type(e).__name__)

        # Source 3: Local MD task files
        try:
            local_tasks = self._fetch_local_md()
            all_tasks.extend(local_tasks)
            logger.info(
                f"Local MD: {len(local_tasks)} tasks"
            )
        except Exception as e:
            errors.append("Local task files could not be read.")
            logger.error("Local MD fetch error (%s)", type(e).__name__)

        # Deduplicate by title similarity
        all_tasks = self._deduplicate(all_tasks)

        # Sort: high priority first, then by due date
        all_tasks = self._sort_tasks(all_tasks)

        # Save cache
        self._cache = all_tasks
        self._cache_time = time.time()
        self._save_cache(all_tasks)

        self.last_errors = list(errors)
        if errors:
            logger.warning("Aggregator errors: %s", errors)

        return all_tasks

    def _cache_valid(self) -> bool:
        if self._cache is None:
            return False
        return (time.time() - self._cache_time
                ) < CACHE_TTL_SECONDS

    def _save_cache(self, tasks: list):
        try:
            os.makedirs(
                os.path.dirname(CACHE_FILE),
                exist_ok=True
            )
            with open(CACHE_FILE, "w",
                      encoding="utf-8") as f:
                json.dump({
                    "timestamp": time.time(),
                    "tasks": tasks
                }, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.warning("Cache save failed (%s)", type(e).__name__)

    def _fetch_notion(self, config: dict) -> list:
        from agents.tools.notion import NotionTool
        tool = NotionTool()
        tasks = tool.fetch_tasks(config)
        # An empty list is indistinguishable from a failed read, so surface the
        # reason: fetch_all records it and the briefing reports it.
        if getattr(tool, "last_error", ""):
            raise RuntimeError(tool.last_error)
        return tasks

    def _fetch_schedule(self, config: dict) -> list:
        """
        Reads schedulebot.db for upcoming events.
        Converts to unified task format.
        """
        schedule_cfg = config.get(
            "integrations", {}
        ).get("schedule", {})

        if not schedule_cfg.get("enabled", False):
            return []

        import sqlite3
        from datetime import datetime, timedelta

        db_path = schedule_cfg.get(
            "db_path",
            "external/open-schedule-agent/schedulebot.db"
        )

        if not os.path.exists(db_path):
            logger.warning(
                f"Schedule DB not found: {db_path}"
            )
            return []

        try:
            conn = sqlite3.connect(db_path)
            conn.row_factory = sqlite3.Row
            now = datetime.utcnow()
            tomorrow = now + timedelta(hours=24)

            # Read the actual DB schema first
            tables = conn.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type='table'"
            ).fetchall()
            logger.info(
                f"Schedule tables: "
                f"{[t[0] for t in tables]}"
            )

            # Query next 24h events
            # Adjust column names based on actual schema
            rows = conn.execute("""
                SELECT * FROM bookings
                WHERE start_time >= ? AND start_time <= ?
                ORDER BY start_time ASC
            """, (now.isoformat(),
                  tomorrow.isoformat())).fetchall()

            tasks = []
            for row in rows:
                row_dict = dict(row)
                start = row_dict.get("start_time", "")
                end = row_dict.get("end_time", "")

                # Calculate duration
                duration = None
                try:
                    s = datetime.fromisoformat(
                        str(start)
                    )
                    e = datetime.fromisoformat(
                        str(end)
                    )
                    duration = int(
                        (e - s).total_seconds() / 60
                    )
                except Exception:
                    pass

                # Priority: high if within 2 hours
                is_soon = False
                try:
                    s = datetime.fromisoformat(
                        str(start)
                    )
                    is_soon = (
                        s - now
                    ).total_seconds() < 7200
                except Exception:
                    pass

                tasks.append({
                    **self.UNIFIED_SCHEMA,
                    "id": f"schedule_{row_dict.get('id','')}",
                    "title": (
                        row_dict.get("title")
                        or row_dict.get("description")
                        or "Scheduled Event"
                    ),
                    "source": ["calendar"],
                    "priority": (
                        "high" if is_soon else "medium"
                    ),
                    "due": str(start) if start else None,
                    "status": "pending",
                    "tags": ["meeting"],
                    "duration_minutes": duration,
                    "agent_insight": (
                        f"Starts at {start}"
                    ),
                    "raw": row_dict
                })

            conn.close()
            return tasks

        except Exception as e:
            logger.error("Schedule DB error (%s)", type(e).__name__)
            return []

    def _fetch_local_md(self) -> list:
        """
        Reads pending task MD files from data/tasks/.
        Returns tasks with status != done.
        """
        tasks_dir = "data/tasks"
        if not os.path.exists(tasks_dir):
            return []

        tasks = []
        for fname in os.listdir(tasks_dir):
            if not fname.endswith(".md"):
                continue
            if fname.startswith("."):
                continue

            fpath = os.path.join(tasks_dir, fname)
            try:
                parsed = self._parse_md_file(fpath)
                if parsed.get("status") not in (
                    "done", "cancelled"
                ):
                    for t in parsed.get("tasks", []):
                        if t.get("status") != "done":
                            tasks.append({
                                **self.UNIFIED_SCHEMA,
                                "id": f"local_{fname}_{t['index']}",
                                "title": t["title"],
                                "source": ["local"],
                                "priority": t.get(
                                    "priority", "medium"
                                ),
                                "status": t.get(
                                    "status", "pending"
                                ),
                                "subtasks": [
                                    s["title"]
                                    for s in t.get(
                                        "subtasks", []
                                    )
                                ],
                                "tags": ["local_task"],
                                "raw": {
                                    "filepath": fpath
                                }
                            })
            except Exception as e:
                # The file name is usually the task title, so it stays out too.
                logger.warning("MD parse error (%s)", type(e).__name__)

        return tasks

    def _parse_md_file(self, filepath: str) -> dict:
        """Minimal MD parser for task files."""
        with open(filepath, "r",
                  encoding="utf-8") as f:
            content = f.read()

        tasks = []
        current_task = None
        task_idx = 0

        for line in content.split("\n"):
            stripped = line.strip()

            # Main task: "- [ ] **Title**"
            if stripped.startswith("- [ ] **") or \
               stripped.startswith("- [x] **"):
                done = stripped.startswith("- [x]")
                title = stripped.replace(
                    "- [ ] **", ""
                ).replace(
                    "- [x] **", ""
                ).replace("**", "").strip()
                task_idx += 1
                current_task = {
                    "index": str(task_idx),
                    "title": title,
                    "status": (
                        "done" if done else "pending"
                    ),
                    "subtasks": []
                }
                tasks.append(current_task)

            # Subtask: "  - [ ] subtask"
            elif (stripped.startswith("- [ ]") or
                  stripped.startswith("- [x]")) and \
                 current_task and \
                 not stripped.startswith("- [ ] **"):
                done = stripped.startswith("- [x]")
                title = stripped.replace(
                    "- [ ] ", ""
                ).replace("- [x] ", "").strip()
                current_task["subtasks"].append({
                    "title": title,
                    "status": (
                        "done" if done else "pending"
                    )
                })

        # Get overall status from frontmatter
        status = "pending"
        if "status: done" in content:
            status = "done"
        elif "status: running" in content:
            status = "running"
        elif "status: approved" in content:
            status = "approved"

        return {"tasks": tasks, "status": status}

    def _deduplicate(self, tasks: list) -> list:
        """
        Removes duplicate tasks by title similarity.
        If same task in Notion and Calendar:
          merge into one with source = ["notion","calendar"]
        """
        seen = {}
        result = []

        def _sources(task) -> list:
            """Every task carries its sources as a list; tolerate a bare string."""
            raw = task.get("source", [])
            if isinstance(raw, str):
                return [raw] if raw else []
            return list(raw or [])

        for task in tasks:
            task["source"] = _sources(task)
            title_key = str(task.get("title") or "").lower().strip()
            title_key = "".join(
                c for c in title_key
                if c.isalnum() or c == " "
            )
            # "send  the report" and "send the report" are the same task
            title_key = " ".join(title_key.split())

            if title_key in seen:
                # Merge sources
                existing = seen[title_key]
                existing["source"] = _sources(existing)
                for src in _sources(task):
                    if src not in existing["source"]:
                        existing["source"].append(src)
                # Keep earlier due date
                if task.get("due") and (
                    not existing.get("due")
                    or task["due"] < existing["due"]
                ):
                    existing["due"] = task["due"]
            else:
                seen[title_key] = task
                result.append(task)

        return result

    def _sort_tasks(self, tasks: list) -> list:
        priority_order = {
            "high": 0, "medium": 1, "low": 2
        }
        return sorted(tasks, key=lambda t: (
            priority_order.get(
                t.get("priority", "low"), 2
            ),
            t.get("due") or "9999-12-31"
        ))
