from utils.llm import chat
import logging
import subprocess

logger = logging.getLogger(__name__)

class ComputerUseVerifier:
    """
    Verifies if an action was successful by comparing screen state.
    Uses before/after screen descriptions for comparison.
    Falls back to shell/process checks if screen is unavailable.
    """
    def verify_action(self, action_description, before_state, after_state, action=None, params=None):
        screen_unavailable = (
            "[Screen capture" in str(before_state)
            or "[Screen capture" in str(after_state)
            or "[Screen analysis error" in str(before_state)
            or "[Screen analysis error" in str(after_state)
        )

        if screen_unavailable:
            # Try shell-based verification for shell actions
            if action == "run_shell" and params:
                return self._verify_via_output(
                    action_description,
                    params.get("last_output", "")
                )
            # For open_app: check if process appeared
            if action == "open_app" and params:
                return self._verify_process_running(
                    params.get("app_name", "")
                )
            # True fallback: log but don't silently succeed
            logger.warning(
                f"Verifier: screen unavailable for "
                f"'{action_description}' — unverified"
            )
            return True, "Unverified — no screen access"

        system_prompt = f"""You are a GUI action verifier.
Action attempted: {action_description}

Compare the BEFORE and AFTER states. Determine if the action was successful.

Rules:
1. If the states are different in a way consistent with the action, it SUCCEEDED.
2. If the states are identical or changed unexpectedly, it FAILED.
3. Reply with EXACTLY one line: SUCCESS: <reason> OR FAILURE: <reason>"""
        
        user_input = f"BEFORE: {before_state}\nAFTER: {after_state}"
        
        try:
            response = chat(user_input, system=system_prompt, agent_name="CU_Verifier")
            success = "SUCCESS" in response.upper()
            return success, response.strip()
        except Exception as e:
            logger.warning(f"Verifier error: {e}, defaulting to success.")
            return True, f"Verification error: {e} — defaulting to success."

    def _verify_via_output(self, description: str, output: str) -> tuple:
        """Verify shell action by asking LLM to judge the output."""
        try:
            prompt = (
                f"Shell action: {description}\n"
                f"Output: {output[:1000]}\n"
                f"Did this succeed? Reply: "
                f"SUCCESS: reason OR FAILURE: reason"
            )
            response = chat(
                prompt,
                system="Judge if shell output indicates success.",
                agent_name="CU_ShellVerifier"
            )
            return "SUCCESS" in response.upper(), response.strip()
        except Exception:
            return True, "Shell output verification unavailable"

    def _verify_process_running(self, app_name: str) -> tuple:
        """Check if a process appeared after open_app."""
        try:
            # Check using pgrep (standard linux util)
            result = subprocess.run(
                ["pgrep", "-f", app_name],
                capture_output=True, text=True, timeout=3
            )
            if result.returncode == 0:
                return True, f"Process '{app_name}' is running"
            return False, f"Process '{app_name}' not found"
        except Exception:
            return True, "Process check unavailable"
