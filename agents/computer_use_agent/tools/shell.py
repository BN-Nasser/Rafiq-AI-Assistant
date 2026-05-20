import subprocess
import shlex
import logging

logger = logging.getLogger(__name__)

# SAFETY: List of dangerous patterns to block
FORBIDDEN_PATTERNS = ["rm -rf /", "format", "del /f /s", ":(){ :|:& };:"]

def run_shell(command, timeout=30, sandbox=False):
    """
    Executes a shell command safely and returns the output.
    If sandbox=True, runs the command inside an isolated Docker container.
    """
    # SAFETY: Check for forbidden patterns if running on host
    if not sandbox:
        cmd_lower = command.lower()
        for pattern in FORBIDDEN_PATTERNS:
            if pattern in cmd_lower:
                return f"Error: Command contains forbidden pattern '{pattern}'"

    if sandbox:
        import shlex
        safe_cmd = shlex.quote(command)
        command = f"docker run --rm -i ubuntu:latest bash -c {safe_cmd}"
        logger.info(f"EXECUTING SANDBOXED SHELL: {command}")
    else:
        logger.info(f"EXECUTING HOST SHELL: {command}")
    
    try:
        result = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            timeout=timeout
        )
        if result.returncode == 0:
            return result.stdout
        else:
            return f"Error: {result.stderr}"
    except subprocess.TimeoutExpired:
        return "Error: Command timed out after 30 seconds."
    except Exception as e:
        return f"Error: {str(e)}"
