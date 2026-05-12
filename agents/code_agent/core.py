import logging
import os
import json
import re
from typing import List, Dict, Any, Optional

from .tools.sandbox_manager import SandboxManager
from .tools.code_writer import CodeWriter
from agents.services.task_runner.engine import TaskExecutionEngine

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

    def execute_code(self, sandbox_id: str, code: str, language: str) -> Dict[str, Any]:
        return self.sandbox.execute_in_sandbox(sandbox_id, code, language)

    def create_sandbox(self) -> str:
        return self.sandbox.create_sandbox()

    def cleanup_sandbox(self, sandbox_id: str):
        self.sandbox.cleanup_sandbox(sandbox_id)

    def generate_task_breakdown(self, user_input: str) -> List[Dict]:
        from utils.llm import chat
        prompt = f"""
        Break this programming request into clear executable steps:
        Request: {user_input}
        Return JSON only:
        [
          {{
            "title": "main task title",
            "subtasks": ["subtask 1", "subtask 2"]
          }}
        ]
        Rules: Max 5 main tasks, Max 4 subtasks each. Use Arabic if request is Arabic.
        """
        try:
            response = chat(prompt, system="Task breakdown expert. Return only JSON.", agent_name="TaskBreaker")
            response = response.strip()
            if "```" in response:
                match = re.search(r'\[.*\]', response, re.DOTALL)
                if match: response = match.group()
            return json.loads(response)
        except Exception as e:
            logger.error(f"Task breakdown error: {e}")
            return [{"title": user_input, "subtasks": []}]

    def format_plan_for_display(self, tasks: List[Dict]) -> str:
        text = ""
        for i, task in enumerate(tasks, 1):
            text += f"**{i}. {task['title']}**\n"
            for sub in task.get("subtasks", []):
                text += f"  - {sub}\n"
            text += "\n"
        return text.strip()

    def generate_task_md(self, title: str, tasks: List[Dict], channel: str) -> str:
        engine = TaskExecutionEngine()
        return engine.generate_md(title=title[:60], tasks=tasks, channel=channel)

    def approve_task(self, filepath: str):
        engine = TaskExecutionEngine()
        engine.approve(filepath)

    async def execute_task(self, filepath: str, on_step_done: Any) -> Dict[str, Any]:
        engine = TaskExecutionEngine()
        return await engine.execute(filepath, on_step_done)

    def find_task_file(self, task_id: str) -> Optional[str]:
        engine = TaskExecutionEngine()
        if os.path.exists(task_id): return task_id
        for f in os.listdir(engine.tasks_dir):
            if task_id in f: return os.path.join(engine.tasks_dir, f)
        return None

    def get_task_list(self) -> List[Dict]:
        engine = TaskExecutionEngine()
        files = [f for f in os.listdir(engine.tasks_dir) if f.endswith('.md')]
        tasks = []
        for f in sorted(files, reverse=True):
            tasks.append(engine.parse_md(os.path.join(engine.tasks_dir, f)))
        return tasks
