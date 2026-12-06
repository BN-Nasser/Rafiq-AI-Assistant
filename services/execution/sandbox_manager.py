
import docker
import logging
from agents.code_agent.tools.sandbox_manager import SandboxManager

logger = logging.getLogger(__name__)

class SandboxService:
    def __init__(self):
        self.manager = SandboxManager()

    def execute(self, code: str, language: str = "python"):
        sid = self.manager.create_sandbox()
        try:
            res = self.manager.execute_in_sandbox(sid, code, language)
            return res
        finally:
            self.manager.cleanup_sandbox(sid)

    def get_status(self):
        try:
            client = docker.from_env()
            containers = client.containers.list(filters={"label": "owner=rafiq"})
            return {"active_sandboxes": len(containers)}
        except Exception:
            return {"active_sandboxes": 0, "error": "Docker not found or inaccessible"}
