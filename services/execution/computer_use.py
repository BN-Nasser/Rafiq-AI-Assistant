
import asyncio
import logging
from agents.computer_use_agent.tools import screen

logger = logging.getLogger(__name__)

class ExecutionService:
    async def capture_screen(self):
        return screen.take_screenshot()
