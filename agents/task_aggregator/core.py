import os
import sys
import json
import asyncio
import subprocess
from typing import List, Dict, Any

# Find project root
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../"))

class TaskAggregatorCore:
    async def fetch_scheduled_tasks(self, config: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Fetch tasks from open-schedule-agent SQLite DB."""
        if not config.get("enabled"):
            return []
        
        try:
            # We add paths dynamically to support external agents
            SCHEDULE_AGENT_PATH = os.path.join(PROJECT_ROOT, "external/open-schedule-agent/src")
            if SCHEDULE_AGENT_PATH not in sys.path:
                sys.path.append(SCHEDULE_AGENT_PATH)

            from schedulebot.database import Database
            db_path = os.path.join(PROJECT_ROOT, "external/open-schedule-agent/schedulebot.db")
            if not os.path.exists(db_path):
                return []
                
            db = Database(db_path)
            bookings = db.get_upcoming_bookings(limit=10)
            
            tasks = []
            for b in bookings:
                tasks.append({
                    "id": f"schedule-{b.id}",
                    "title": f"Meeting: {b.topic or b.guest_name}",
                    "source": "schedule",
                    "priority": "high",
                    "due": b.slot.start.isoformat(),
                    "status": "pending",
                    "subtasks": [],
                    "tags": ["meeting", b.guest_channel],
                    "agent_insight": f"Scheduled with {b.guest_name}. Contact: {b.guest_email}"
                })
            return tasks
        except Exception:
            return []

    async def enrich_coding_task(self, task: Dict[str, Any]) -> Dict[str, Any]:
        """Use Clean-Coder-AI to break down coding tasks."""
        coding_keywords = ["code", "bug", "develop", "implement", "refactor", "fix", "feature"]
        if not any(kw in task["title"].lower() for kw in coding_keywords):
            return task
            
        task["source"] = "code"
        try:
            CLEAN_CODER_PATH = os.path.join(PROJECT_ROOT, "external/clean-coder-ai")
            if CLEAN_CODER_PATH not in sys.path:
                sys.path.append(CLEAN_CODER_PATH)

            from src.agents.planner_agent import planning
            work_dir = PROJECT_ROOT
            
            plan = await asyncio.to_thread(
                planning, 
                task=task["title"], 
                text_files=[], 
                image_paths=[], 
                work_dir=work_dir
            )
            
            task["agent_insight"] = "Clean-Coder breakdown generated."
            task["subtasks"] = [line.strip("- ") for line in plan.split("\n") if line.strip().startswith("- ")][:5]
        except Exception:
            task["agent_insight"] = "Coding task detected, but enrichment failed."
            
        return task
