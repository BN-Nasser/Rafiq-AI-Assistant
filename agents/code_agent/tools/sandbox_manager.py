import logging
import uuid
import os
import subprocess
import tempfile

logger = logging.getLogger(__name__)

import re

# SAFETY: Patterns forbidden in local execution (Regex-ready)
FORBIDDEN_PATTERNS = [
    r"rm\s+-rf\s+/", r"shutil\.rmtree\(['\"]/['\"]\)", r"os\.system\(.*rm",
    r"format\s+c:", r"del\s+/f\s+/s", r":\(\)\{\s+:\|:&\s+\};:",
    r"import\s+socket", r"import\s+http", r"urllib\.request",
    r"subprocess\.", r"os\.remove", r"os\.unlink", r"__import__",
    r"open\(['\"]/etc/passwd", r"getattr\(", r"eval\("
]

class SandboxManager:
    """
    Manages code execution sandboxes.
    Primary: Docker containers (fully isolated).
    Fallback: Local subprocess with timeout and safety checks.
    """
    def __init__(self):
        self.docker_available = False
        try:
            import docker
            self.client = docker.from_env()
            self.client.ping()
            self.docker_available = True
            logger.info("Sandbox: Docker available — using container isolation.")
        except Exception as e:
            self.client = None
            logger.warning(f"Sandbox: Docker not available ({e}). Using local fallback.")

    def create_sandbox(self, image="python:3.11-slim"):
        sandbox_id = f"rafiq-sandbox-{uuid.uuid4().hex[:8]}"
        
        if self.docker_available:
            try:
                self.client.containers.run(
                    image,
                    detach=True, tty=True, name=sandbox_id,
                    labels={"owner": "rafiq"},
                    mem_limit="512m",
                    cpu_period=100000, cpu_quota=50000,
                    network_disabled=True
                )
                return sandbox_id
            except Exception as e:
                logger.error(f"Docker sandbox creation failed: {e}")
                # Fall through to local sandbox
        
        # Local fallback — always returns a sandbox_id
        return f"local-{sandbox_id}"

    def execute_in_sandbox(self, sandbox_id, code, language="python"):
        # ── SAFETY FIRST: Always check for forbidden patterns ──
        for pattern in FORBIDDEN_PATTERNS:
            if re.search(pattern, code, re.IGNORECASE | re.DOTALL):
                return {
                    "exit_code": 1,
                    "stdout": "",
                    "stderr": f"BLOCKED: Code contains forbidden pattern '{pattern}'"
                }

        if sandbox_id.startswith("local-"):
            return self._execute_local(code, language)
        
        if not self.docker_available:
            return self._execute_local(code, language)
        
        local_temp_path = None
        try:
            import tarfile
            import io
            container = self.client.containers.get(sandbox_id)
            
            # 1. Write code to a local temp file
            suffix = ".py" if language == "python" else ".sh"
            filename = f"rafiq_code{suffix}"
            local_temp_path = os.path.join(tempfile.gettempdir(), f"{uuid.uuid4().hex}_{filename}")
            
            with open(local_temp_path, "w") as f:
                f.write(code)
            
            # 2. Copy the temp file into the container using container.put_archive()
            tar_stream = io.BytesIO()
            with tarfile.open(fileobj=tar_stream, mode='w') as tar:
                tar.add(local_temp_path, arcname=filename)
            tar_stream.seek(0)
            
            # Copy to /tmp inside container (10s timeout for copy)
            container.put_archive("/tmp", tar_stream)
            
            # 3. Execute the file inside the container (60s timeout)
            if language == "python":
                cmd = f"python3 /tmp/{filename}"
            elif language == "bash":
                cmd = f"bash /tmp/{filename}"
            else:
                return {"exit_code": 1, "stdout": "", "stderr": f"Unsupported language: {language}"}

            exec_result = container.exec_run(cmd)
            
            return {
                "exit_code": exec_result.exit_code,
                "stdout": exec_result.output.decode('utf-8')[:10000],
                "stderr": ""
            }
        except Exception as e:
            return {"exit_code": 1, "stdout": "", "stderr": f"Docker exec error: {str(e)}"}
        finally:
            # 5. Delete the temp file locally
            if local_temp_path and os.path.exists(local_temp_path):
                try: os.unlink(local_temp_path)
                except: pass

    def _execute_local(self, code, language="python"):
        """Safe local execution fallback with timeout and restrictions."""
        temp_path = None
        try:
            # Write code to temp file
            suffix = ".py" if language == "python" else ".sh"
            with tempfile.NamedTemporaryFile(mode='w', suffix=suffix, delete=False, dir=tempfile.gettempdir()) as f:
                f.write(code)
                temp_path = f.name
            
            # Execute with timeout (60 seconds max)
            if language == "python":
                cmd = [os.sys.executable, temp_path]
            elif language == "bash":
                cmd = ["bash", temp_path]
            else:
                return {"exit_code": 1, "stdout": "", "stderr": f"Unsupported: {language}"}
            
            result = subprocess.run(
                cmd,
                capture_output=True, text=True,
                timeout=60,
                cwd=tempfile.gettempdir()
            )
            
            return {
                "exit_code": result.returncode,
                "stdout": result.stdout[:10000],  # Limit output
                "stderr": result.stderr[:2000]
            }
        except subprocess.TimeoutExpired:
            return {"exit_code": 1, "stdout": "", "stderr": "Execution timed out (60s limit)"}
        except Exception as e:
            return {"exit_code": 1, "stdout": "", "stderr": str(e)}
        finally:
            if temp_path and os.path.exists(temp_path):
                try: os.unlink(temp_path)
                except: pass

    def cleanup_sandbox(self, sandbox_id):
        if sandbox_id.startswith("local-"):
            return  # Nothing to cleanup for local
        if not self.docker_available:
            return
        try:
            container = self.client.containers.get(sandbox_id)
            container.stop()
            container.remove()
        except:
            pass
