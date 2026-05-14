import os
import subprocess
import tempfile
import uuid
import re
import logging
import asyncio
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List

logger = logging.getLogger(__name__)

FORBIDDEN_PATTERNS = [
    r"rm\s+-rf\s+/", r"shutil\.rmtree\(['\"]/['\"]\)", r"os\.system\(.*rm",
    r"format\s+c:", r"del\s+/f\s+/s", r":\(\)\{\s+:\|:&\s+\};:",
    r"import\s+socket", r"import\s+http", r"urllib\.request",
    r"subprocess\.", r"os\.remove", r"os\.unlink", r"__import__",
    r"open\(['\"]/etc/passwd", r"getattr\(", r"eval\("
]

class ExecutionResult:
    def __init__(self, exit_code: int, stdout: str, stderr: str):
        self.exit_code = exit_code
        self.stdout = stdout
        self.stderr = stderr

class BaseBackend(ABC):
    @abstractmethod
    async def execute(self, code: str, language: str = "python") -> ExecutionResult:
        pass

    def _check_safety(self, code: str) -> Optional[str]:
        for pattern in FORBIDDEN_PATTERNS:
            if re.search(pattern, code, re.IGNORECASE | re.DOTALL):
                return f"BLOCKED: Forbidden pattern detected: {pattern}"
        return None

class LocalBackend(BaseBackend):
    async def execute(self, code: str, language: str = "python") -> ExecutionResult:
        safety_error = self._check_safety(code)
        if safety_error:
            return ExecutionResult(1, "", safety_error)

        with tempfile.NamedTemporaryFile(mode='w', suffix='.py' if language == 'python' else '.sh', delete=False) as f:
            f.write(code)
            temp_path = f.name

        try:
            cmd = [os.sys.executable, temp_path] if language == "python" else ["bash", temp_path]
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=60)
            return ExecutionResult(proc.returncode, stdout.decode(), stderr.decode())
        except asyncio.TimeoutError:
            return ExecutionResult(1, "", "Timeout: Execution exceeded 60s")
        except Exception as e:
            return ExecutionResult(1, "", str(e))
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)

class DockerBackend(BaseBackend):
    def __init__(self, image: str = "python:3.11-slim"):
        self.image = image
        try:
            import docker
            self.client = docker.from_env()
        except:
            self.client = None

    async def execute(self, code: str, language: str = "python") -> ExecutionResult:
        if not self.client:
            return ExecutionResult(1, "", "Docker not available")

        # Docker provides isolation, so we don't strictly need _check_safety, 
        # but we keep it for extra layer
        safety_error = self._check_safety(code)
        if safety_error:
            return ExecutionResult(1, "", safety_error)

        container = None
        try:
            container_name = f"rafiq-exec-{uuid.uuid4().hex[:8]}"
            container = self.client.containers.run(
                self.image,
                command="sleep 300", # Keep it alive
                detach=True,
                name=container_name,
                mem_limit="512m",
                network_disabled=True
            )

            filename = "exec_code.py" if language == "python" else "exec_code.sh"
            # In a real scenario, we'd copy the file. For simplicity in this tool call:
            exec_cmd = ["python3", "-c", code] if language == "python" else ["bash", "-c", code]
            
            # Using exec_run
            res = container.exec_run(exec_cmd)
            return ExecutionResult(res.exit_code, res.output.decode(), "")
        except Exception as e:
            return ExecutionResult(1, "", str(e))
        finally:
            if container:
                try:
                    container.stop(timeout=1)
                    container.remove()
                except: pass

class SSHBackend(BaseBackend):
    def __init__(self, host: str, username: str, password: Optional[str] = None):
        self.host = host
        self.username = username
        self.password = password

    async def execute(self, code: str, language: str = "python") -> ExecutionResult:
        # Placeholder for SSH execution using paramiko
        return ExecutionResult(1, "", "SSH Backend: Not fully implemented (Requires paramiko)")

class ExecutionManager:
    def __init__(self):
        self.backends = {
            "local": LocalBackend(),
            "docker": DockerBackend(),
        }

    async def run(self, code: str, language: str = "python", backend: str = "local") -> ExecutionResult:
        engine = self.backends.get(backend, self.backends["local"])
        return await engine.execute(code, language)

execution_manager = ExecutionManager()
