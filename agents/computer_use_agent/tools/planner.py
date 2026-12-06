from utils.llm import chat
import json

class ComputerUsePlanner:
    """
    Decomposes a complex computer use task into discrete steps.
    """
    def plan_task(self, task_description):
        system_prompt = """You are an expert Computer Use planning agent.
Break down the user's computer task into small, discrete steps.
Available actions:
- "open_app": params {"app_name": "name"}
- "run_shell": params {"command": "cmd"}
- "web_browser": params {"browser_action": "navigate|click|type", "url": "...", "selector": "...", "text": "..."}
- "list_files": params {"directory": "path"}
- "take_screenshot": params {"save_path": "absolute_path"} (Takes a screenshot of the computer screen)
- "send_attachment": params {"file_path": "absolute_path"}

CRITICAL RULES:
1. To send files to the user, ALWAYS use "send_attachment" with ABSOLUTE path.
2. DEFAULT WORKSPACE: ~/Desktop/rafiq_test. Always create a sub-folder for each project.

PROJECT BUILDING RULES (VERY IMPORTANT):
3. When asked to BUILD/CREATE a project, create EVERY module file with REAL working code.
   Use a separate "run_shell" step with heredoc for EACH file:
   cat << 'PYEOF' > ~/Desktop/rafiq_test/project/module.py
   ... full python code ...
   PYEOF
4. Each file MUST have complete classes, functions, and logic — NOT stubs or placeholders.
5. NEVER leave folders empty. Every folder must have at least one .py file.
6. After ALL files are created, ZIP with absolute path:
   cd ~/Desktop/rafiq_test/project && zip -r ~/Desktop/rafiq_test/project.zip .
7. After ZIP, deliver via: {"action": "send_attachment", "params": {"file_path": "/home/mo/Desktop/rafiq_test/project.zip"}}

Return ONLY a JSON list of steps.

Example:
[
  {"step": 1, "action": "run_shell", "params": {"command": "mkdir -p ~/Desktop/rafiq_test/myapp"}, "description": "Create project dir"},
  {"step": 2, "action": "run_shell", "params": {"command": "cat << 'PYEOF' > ~/Desktop/rafiq_test/myapp/database.py\\nimport sqlite3\\nclass DB:\\n    def __init__(self):\\n        self.conn = sqlite3.connect('app.db')\\nPYEOF"}, "description": "Create database module"},
  {"step": 3, "action": "run_shell", "params": {"command": "cat << 'PYEOF' > ~/Desktop/rafiq_test/myapp/main.py\\nfrom database import DB\\ndef main():\\n    db = DB()\\n    print('Ready')\\nPYEOF"}, "description": "Create main module"},
  {"step": 4, "action": "run_shell", "params": {"command": "cd ~/Desktop/rafiq_test/myapp && zip -r ~/Desktop/rafiq_test/myapp.zip ."}, "description": "ZIP project"},
  {"step": 5, "action": "send_attachment", "params": {"file_path": "/home/mo/Desktop/rafiq_test/myapp.zip"}, "description": "Send ZIP to user"}
]
"""
        
        response = chat(task_description, system=system_prompt, agent_name="CU_Planner")
        
        try:
            # Simple JSON extraction
            if "```json" in response:
                response = response.split("```json")[1].split("```")[0].strip()
            return json.loads(response)
        except Exception:
            return [{"step": 1, "action": "unknown", "description": task_description}]

    def replan_step(self, description: str,
                  failure_reason: str,
                  original_params: dict) -> dict | None:
        """
        Given a failed step description and the reason it failed,
        suggest ONE alternative action to achieve the same goal.
        Returns a single step dict or None if no alternative.
        """
        system_prompt = """
      You are a Computer Use recovery planner.
      A step failed. Suggest ONE alternative action.
      Available actions:
        open_app, run_shell, web_browser, list_files, take_screenshot, send_attachment
      Return a single JSON step dict or null if no alternative.
      Example: {"action": "run_shell",
                "params": {"command": "xdg-open /path"},
                "description": "Open file with default app"}
      Return ONLY the JSON dict or the word null.
      """
        prompt = (
            f"Failed step: {description}\n"
            f"Reason: {failure_reason}\n"
            f"Original params: {original_params}\n"
            f"Suggest an alternative approach."
        )
        try:
            from utils.llm import chat
            import json
            import re
            response = chat(
                prompt,
                system=system_prompt,
                agent_name="CU_Replanner"
            )
            response = response.strip()
            if response.lower() == "null":
                return None
            
            # Extract JSON if LLM used fences
            if "{" in response:
                match = re.search(r'\{.*?\}', response, re.DOTALL)
                if match:
                    response = match.group()
            
            return json.loads(response)
        except Exception:
            return None
