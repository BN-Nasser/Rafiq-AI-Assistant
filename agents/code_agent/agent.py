import logging
import os
import time
from typing import Dict, Any
from graph.state import GraphState
from graph.agent_types.base import build_agent_event, RUNNING, DONE, ERROR
from agents.code_agent.core import CodeCore

logger = logging.getLogger(__name__)

class CodeAgent:
    def __init__(self):
        self.core = CodeCore()
        self.state = None
        self.start_time = None

    async def run(self, state: GraphState) -> dict:
        self.state = state
        self.start_time = time.time()
        user_input = state.get("user_input", "")
        intent = state.get("intent", "")
        channel = state.get("channel", "web")

        if user_input.strip().lower() in ('/task', '/tasks') and channel in ('telegram', 'whatsapp'):
            return self._send_task_template()
        
        # Code execution logic only
        if self.core.is_complex(user_input):
            return await self._run_with_plan(state)
        else:
            return await self._run_direct(user_input)

    async def _run_direct(self, user_input: str) -> dict:
        from utils.loop_detector import ToolLoopDetector
        language = self.core.detect_language(user_input)
        self._emit("code", RUNNING, f"Writing {language} code...")

        sandbox_id = self.core.create_sandbox()
        if not sandbox_id:
            self._emit("code", ERROR, "Could not create sandbox.")
            return {"chat_reply": "Error: Could not create sandbox."}

        current_code = ""
        last_error = None
        best_result = None
        max_retries = 3
        loop_detector = ToolLoopDetector(warning_threshold=2, critical_threshold=3)

        for attempt in range(max_retries):
            self._emit("code", RUNNING, f"Attempt {attempt+1}/{max_retries}...")
            current_code = self.core.write_code(user_input, language, current_code, last_error)
            result = await self.core.execute_code(sandbox_id, current_code, language)

            if result.get("exit_code") == 0:
                best_result = result
                best_result["code"] = current_code
                break
            else:
                last_error = result.get("stderr") or result.get("stdout") or str(result)
                loop_detector.record("code_exec", {"code": current_code[:200]}, last_error)
                check = loop_detector.check()
                if check.stuck:
                    self._emit("code", RUNNING, f"Loop detected: {check.message}")
                    logger.warning(f"[CodeAgent] {check.message}")
                    break
                self._emit("code", RUNNING, f"Error in attempt {attempt+1} — fixing...")

        self.core.cleanup_sandbox(sandbox_id)

        if best_result:
            self._emit("code", DONE, elapsed=round(time.time() - self.start_time, 2))
            return {
                "code_execution_result": {"code": best_result["code"], "output": best_result.get("stdout", ""), "language": language, "status": "success"},
                "chat_reply": f"Here is the generated code:\n\n```{language}\n{best_result['code']}\n```"
            }
        else:
            self._emit("code", ERROR, elapsed=round(time.time() - self.start_time, 2))
            return {
                "code_execution_result": {"code": current_code, "error": last_error, "language": language, "status": "failed"},
                "chat_reply": f"Failed to execute code after {max_retries} attempts.\n\n```{language}\n{current_code}\n```"
            }

    async def _run_with_plan(self, state: GraphState) -> dict:
        """
        Fallback handler for complex requests requiring a multi-step plan.
        For now reuse the direct execution path using the original user_input.
        """
        user_input = state.get("user_input", "") if isinstance(state, dict) else getattr(state, 'get', lambda k, d=None: d)("user_input", "")
        return await self._run_direct(user_input)

    def _emit(self, step, status, action="", elapsed=0.0):
        if self.state is None: return
        event = build_agent_event(step, status, action, elapsed)
        if "pipeline_log" not in self.state or self.state["pipeline_log"] is None:
            self.state["pipeline_log"] = []
        self.state["pipeline_log"].append(event)
        self.state["current_node"] = step
        self.state["current_action"] = action

async def run_agent(state: GraphState) -> dict:
    try:
        agent = CodeAgent()
        return await agent.run(state)
    except Exception as e:
        from utils.llm import log
        log("CodeAgent", f"Crash protected: {str(e)}", "ERROR")
        return {
            "current_step": "code_done",
            "chat_reply": "عذراً، واجهت مشكلة أثناء كتابة أو تنفيذ الكود. تأكد من صياغة الطلب بوضوح وحاول مرة أخرى.",
            "active_agents": ["Code Agent"]
        }
