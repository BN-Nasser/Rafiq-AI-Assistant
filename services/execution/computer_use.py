
import asyncio
import logging
from agents.computer_use_agent.tools import screen

logger = logging.getLogger(__name__)

class ExecutionService:
    async def run_code(self, code: str, language: str = "python"):
        from agents.code_agent.core import CodeCore
        core = CodeCore()
        return await core.execute(code)

    async def capture_screen(self):
        return screen.take_screenshot()

    async def analyze_screen(self, instruction: str):
        return screen.analyze_screen_state(None, instruction)
