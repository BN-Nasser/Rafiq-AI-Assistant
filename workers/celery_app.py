from celery import Celery
import os

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

celery_app = Celery(
    "rafiq_workers",
    broker=REDIS_URL,
    backend=REDIS_URL,
    include=["workers.tasks"]
)

from celery.schedules import crontab

celery_app.conf.beat_schedule = {
    "subconscious-hourly": {
        "task": "workers.tasks.subconscious_loop",
        "schedule": crontab(minute=0),
    },
    "morning-digest": {
        "task": "workers.tasks.morning_digest",
        "schedule": crontab(hour=7, minute=0),
        "args": ("default_user",)
    },
}

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="Africa/Cairo",
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    result_expires=86400,
)
