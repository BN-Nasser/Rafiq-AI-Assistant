
import uuid
import json
import logging
import redis
from typing import Optional

logger = logging.getLogger(__name__)

class TaskManager:
    def __init__(self, host="localhost", port=6379, db=0):
        self.redis = redis.Redis(host=host, port=port, db=db, decode_responses=True)
        self.prefix = "rafiq:task:"
        self.ttl = 86400  # 24 hours

    def create_task(self):
        task_id = str(uuid.uuid4())
        initial_state = {
            "current_step": "Queued",
            "progress_pct": 0,
            "is_done": False,
            "result": None
        }
        self.redis.setex(
            f"{self.prefix}{task_id}",
            self.ttl,
            json.dumps(initial_state)
        )
        return task_id

    def update_task(self, task_id, step, progress, is_done=False, result=None):
        key = f"{self.prefix}{task_id}"
        task_data = self.get_task(task_id)
        if not task_data:
            task_data = {
                "current_step": "Queued",
                "progress_pct": 0,
                "is_done": False,
                "result": None
            }
        
        task_data.update({
            "current_step": step,
            "progress_pct": progress,
            "is_done": is_done,
            "result": result
        })
        self.redis.setex(key, self.ttl, json.dumps(task_data))

    def get_task(self, task_id):
        data = self.redis.get(f"{self.prefix}{task_id}")
        if data:
            try:
                return json.loads(data)
            except json.JSONDecodeError:
                return None
        return None
