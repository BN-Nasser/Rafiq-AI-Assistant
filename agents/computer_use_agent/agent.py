import logging
import asyncio
from graph.state import GraphState
from agents.computer_use_agent.core import ComputerUseCore

logger = logging.getLogger(__name__)

class ComputerUseAgent:
    def __init__(self):
        self.core = ComputerUseCore()

    async def run(self, state: GraphState) -> dict:
        user_input = state.get("user_input", "")
        text_l = (user_input or "").lower()
        intent_detail = (state.get("intent_detail") or "").lower()
        
        # 1. Confirmation Safety
        if state.get("requires_confirmation") and not state.get("confirmed"):
            return {
                "chat_reply": "⚠️ This task requires controlling your computer. Do you want me to proceed?",
                "requires_confirmation": True,
                "current_step": "computer_use_wait_confirmation"
            }

        # 2. Triage Task (Simple vs Complex) via LLM
        triage = await self.core.triage_task(user_input)
        
        if triage == "SIMPLE":
            res = await self.core.run_shell_only(user_input)
            return {**res, "current_step": "computer_use_done"}

        # 3. Main Loop (Plan -> Execute -> Verify) for COMPLEX tasks
        # Check screenshot deps
        from .tools.screen import _check_screenshot_deps
        screen_ok, _ = _check_screenshot_deps()
        if not screen_ok:
            # Fallback to shell if screen is unavailable
            res = await self.core.run_shell_only(user_input)
            return {**res, "current_step": "computer_use_done"}

        loop_res = await self.core.execute_task_loop(user_input)
        results = loop_res.get("steps", [])
        attachment = loop_res.get("attachment")
        
        # 4. Generate Final Reply
        from utils.llm import chat
        reply_prompt = (
            f"User: {user_input}\nResults: {results}\n"
            "Summarize clearly in English what was done (paths found, commands run).\n"
            "Do NOT state that a file was delivered or uploaded to WhatsApp/Telegram; "
            "delivery is a separate system step. Say only that the file was located or prepared when applicable."
        )
        reply = await asyncio.to_thread(chat, reply_prompt, system="Rafiq Assistant", agent_name="ComputerReply")

        return {
            "computer_use_result": {"results": results},
            "chat_reply": reply,
            "attachment": attachment,
            "current_step": "computer_use_done"
        }

async def run_agent(state: GraphState) -> dict:
    try:
        agent = ComputerUseAgent()
        return await agent.run(state)
    except Exception as e:
        from utils.llm import log
        # The reply is already a plain sentence; the log gets the exception
        # class only, never the provider's or the tool's own text.
        log("ComputerUse", f"Crash protected ({type(e).__name__})", "ERROR")
        return {
            "current_step": "computer_use_done",
            "chat_reply": "عذراً، واجهت مشكلة أثناء محاولة التحكم في الكمبيوتر. تأكد من أن النظام يدعم هذه الخاصية وحاول مرة أخرى.",
            "active_agents": ["Computer Use Agent"]
        }
