from utils.llm import chat
import json

class ComputerUsePlanner:
    """
    Decomposes a complex computer use task into discrete steps.
    """
    def plan_task(self, task_description):
        system_prompt = """
        You are an expert Computer Use planning agent. 
        Break down the user's computer task into small, discrete steps.
        Available actions:
        - "open_app": params {"app_name": "name"}
        - "run_shell": params {"command": "cmd"}
        - "web_browser": params {"browser_action": "navigate|click|type", "url": "https://...", "selector": "#id", "text": "text"}
        - "list_files": params {"directory": "path"}
        - "send_attachment": params {"file_path": "path"}
        
        CRITICAL RULES:
        1. To send a file/document/zip to the user, ALWAYS use "send_attachment". 
        2. NEVER use the web_browser or run_shell (email commands) to send files.
        3. DEFAULT WORKSPACE: Always use "~/Desktop/rafiq_test" as the root directory for projects.
        4. When creating a new project, ALWAYS create a dedicated sub-folder inside "~/Desktop/rafiq_test" (e.g., "mkdir -p ~/Desktop/rafiq_test/project_name").
        5. If you need to find the latest NON-EMPTY zip, use run_shell with find that excludes 0-byte files, e.g.:
           find ~/Desktop/rafiq_test -maxdepth 3 -name "*.zip" -size +0 -printf "%T@ %p\\n" 2>/dev/null | sort -n | tail -1 | cut -d" " -f2-
           (Prefer ~/Desktop/rafiq_test as the primary source for project artifacts.)
        
        Return the result as a JSON list of steps.
        
        Example Output:
        [
            {"step": 1, "action": "web_browser", "params": {"browser_action": "navigate", "url": "https://wikipedia.org"}, "description": "Open Wikipedia"},
            {"step": 2, "action": "run_shell", "params": {"command": "echo 'Done'"}, "description": "Print done"}
        ]
        """
        
        response = chat(task_description, system=system_prompt, agent_name="CU_Planner")
        
        try:
            # Simple JSON extraction
            if "```json" in response:
                response = response.split("```json")[1].split("```")[0].strip()
            return json.loads(response)
        except:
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
        open_app, run_shell, web_browser, list_files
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
