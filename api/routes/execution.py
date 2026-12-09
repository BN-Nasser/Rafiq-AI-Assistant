
from fastapi import APIRouter
from services.execution.sandbox_manager import SandboxService
from services.execution.computer_use import ExecutionService

router = APIRouter(prefix="/api/execution", tags=["execution"])
sandbox_svc = SandboxService()
exec_svc = ExecutionService()

@router.post("/code/execute")
async def api_code_execute(code: str, language: str = "python"):
    return await sandbox_svc.execute(code, language)

@router.get("/code/sandbox/status")
async def api_code_sandbox_status():
    return sandbox_svc.get_status()

@router.get("/computer-use/screenshot")
async def api_computer_use_screenshot():
    return {"screenshot": await exec_svc.capture_screen()}
