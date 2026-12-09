import os
import json
import uuid
import logging
import asyncio
from datetime import datetime
from pathlib import Path
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

logger = logging.getLogger("Rafiq.CronManager")

class CronManager:
    def __init__(self, data_file="data/cronjobs.json"):
        self.data_file = Path(data_file)
        self.data_file.parent.mkdir(parents=True, exist_ok=True)
        self.scheduler = AsyncIOScheduler()
        self.jobs = {}
        self._load_jobs()

    def _load_jobs(self):
        if not self.data_file.exists():
            self._save_jobs()
            return
        try:
            with open(self.data_file, "r", encoding="utf-8") as f:
                self.jobs = json.load(f)
        except Exception as e:
            logger.error(f"Failed to load cronjobs: {e}")
            self.jobs = {}

    def _save_jobs(self):
        try:
            with open(self.data_file, "w", encoding="utf-8") as f:
                json.dump(self.jobs, f, indent=4)
        except Exception as e:
            logger.error(f"Failed to save cronjobs: {e}")

    def start(self):
        """Starts the scheduler and registers all active jobs."""
        for job_id, job_data in self.jobs.items():
            if job_data.get("enabled", True):
                self._schedule_apscheduler_job(job_id, job_data)
        
        self.scheduler.start()
        logger.info("Cron Scheduler started successfully.")

    def _schedule_apscheduler_job(self, job_id: str, job_data: dict):
        schedule = job_data.get("schedule")
        if not schedule:
            return
        
        # Parse basic crontab strings (e.g. "0 9 * * *")
        try:
            trigger = CronTrigger.from_crontab(schedule)
            self.scheduler.add_job(
                self.execute_job,
                trigger=trigger,
                id=job_id,
                args=[job_id],
                replace_existing=True
            )
        except Exception as e:
            logger.error(f"Invalid cron schedule for job {job_id}: {e}")

    def add_job(self, prompt: str, schedule: str, name: str = "", channel: str = "telegram", chat_id: str = "") -> str:
        # Reject a bad schedule up front. Before, it was saved, reported as
        # "created", and then silently never ran.
        try:
            CronTrigger.from_crontab((schedule or "").strip())
        except Exception as e:
            raise ValueError(f"Invalid cron schedule '{schedule}': {e}")
        schedule = schedule.strip()
        job_id = str(uuid.uuid4())
        job_data = {
            "id": job_id,
            "name": name or f"Job {job_id[:8]}",
            "prompt": prompt,
            "schedule": schedule,
            "channel": channel,
            "chat_id": chat_id,
            "enabled": True,
            "created_at": datetime.now().isoformat()
        }
        self.jobs[job_id] = job_data
        self._save_jobs()
        self._schedule_apscheduler_job(job_id, job_data)
        return job_id

    def remove_job(self, job_id: str) -> bool:
        if job_id in self.jobs:
            del self.jobs[job_id]
            self._save_jobs()
            try:
                self.scheduler.remove_job(job_id)
            except Exception:
                pass
            return True
        return False

    def list_jobs(self) -> list:
        return list(self.jobs.values())

    async def execute_job(self, job_id: str):
        job = self.jobs.get(job_id)
        if not job or not job.get("enabled"):
            return

        logger.info(f"Cron: Executing job '{job.get('name')}' ({job_id})")
        prompt = job.get("prompt")
        channel = job.get("channel", "telegram")
        chat_id = job.get("chat_id", "")

        if not chat_id:
            logger.error(f"Cron: Job {job_id} has no delivery chat_id.")
            return

        try:
            from graph.state_factory import create_initial_state
            from graph.pipeline import get_pipeline
            from integrations.channel_adapter import send_response
            
            # Use background runner wrapper to avoid event loop conflicts
            pipeline = get_pipeline()
            initial_state = create_initial_state(
                user_input=f"[CRON JOB AUTO-EXECUTION] {prompt}",
                sender_id=chat_id,
                channel=channel,
                has_files=False,
                uploaded_files=[]
            )
            
            # Execute the pipeline
            result = await pipeline.ainvoke(initial_state)
            
            # Prefix the response with a Cron Badge
            reply = result.get("chat_reply", "")
            if reply:
                result["chat_reply"] = f"⏰ **[مهمة مجدولة: {job.get('name')}]**\n\n{reply}"
            
            # Deliver to origin
            await send_response(result, channel, chat_id)
            logger.info(f"Cron: Job '{job.get('name')}' completed and delivered.")
            
        except Exception as e:
            logger.error(f"Cron: Job {job_id} failed: {e}", exc_info=True)

# Global singleton
_cron_manager = None

def get_cron_manager():
    global _cron_manager
    if _cron_manager is None:
        _cron_manager = CronManager()
    return _cron_manager
