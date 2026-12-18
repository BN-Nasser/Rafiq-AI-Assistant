import os
import json
import shutil
import tempfile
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
        # Why the job file could not be read, if it could not.
        self.load_error = ""
        # False once the job file is unreadable and could not be backed up:
        # writing then would replace the only copy with an empty list.
        self._writable = True
        self._load_jobs()

    def _load_jobs(self):
        self.load_error = ""
        if not self.data_file.exists():
            self._save_jobs()
            return
        try:
            with open(self.data_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                raise ValueError("the job file does not hold a job list")
            self.jobs = data
        except Exception as e:
            logger.error(f"Failed to load cronjobs: {e}")
            self.jobs = {}
            self.load_error = str(e)
            # The next save would replace this file with an empty list, so the
            # unreadable version is kept next to it first.
            if not self._preserve_unreadable_file():
                self._writable = False

    def _preserve_unreadable_file(self) -> bool:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup = self.data_file.with_name(f"{self.data_file.name}.corrupt-{stamp}")
        try:
            shutil.copy2(self.data_file, backup)
            logger.error(f"cronjobs: kept the unreadable job file as {backup}")
            return True
        except OSError as e:
            logger.error(f"cronjobs: could not keep a copy of the unreadable job file: {e}")
            return False

    def _save_jobs(self) -> bool:
        """Write the job list atomically. False means it was not written."""
        if not self._writable:
            logger.error("cronjobs: the job file is unreadable and unsaved; not overwriting it")
            return False

        tmp = None
        try:
            self.data_file.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(
                dir=str(self.data_file.parent),
                prefix=f".{self.data_file.name}.",
                suffix=".tmp",
            )
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self.jobs, f, indent=4)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.data_file)
            tmp = None
            return True
        except OSError as e:
            logger.error(f"Failed to save cronjobs: {e}")
            return False
        finally:
            if tmp and os.path.exists(tmp):
                try:
                    os.unlink(tmp)
                except OSError:
                    pass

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
        if not self._save_jobs():
            # Not saved is not scheduled: it would vanish at the next restart
            # while the user was told it had been created.
            self.jobs.pop(job_id, None)
            raise RuntimeError("the job could not be saved, so it was not created")
        self._schedule_apscheduler_job(job_id, job_data)
        return job_id

    def remove_job(self, job_id: str) -> bool:
        if job_id not in self.jobs:
            return False
        removed = self.jobs.pop(job_id)
        if not self._save_jobs():
            # Put it back: the file still lists it, so it would run again after
            # a restart even though the user was told it was removed.
            self.jobs[job_id] = removed
            return False
        try:
            self.scheduler.remove_job(job_id)
        except Exception:
            pass
        return True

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
