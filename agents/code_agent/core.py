import logging
from typing import Dict, Any

from .tools.sandbox_manager import SandboxManager
from .tools.code_writer import CodeWriter

logger = logging.getLogger(__name__)

class CodeCore:
    def __init__(self):
        self.sandbox = SandboxManager()
        self.writer = CodeWriter()

    def is_complex(self, user_input: str) -> bool:
        """
        Uses the LLM to determine if a coding request is complex enough 
        to require a multi-step execution plan.
        """
        from utils.llm import chat
        
        # Fast path for very short queries
        if len(user_input.split()) < 4:
            return False
            
        prompt = (
            f"Evaluate if the following programming request is 'complex' and requires breaking down "
            f"into multiple sequential steps (e.g., creating multiple files, setting up architecture, "
            f"building a full app, or multi-stage data processing).\n\n"
            f"If it is a simple single-function request, bug fix, or simple script, reply NO.\n"
            f"If it requires a multi-step plan, reply YES.\n\n"
            f"Request: \"{user_input}\"\n\n"
            f"Reply ONLY with YES or NO."
        )
        
        try:
            response = chat(prompt, system="Senior Developer Analyst", agent_name="ComplexityDecider")
            return "YES" in str(response or "").upper()
        except Exception as e:
            logger.error(f"Error in is_complex: {e}")
            return False

    def detect_language(self, user_input: str) -> str:
        return self.writer.detect_language(user_input)

    def write_code(self, user_input: str, language: str, current_code: str = "", last_error: str = None) -> str:
        return self.writer.write_code(user_input, language, current_code, last_error)

    async def execute_code(self, sandbox_id: str, code: str, language: str) -> Dict[str, Any]:
        # Let SandboxManager pick its default backend (Docker when available,
        # otherwise local). Forcing "docker" made every run fail with
        # "Docker not available" on machines without Docker.
        return await self.sandbox.execute(code, language)

    def can_execute(self) -> bool:
        return self.sandbox.can_execute()

    def create_sandbox(self) -> str:
        return self.sandbox.create_sandbox()

    def cleanup_sandbox(self, sandbox_id: str):
        self.sandbox.cleanup_sandbox(sandbox_id)
