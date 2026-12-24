from workers.celery_app import celery_app
from services.file.task_manager import TaskManager
import logging
import time

logger = logging.getLogger(__name__)
task_manager = TaskManager()

@celery_app.task(bind=True, name="analyze_file")
def analyze_file_task(self, task_id: str, file_path: str, user_id: str = "default"):
    """Background file analysis task."""
    try:
        task_manager.update_task(task_id, "Running Analysis", 10)
        
        # Simulate heavy work or call the real service
        from agents.file_agent.core import analyze_file
        result = analyze_file(file_path, "menu")
        
        # Convert result objects to dicts for JSON serialization
        serializable_result = {}
        if hasattr(result, "__dict__"):
            serializable_result = {k: (v.__dict__ if hasattr(v, "__dict__") else v) for k, v in result.__dict__.items()}
        else:
            serializable_result = result

        # A reported analysis error is a failure, not a finished job: the file
        # could not be read, so do not hand the UI an empty 100% result.
        problem = getattr(result, "error", None)
        if problem:
            logger.warning("Analysis task %s could not analyse the file", task_id)
            task_manager.update_task(
                task_id, f"Failed: {problem}", 0, is_done=True, result=serializable_result
            )
            return {"status": "error", "task_id": task_id, "message": str(problem)}

        task_manager.update_task(task_id, "Completed", 100, is_done=True, result=serializable_result)
        return {"status": "success", "task_id": task_id}
        
    except Exception as e:
        logger.error("Task %s failed (%s)", task_id, type(e).__name__)
        task_manager.update_task(
            task_id, "Failed: the file could not be analyzed.", 0, is_done=True
        )
        raise self.retry(exc=e, countdown=60, max_retries=3)

@celery_app.task(bind=True, name="process_email")
def process_email_task(self, task_id: str, email_data: dict, user_id: str = "default"):
    """Background email processing task."""
    try:
        task_manager.update_task(task_id, "Processing Email", 50)
        # Email logic here...
        time.sleep(2) 
        task_manager.update_task(task_id, "Completed", 100, is_done=True)
        return {"status": "success"}
    except Exception as e:
        logger.error("Email task %s failed (%s)", task_id, type(e).__name__)
        task_manager.update_task(
            task_id, "Failed: the email could not be processed.", 0, is_done=True
        )
        raise self.retry(exc=e, countdown=30, max_retries=2)

@celery_app.task(name="workers.tasks.subconscious_loop")
def subconscious_loop():
    from services.memory.subconscious import subconscious_engine
    subconscious_engine.run_cycle()

@celery_app.task(name="workers.tasks.morning_digest")
def morning_digest(user_id: str):
    from services.memory.subconscious import subconscious_engine
    digest = subconscious_engine.generate_morning_digest(user_id)
    return {"digest": digest}
