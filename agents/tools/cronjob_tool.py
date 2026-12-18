from typing import Dict, Any, Optional
import json

def cronjob(
    action: str,
    prompt: Optional[str] = None,
    schedule: Optional[str] = None,
    name: Optional[str] = None,
    job_id: Optional[str] = None,
    channel: str = "telegram",
    chat_id: str = ""
) -> str:
    """
    Manage scheduled background tasks (Cron jobs).
    
    Args:
        action (str): One of: 'create', 'list', 'remove'
        prompt (str): The full task instruction (only for 'create').
        schedule (str): Standard crontab expression (e.g. '0 9 * * *') (only for 'create').
        name (str): A human-friendly name for the job (only for 'create').
        job_id (str): The ID of the job to remove (only for 'remove').
        channel (str): The origin channel (automatically filled by system).
        chat_id (str): The origin chat ID (automatically filled by system).
    """
    from agents.services.cron_scheduler import get_cron_manager
    manager = get_cron_manager()
    
    action = action.strip().lower()

    if action == "create":
        if not schedule:
            return "Error: schedule is required for action 'create'."
        if not prompt:
            return "Error: prompt is required for action 'create'."
        
        try:
            new_id = manager.add_job(prompt, schedule, name or "", channel, chat_id)
        except ValueError as e:
            return f"Error: {e} Use a 5-field crontab like '0 9 * * *'."
        except RuntimeError as e:
            return f"Error: the job was not scheduled: {e}"
        return json.dumps({
            "success": True,
            "message": f"Cron job created successfully.",
            "job_id": new_id,
            "name": name,
            "schedule": schedule
        }, ensure_ascii=False)

    elif action == "list":
        jobs = manager.list_jobs()
        # Filter jobs for this specific chat_id
        user_jobs = [j for j in jobs if j.get("chat_id") == chat_id]
        return json.dumps({
            "success": True,
            "count": len(user_jobs),
            "jobs": user_jobs
        }, ensure_ascii=False)

    elif action == "remove":
        if not job_id:
            return "Error: job_id is required for action 'remove'."
        # A chat may only remove its own jobs.
        owned = any(j.get("id") == job_id and j.get("chat_id") == chat_id for j in manager.list_jobs())
        if not owned:
            return json.dumps({"success": False, "error": f"Job {job_id} not found."}, ensure_ascii=False)
        if not manager.remove_job(job_id):
            # A job that could not be saved out is still scheduled, and saying
            # "removed" would leave it running.
            return json.dumps({
                "success": False,
                "error": f"Job {job_id} could not be removed and is still scheduled.",
            }, ensure_ascii=False)
        return json.dumps({"success": True, "message": f"Job {job_id} removed."}, ensure_ascii=False)

    else:
        return f"Error: Unknown action '{action}'."
