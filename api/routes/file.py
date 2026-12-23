import logging
import uuid
from fastapi import APIRouter, Form
from fastapi.responses import JSONResponse
from utils.path_guard import PathNotAllowed, open_allowed, resolve_allowed
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
from services.file.analyzer import FileService
from services.file.task_manager import TaskManager

router = APIRouter(prefix="/api/file", tags=["file"])

logger = logging.getLogger("Rafiq.FileAPI")

# Shown when the data could not be read. A pandas error quotes the value it
# choked on, which is a cell from the user's own file, so the page gets this
# sentence and the log gets the error type.
READ_FAILED = "The file could not be read as a table. The details are in the server log."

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
    try:
        file_path = str(resolve_allowed(file_path))
    except PathNotAllowed as e:
        return JSONResponse(status_code=403, content={"status": "error", "message": str(e)})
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
        safe_path = str(resolve_allowed(req.file_path))
    except PathNotAllowed as e:
        return JSONResponse(status_code=403, content={"status": "error", "message": str(e)})
    try:
        # Read through the guard's own descriptor: a symlink swapped in between
        # the check and the open must not be followed.
        with open_allowed(req.file_path) as handle:
            df = pd.read_csv(handle) if safe_path.lower().endswith(".csv") else pd.read_excel(handle)
        task_id = file_svc.start_eda_task(df, req.target_col, req.feature_cols, req.config or {})
        return {"status": "started", "task_id": task_id}
    except Exception as e:
        logger.error("EDA run failed (error category: %s)", type(e).__name__)
        return {"status": "error", "message": READ_FAILED}

@router.get("/eda/status/{task_id}")
async def api_file_eda_status(task_id: str):
    res = task_manager.get_task(task_id)
    if not res:
        return {"error": "Task not found"}
    return res
