
import uuid
import threading
import logging

logger = logging.getLogger(__name__)

class TaskManager:
    def __init__(self):
        self.tasks = {} # In-memory for now, to be moved to Redis/DB as per High Level Plan

    def create_task(self):
        task_id = str(uuid.uuid4())
        self.tasks[task_id] = {
            "current_step": "Queued",
            "progress_pct": 0,
            "is_done": False,
            "result": None
        }
        return task_id

    def update_task(self, task_id, step, progress, is_done=False, result=None):
        if task_id in self.tasks:
            self.tasks[task_id].update({
                "current_step": step,
                "progress_pct": progress,
                "is_done": is_done,
                "result": result
            })

    def get_task(self, task_id):
        return self.tasks.get(task_id)
