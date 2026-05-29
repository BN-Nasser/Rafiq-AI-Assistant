import logging
import os
import time
from typing import Dict, Any
from graph.state import GraphState
from graph.agent_types.base import build_agent_event, RUNNING, DONE, ERROR
from agents.task_agent.core import TaskCore

logger = logging.getLogger(__name__)

class TaskAgent:
    def __init__(self):
        self.core = TaskCore()
        self.state = None
        self.start_time = None

    async def run(self, state: GraphState) -> dict:
        self.state = state
        self.start_time = time.time()
        user_input = state.get("user_input", "")
        intent = state.get("intent", "")
        channel = state.get("channel", "web")
        
        logger.info(f"[TaskAgent] RUN: channel={channel} intent={intent} input={user_input[:30]}...")

        if intent == "task_approve":
            return await self._handle_task_approval(state)
        elif intent == "task_edit":
            return await self._handle_task_edit(state)
        
        # Check if user wants a plan
        stripped = user_input.strip().lower()
        if stripped in ("task", "./task", "/task", "/tasks"):
            return self._handle_empty_task_request(state)
            
        if stripped.startswith(("./task", "task ", "/task ")):
            return await self._handle_cli_command(state, user_input.strip())

        # Universal Planning
        return await self._run_with_plan(state)

    async def _run_with_plan(self, state: GraphState) -> dict:
        user_input = state.get("user_input", "")
        channel = state.get("channel", "web")

        self._emit("task", RUNNING, "Analyzing project and creating multi-agent plan...")
        tasks = self.core.generate_task_breakdown(user_input)
        filepath = self.core.generate_task_md(user_input, tasks, channel)
        
        # Format for chat
        plan_text = ""
        for i, t in enumerate(tasks, 1):
            plan_text += f"**{i}. {t['title']}**\n"
            for j, sub in enumerate(t.get("subtasks", []), 1):
                plan_text += f"  - {i}.{j} {sub}\n"
        
        state["pending_task_plan"] = filepath
        state["requires_confirmation"] = True

        reply = (
            "🚀 **Task Plan Created**\n\n"
            f"{plan_text}\n"
            "─────────────────\n"
            "📄 I've attached a detailed **Markdown plan** (.md) above for your review.\n\n"
            "Please check the file. Send **yes** to start execution, or tell me what to change! 🫡"
        )
        return {
            "chat_reply": reply, 
            "attachment": filepath, 
            "pending_task_plan": filepath, 
            "requires_confirmation": True
        }

    async def _handle_task_approval(self, state: GraphState) -> dict:
        filepath = state.get("pending_task_plan")
        if not filepath or not os.path.exists(filepath):
            return {"chat_reply": "❌ No pending plan found for approval."}

        self.core.approve_task(filepath)

        def on_step_done(step_info):
            status_map = {"running": RUNNING, "done": DONE, "failed": ERROR}
            self._emit("task", status_map.get(step_info["status"], RUNNING), f"{step_info['title']} ({step_info['status']})")

        result = await self.core.execute_task(filepath, on_step_done)
        state["pending_task_plan"] = None
        state["requires_confirmation"] = False

        return {
            "chat_reply": f"✅ Execution complete\nDone: {result['done']}/{result['total']}\nFailed: {result['failed']}/{result['total']}",
            "attachment": filepath
        }

    async def _handle_task_edit(self, state: GraphState) -> dict:
        filepath = state.get("pending_task_plan")
        user_input = state.get("user_input", "")
        if user_input.lower().startswith("task edit "):
            user_input = user_input[10:].strip()
            
        channel = state.get("channel", "web")

        if not filepath or not os.path.exists(filepath):
            return await self._run_with_plan(state)

        self._emit("task", RUNNING, "Updating plan based on your request...")
        updated_content = self.core.apply_text_edit_to_plan(filepath, user_input)
        
        # Parse updated content for a new summary
        from agents.services.task_runner.engine import TaskExecutionEngine
        engine = TaskExecutionEngine()
        new_plan = engine.parse_md(filepath)
        
        plan_text = ""
        for i, t in enumerate(new_plan.get("tasks", []), 1):
            plan_text += f"**{i}. {t['title']}**\n"
            for j, sub in enumerate(t.get("subtasks", []), 1):
                plan_text += f"  - {i}.{j} {sub}\n"

        state["requires_confirmation"] = True
        
        reply = f"✅ **Plan Updated Successfully**\n\n{plan_text}\n─────────────────\nSend **yes** to execute, or continue editing."
        return {
            "chat_reply": reply, 
            "attachment": filepath, 
            "updated_md": updated_content, 
            "tasks": new_plan.get("tasks", []),
            "pending_task_plan": filepath, 
            "requires_confirmation": True
        }

    async def _handle_cli_command(self, state: GraphState, command: str) -> dict:
        parts = command.strip().lower().replace("./task", "task").replace("/task", "task").split()
        if len(parts) < 2: 
            return {"chat_reply": "❓ **Task Planner Commands:**\n\n"
                                 "• `task list` - Show current tasks\n"
                                 "• `task show ID` - See full plan details\n"
                                 "• `task run ID` - Start executing a plan\n"
                                 "• `task edit text...` - Edit a pending plan"}
        
        cmd = parts[1].lower()
        arg = parts[2] if len(parts) > 2 else None
        
        if cmd == "list":
            tasks = self.core.get_task_list()
            if not tasks: return {"chat_reply": "📋 No current tasks."}
            text = "📋 **Current Tasks:**\n\n"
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
        elif cmd == "edit":
            return await self._handle_task_edit(state)
        
        # If it's something like "task build a website", it's a new plan request
        return await self._run_with_plan(state)

    def _handle_empty_task_request(self, state: GraphState) -> dict:
        channel = state.get("channel", "web")
        
        if channel in ("whatsapp", "telegram"):
            reply = (
                "🚀 **Project Architect (Mobile Mode)**\n\n"
                "To build your project plan, please write your task list using this format:\n"
                "• `1` Main project / phase\n"
                "• `1.1` Subtask\n"
                "• `1.1.1` Nested detail\n\n"
                "Example:\n"
                "1 Build a Website\n"
                "1.1 Design Landing Page\n"
                "1.1.1 Create Header Section\n\n"
                "Send your list now in Arabic or English, and I will build the full technical plan in English for you."
            )
            return {"chat_reply": reply, "requires_confirmation": False}
        else:
            # Web/Desktop Mode
            reply = (
                "🚀 **Project Architect mode activated**\n\n"
                "I am ready to help you plan your next project. Write your task list in the panel below, one task per line.\n\n"
                "**Note:** You can write in Arabic, and I will convert it into a professional English plan for the best technical results."
            )
            self.state["show_task_input"] = True
            return {"chat_reply": reply, "show_task_input": True, "requires_confirmation": False}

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
        agent = TaskAgent()
        return await agent.run(state)
    except Exception as e:
        from utils.llm import log
        log("TaskAgent", f"Crash protected: {str(e)}", "ERROR")
        return {
            "current_step": "task_planner_done",
            "chat_reply": "عذراً، واجهت مشكلة أثناء إدارة خطة المهام. حاول إعادة صياغة الطلب أو التحقق من صحة قائمة المهام.",
            "active_agents": ["Task Agent"]
        }
