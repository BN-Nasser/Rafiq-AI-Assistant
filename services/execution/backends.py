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
            self.client.ping()
            logger.info("[DockerBackend] Connected to Docker successfully.")
        except Exception as e:
            self.client = None
            logger.warning(f"[DockerBackend] Docker not available: {e}")

    async def execute(self, code: str, language: str = "python", network_disabled: bool = True, mem_limit: str = "256m") -> ExecutionResult:
        if not self.client:
            return ExecutionResult(1, "", "Docker not available")

        # Local safety filter as an added guardrail
        safety_error = self._check_safety(code)
        if safety_error:
            return ExecutionResult(1, "", safety_error)

        import time
        container = None
        try:
            container_name = f"rafiq-exec-{uuid.uuid4().hex[:8]}"
            cmd = ["python3", "-c", code] if language == "python" else ["bash", "-c", code]
            
            # nano_cpus: 500,000,000 equals 0.5 CPU core maximum
            container = self.client.containers.run(
                self.image,
                command=cmd,
                detach=True,
                name=container_name,
                mem_limit=mem_limit,
                nano_cpus=500000000,
                network_disabled=network_disabled,
                pids_limit=50,
                labels={"owner": "rafiq"}
            )

            # Wait with a strict 30 second timeout
            exit_status = None
            timeout = 30.0
            start_time = time.time()
            
            while time.time() - start_time < timeout:
                container.reload()
                if container.status == "exited":
                    exit_status = container.attrs["State"]["ExitCode"]
                    break
                await asyncio.sleep(0.5)

            if exit_status is None:
                # Execution timed out
                try:
                    container.kill()
                except Exception:
                    pass
                return ExecutionResult(1, "", "Timeout: Execution exceeded 30s limit")

            # Collect output logs
            logs_stdout = container.logs(stdout=True, stderr=False).decode("utf-8", errors="replace")
            logs_stderr = container.logs(stdout=False, stderr=True).decode("utf-8", errors="replace")

            return ExecutionResult(exit_status, logs_stdout, logs_stderr)
        except Exception as e:
            logger.error(f"[DockerBackend] Execution error: {e}")
            return ExecutionResult(1, "", str(e))
        finally:
            if container:
                try:
                    container.remove(force=True)
                except Exception:
                    pass

class SSHBackend(BaseBackend):
    def __init__(self, host: str, username: str, password: Optional[str] = None):
        self.host = host
        self.username = username
        self.password = password

    async def execute(self, code: str, language: str = "python") -> ExecutionResult:
        return ExecutionResult(1, "", "SSH Backend: Not implemented")

class ExecutionManager:
    def __init__(self):
        self.backends = {
            "local": LocalBackend(),
            "docker": DockerBackend(),
        }

    async def run(self, code: str, language: str = "python", backend: Optional[str] = None, trust_level: str = "standard") -> ExecutionResult:
        # Determine best available backend
        has_docker = self.backends["docker"].client is not None
        
        if backend is None:
            backend = "docker" if has_docker else "local"

        # Force Docker for lower trust levels to ensure complete isolation
        if trust_level in ["restricted", "pending", "blocked"] and has_docker:
            backend = "docker"

        engine = self.backends.get(backend, self.backends["local"])

        # Trust level policies: standard and trusted gets customized permissions
        network_disabled = True
        mem_limit = "256m"

        if trust_level == "trusted":
            network_disabled = False  # Trusted execution can use network/APIs
            mem_limit = "512m"
        elif trust_level == "standard":
            network_disabled = True   # Standard execution runs local/offline only

        if isinstance(engine, DockerBackend):
            return await engine.execute(code, language, network_disabled=network_disabled, mem_limit=mem_limit)
        else:
            return await engine.execute(code, language)

execution_manager = ExecutionManager()

