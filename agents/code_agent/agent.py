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

        if intent == "task_approve":
            return await self._handle_task_approval(state)
        elif intent == "task_edit":
            return await self._run_with_plan(state)
        
        if user_input.strip().lower() in ('/task', '/tasks') and channel in ('telegram', 'whatsapp'):
            return self._send_task_template()
        
        if user_input.strip().startswith(("./task", "task ")):
            return await self._handle_cli_command(state, user_input.strip())

        if self.core.is_complex(user_input):
            return await self._run_with_plan(state)
        else:
            return await self._run_direct(user_input)

    async def _run_direct(self, user_input: str) -> dict:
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

        for attempt in range(max_retries):
            self._emit("code", RUNNING, f"Attempt {attempt+1}/{max_retries}...")
            current_code = self.core.write_code(user_input, language, current_code, last_error)
            result = self.core.execute_code(sandbox_id, current_code, language)

            if result.get("exit_code") == 0:
                best_result = result
                best_result["code"] = current_code
                break
            else:
                last_error = result.get("stderr") or result.get("stdout") or str(result)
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
        user_input = state.get("user_input", "")
        channel = state.get("channel", "web")

        self._emit("code", RUNNING, "Analyzing request and creating plan...")
        tasks = self.core.generate_task_breakdown(user_input)
        filepath = self.core.generate_task_md(user_input, tasks, channel)
        plan_text = self.core.format_plan_for_display(tasks)

        state["pending_task_plan"] = filepath
        state["requires_confirmation"] = True

        if channel == "web":
            return {
                "chat_reply": f"**Execution Plan**\n\n{plan_text}\n\n─────────────────\nDo you want to proceed? Send **yes** to execute, or edit the plan and send it back.",
                "pending_task_plan": filepath, "requires_confirmation": True
            }
        else:
            return {
                "chat_reply": f"📋 Execution Plan:\n\n{plan_text}", "attachment": filepath,
                "pending_task_plan": filepath, "requires_confirmation": True
            }

    async def _handle_task_approval(self, state: GraphState) -> dict:
        filepath = state.get("pending_task_plan")
        if not filepath or not os.path.exists(filepath):
            return {"chat_reply": "❌ No pending plan found for approval."}

        self.core.approve_task(filepath)

        def on_step_done(step_info):
            status_map = {"running": RUNNING, "done": DONE, "failed": ERROR}
            self._emit("code", status_map.get(step_info["status"], RUNNING), f"{step_info['title']} ({step_info['status']})")

        result = await self.core.execute_task(filepath, on_step_done)
        state["pending_task_plan"] = None
        state["requires_confirmation"] = False

        return {
            "chat_reply": f"✅ Plan executed successfully\nDone: {result['done']}/{result['total']}\nFailed: {result['failed']}/{result['total']}",
            "attachment": filepath
        }

    async def _handle_cli_command(self, state: GraphState, command: str) -> dict:
        parts = command.replace("./task", "task").split()
        if len(parts) < 2: return {"chat_reply": "❓ Available task commands: `task list`, `task show ID`, `task run ID`"}
        
        cmd = parts[1].lower()
        arg = parts[2] if len(parts) > 2 else None
        
        if cmd == "list":
            tasks = self.core.get_task_list()
            if not tasks: return {"chat_reply": "📋 No current tasks."}
            text = "📋 **Task List:**\n\n"
            for t in tasks:
                icon = "✅" if t['status'] == "done" else "⏳" if t['status'] == "running" else "📋"
                text += f"{icon} `{t['id']}` | {t['title']} | *{t['status']}*\n"
            return {"chat_reply": text}
        elif cmd == "show":
            if not arg: return {"chat_reply": "❌ Please specify the Task ID."}
            filepath = self.core.find_task_file(arg)
            if not filepath: return {"chat_reply": f"❌ Task not found: {arg}"}
            with open(filepath, 'r', encoding='utf-8') as f: content = f.read()
            return {"chat_reply": f"📄 **Task Details:**\n\n```markdown\n{content}\n```"}
        elif cmd == "run":
            if not arg: return {"chat_reply": "❌ Please specify the Task ID to run."}
            filepath = self.core.find_task_file(arg)
            if not filepath: return {"chat_reply": f"❌ Task not found: {arg}"}
            state["pending_task_plan"] = filepath
            return await self._handle_task_approval(state)
        return {"chat_reply": f"❌ Unknown command: {cmd}"}

    def _send_task_template(self) -> dict:
        template_path = os.path.join("data", "tasks", "task_template.md")
        return {"chat_reply": "I've sent you a task template file.", "attachment": template_path}

    def _emit(self, step, status, action="", elapsed=0.0):
        if self.state is None: return
        event = build_agent_event(step, status, action, elapsed)
        if "pipeline_log" not in self.state or self.state["pipeline_log"] is None:
            self.state["pipeline_log"] = []
        self.state["pipeline_log"].append(event)
        self.state["current_node"] = step
        self.state["current_action"] = action

async def run_agent(state: GraphState) -> dict:
    agent = CodeAgent()
    return await agent.run(state)
