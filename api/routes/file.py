import uuid
from fastapi import APIRouter, Form
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
from services.file.analyzer import FileService
from services.file.task_manager import TaskManager

router = APIRouter(prefix="/api/file", tags=["file"])

# Local instances for the route (or passed via dependency injection)
task_manager = TaskManager()
file_svc = FileService(task_manager)

class EDARequest(BaseModel):
    file_path: str
    target_col: Optional[str] = None
    feature_cols: Optional[List[str]] = None
    config: Optional[Dict[str, Any]] = None

@router.post("/analyze")
async def api_file_analyze(
    file_path: str = Form(...),
    message: str = Form(""),
    intent_detail: str = Form("menu")
):
    from workers.tasks import analyze_file_task
    task_id = str(uuid.uuid4())
    analyze_file_task.delay(task_id, file_path)
    
    return {
        "status": "queued",
        "task_id": task_id,
        "message": "Analysis started in background."
    }

@router.post("/eda/run")
async def api_file_eda_run(req: EDARequest):
    import pandas as pd
    try:
        df = pd.read_csv(req.file_path) if req.file_path.endswith(".csv") else pd.read_excel(req.file_path)
        task_id = file_svc.start_eda_task(df, req.target_col, req.feature_cols, req.config or {})
        return {"status": "started", "task_id": task_id}
    except Exception as e:
        return {"status": "error", "message": str(e)}

@router.get("/eda/status/{task_id}")
async def api_file_eda_status(task_id: str):
    res = task_manager.get_task(task_id)
    if not res:
        return {"error": "Task not found"}
    return res
