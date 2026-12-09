import logging
import uuid
from typing import Optional, Dict, Any

logger = logging.getLogger(__name__)

from services.execution.backends import execution_manager

class SandboxManager:
    def __init__(self):
        self.docker_available = self._check_docker()
        self.default_backend = "docker" if self.docker_available else "local"

    def _check_docker(self) -> bool:
        try:
            import docker
            client = docker.from_env()
            client.ping()
            return True
        except Exception:
            return False

    def can_execute(self) -> bool:
        return execution_manager.isolated_backend_available()

    async def execute(self, code: str, language: str = "python", backend: Optional[str] = None) -> Dict[str, Any]:
        target_backend = backend or self.default_backend
        result = await execution_manager.run(code, language, target_backend)
        return {
            "exit_code": result.exit_code,
            "stdout": result.stdout,
            "stderr": result.stderr
        }

    def create_sandbox(self, image="python:3.11-slim"):
        return f"sandbox-{uuid.uuid4().hex[:8]}"

    def cleanup_sandbox(self, sandbox_id):
        pass
