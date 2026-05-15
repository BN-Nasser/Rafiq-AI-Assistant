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

    def generate_task_breakdown(self, user_input: str) -> List[Dict]:
        """
        Uses LLM to break down complex, multi-project requests into a deep hierarchy.
        Ensures high granularity so the user knows EXACTLY what will happen.
        """
        from utils.llm import chat
        prompt = f"""
        You are a Master Program Manager. The user has a complex request that may involve multiple large-scale projects.
        The user may provide input using a numbering convention (e.g., 1 Task, 1.1 Sub-task, 1.1.1 Detail).
        Respect their structure and expand it into a highly detailed, professional execution plan.
        
        Request: "{user_input}"
        
        Rules:
        - Identify if there are multiple distinct projects and group tasks accordingly.
        - For each task, provide a crystal-clear, actionable title.
        - Provide detailed subtasks (minimum 3 per main task) that explain exactly HOW Rafiq will execute it.
        - Ensure the output is strictly in ENGLISH.
        - Maintain a logical sequence (e.g., Setup -> Analysis -> Implementation -> Testing -> Reporting).
        
        Return ONLY a JSON array:
        [
          {{
            "title": "Project Phase/Task Title",
            "subtasks": [
                "Detailed step 1 (Explaining exactly what will be done)",
                "Detailed step 2 (Tools and methods used)",
                "Detailed step 3 (Expected outcome)"
            ]
          }}
        ]
        """
        try:
            response = chat(prompt, system="MASTER PROGRAM MANAGER. STRIFT ENGLISH ONLY. NEVER USE ARABIC. Output highly detailed JSON.", agent_name="DeepTaskPlanner")
            response = response.strip()
            match = re.search(r'\[.*\]', response, re.DOTALL)
            if match: response = match.group()
            return json.loads(response)
        except Exception as e:
            logger.error(f"Deep task breakdown error: {e}")
            return [{"title": "General Project Execution", "subtasks": ["Initial analysis", "Incremental implementation", "Final verification"]}]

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
