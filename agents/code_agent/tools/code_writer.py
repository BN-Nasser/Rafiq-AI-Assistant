from utils.llm import chat
import json
import re
import logging

logger = logging.getLogger(__name__)

class CodeWriter:
    """
    Writes and repairs code based on tasks and error feedback.
    """
    def detect_language(self, user_input: str) -> str:
        """
        Detect programming language from user input.
        Check for these keywords (case insensitive).
        """
        ui_lower = user_input.lower()
        
        patterns = {
            "python": ["python", "pandas", "numpy", "flask", "django", "matplotlib", "pip", ".py"],
            "javascript": ["javascript", "js", "node", "npm", "react", "typescript", "ts", ".js", ".ts"],
            "bash": ["bash", "shell", "script", "terminal", "linux", "command", "chmod", "grep", "awk", "sed", ".sh"],
            "sql": ["sql", "query", "database", "select", "insert", "update", "delete", "join", ".sql"],
            "rust": ["rust", "cargo", ".rs"],
            "go": ["golang", "go build", ".go"]
        }
        
        for lang, keywords in patterns.items():
            if any(kw in ui_lower for kw in keywords):
                return lang
        
        return "python"

    def write_code(self, task, language="python", previous_code=None, error=None):
        system_prompt = f"""
  You are an expert {language} developer inside Rafiq AI.
  Task: write clean, efficient, well-commented {language} code.

  Rules:
  - Return ONLY the raw code block, no explanations
  - No markdown fences in your response
  - Add a brief comment at the top explaining what the code does
  - Handle exceptions where appropriate
  - Keep code concise — no unnecessary boilerplate
  {"- Fix this specific error: " + error if error else ""}
  {"- Previous code that failed:" + (previous_code if previous_code else "")}
  """
            
        # If we have previous code/error, we should include it in the user message or system prompt
        # The prompt above already includes it in the system prompt.
        response = chat(task, system=system_prompt, agent_name="CodeWriter")
        
        # Extra safety: Extract code if LLM used fences anyway
        if "```" in response:
            code_blocks = re.findall(r'```(?:\w+)?\n(.*?)\n```', response, re.DOTALL)
            if code_blocks:
                return code_blocks[0]
        
        return response.strip()

    def enrich_coding_task(self, task: dict) -> dict:
        """
        Takes a unified task dict.
        If the task title contains coding keywords, uses LLM
        to break it into programming subtasks.
        Returns the same task dict with subtasks populated.
        Never raises — returns task unchanged on any failure.
        """
        CODING_KEYWORDS = [
            "code", "fix", "bug", "implement", "develop",
            "build", "refactor", "test", "deploy", "api",
            "function", "class", "script", "feature"
        ]

        title = task.get("title", "").lower()
        if not any(kw in title for kw in CODING_KEYWORDS):
            return task

        try:
            prompt = f"""
          Break this programming task into clear subtasks:
          Task: {task.get("title")}

          Return a JSON list of strings only. Max 6 subtasks.
          Example: ["Set up project structure",
                    "Write main function", "Add error handling"]
          Return ONLY the JSON list, nothing else.
          """
            response = chat(
                prompt,
                system="You are a senior developer. Return only JSON.",
                agent_name="CodeEnricher"
            )
            response = response.strip()
            
            # Simple JSON extraction
            if "[" in response:
                match = re.search(r'\[.*?\]', response, re.DOTALL)
                if match:
                    response = match.group()
            
            subtasks = json.loads(response)
            if isinstance(subtasks, list):
                task["subtasks"] = [str(s) for s in subtasks[:6]]
                task["agent_insight"] = "Task analyzed by Code Agent"
        except Exception as e:
            logger.warning(f"enrich_coding_task failed: {e}")
            
        return task
