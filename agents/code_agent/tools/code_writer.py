from utils.llm import chat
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
            "javascript": ["javascript", "js", "node", "npm", "react", "typescript", ".js", ".ts"],
            "bash": ["bash", "shell", "script", "terminal", "linux", "command", "chmod", "grep", "awk", "sed", ".sh"],
            "sql": ["sql", "query", "database", "select", "insert", "update", "delete", "join", ".sql"],
            "rust": ["rust", "cargo", ".rs"],
            "go": ["golang", "go build", ".go"]
        }

        for lang, keywords in patterns.items():
            for kw in keywords:
                if kw.startswith("."):
                    # File extensions match as substrings (e.g. "main.py").
                    if kw in ui_lower:
                        return lang
                elif re.search(rf"(?<![\w]){re.escape(kw)}(?![\w])", ui_lower):
                    # Word keywords match on boundaries only, so "ts" inside
                    # "tests" or "js" inside "adjusts" can't pick a wrong language.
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
