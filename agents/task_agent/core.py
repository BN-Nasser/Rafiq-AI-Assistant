import logging
import os
import json
import re
from typing import List, Dict, Any, Optional
from agents.services.task_runner.engine import TaskExecutionEngine

logger = logging.getLogger(__name__)

class TaskCore:
    def __init__(self):
        self.engine = TaskExecutionEngine()

    def _parse_raw_task_input(self, user_input: str) -> List[Dict[str, Any]]:
        """Parse user task text without rewriting it.

        Supports numbered hierarchies like 1, 1.1, 1.1.1 and preserves the
        original task titles as written by the user.
        """
        text = (user_input or "").strip()
        if not text:
            return []

        structured_lines = []
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line:
                continue

            line = re.sub(r'^[\-\*•]\s+', '', line)
            match = re.match(r'^(\d+(?:\.\d+)*)(?:[\)\.\-:\s]+)(.+)$', line)
            if match:
                structured_lines.append((match.group(1), match.group(2).strip()))

        if not structured_lines:
            return [{"title": text, "subtasks": []}]

        tasks: List[Dict[str, Any]] = []
        stack: List[tuple[int, Dict[str, Any]]] = []

        for number, title in structured_lines:
            level = len(number.split('.'))
            node = {"title": title, "subtasks": []}

            if level == 1:
                tasks.append(node)
                stack = [(level, node)]
                continue

            while stack and stack[-1][0] >= level:
                stack.pop()

            if stack:
                stack[-1][1].setdefault("subtasks", []).append(node)
            else:
                tasks.append(node)

            stack.append((level, node))

        return tasks or [{"title": text, "subtasks": []}]

    def generate_task_breakdown(self, user_input: str) -> List[Dict]:
        """
        Parse the user's task text as-is into a task hierarchy.

        This intentionally avoids LLM rewriting so the plan keeps the exact
        task wording provided by the user.
        """
        try:
            parsed = self._parse_raw_task_input(user_input)
            return parsed or [{"title": (user_input or "").strip() or "Untitled Task", "subtasks": []}]
        except Exception as e:
            logger.error(f"Task parsing error: {e}")
            cleaned = (user_input or "").strip() or "Untitled Task"
            return [{"title": cleaned, "subtasks": []}]

    def apply_text_edit_to_plan(self, filepath: str, edit_request: str) -> str:
        """
        Applies a natural language edit to an existing MD task plan.
        """
        from utils.llm import chat
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()

        prompt = f"""
        You are a Senior Strategic Planner. The user wants to modify an existing multi-project execution plan.
        Rewrite the plan professionally, ensuring all changes are integrated seamlessly and the logic remains sound.
        
        Rules:
        - Maintain the Markdown structure (Headers, Task IDs).
        - Use English ONLY.
        - EXPLAIN the subtasks in detail so the user knows exactly what Rafiq will do.
        - Ensure sequential consistency between projects.
        - Return ONLY the updated Markdown content.
        
        Current Plan:
        {content}
        
        User Request for Changes: "{edit_request}"
        
        Updated Professional Markdown Plan:
        """
        try:
            updated_content = chat(prompt, system="Expert Task Planner. STRICT ENGLISH ONLY. NEVER USE ARABIC.", agent_name="PlanEditor")
            updated_content = re.sub(r'^```markdown\n', '', updated_content)
            updated_content = re.sub(r'\n```$', '', updated_content)
            
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(updated_content)
            return updated_content
        except Exception as e:
            logger.error(f"Failed to edit plan: {e}")
            return content

    def generate_task_md(self, title: str, tasks: List[Dict], channel: str) -> str:
        return self.engine.generate_md(title=title[:60], tasks=tasks, channel=channel)

    def approve_task(self, filepath: str):
        self.engine.approve(filepath)

    async def execute_task(self, filepath: str, on_step_done: Any) -> Dict[str, Any]:
        return await self.engine.execute(filepath, on_step_done)

    def find_task_file(self, task_id: str) -> Optional[str]:
        if os.path.exists(task_id): return task_id
        for f in os.listdir(self.engine.tasks_dir):
            if task_id in f: return os.path.join(self.engine.tasks_dir, f)
        return None

    def get_task_list(self) -> List[Dict]:
        files = [f for f in os.listdir(self.engine.tasks_dir) if f.endswith('.md')]
        tasks = []
        for f in sorted(files, reverse=True):
            tasks.append(self.engine.parse_md(os.path.join(self.engine.tasks_dir, f)))
        return tasks
