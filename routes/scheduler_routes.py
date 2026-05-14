from fastapi import APIRouter
from services.scheduler.nl_scheduler import nl_scheduler
from pydantic import BaseModel

router = APIRouter(prefix="/api/scheduler", tags=["scheduler"])

class ScheduleRequest(BaseModel):
    task_description: str
    when: str
    task_type: str

@router.post("/create")
async def create_schedule(request: ScheduleRequest):
    schedule = nl_scheduler.schedule_task(
        task_name=request.task_description,
        natural_time=request.when,
        task_function=request.task_type
    )
    return {
        "success": True,
        "description": schedule["description"],
        "cron": {
            "minute": schedule["schedule"].minute,
            "hour": schedule["schedule"].hour,
            "day_of_week": schedule["schedule"].day_of_week
        }
    }
