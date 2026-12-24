import logging
import os
import re
import base64
import asyncio
from pathlib import Path
from typing import List, Dict, Any, Optional

from .tools.planner import ComputerUsePlanner
from .tools.verifier import ComputerUseVerifier
from .tools import screen, mouse_keyboard, app_launcher, shell, file_manager, browser

logger = logging.getLogger(__name__)

class ComputerUseCore:
    """
    Pure business logic for Computer Use Agent.
    Handles task planning, execution loop, verification, and fast-path shell queries.
    """

    def __init__(self):
        self.planner = ComputerUsePlanner()
        self.verifier = ComputerUseVerifier()

    async def triage_task(self, user_input: str) -> str:
        """Uses LLM to decide if task is SIMPLE or COMPLEX."""
        from utils.llm import chat
        prompt = f"""Analyze the following user task for a computer use agent:
Task: "{user_input}"

Decide if this task is:
1. SIMPLE: Can be done in a single shell command or a direct system query (e.g., checking RAM, CPU, disk, system info, searching for a file, listing directory).
2. COMPLEX: Requires multiple steps, GUI interaction (mouse/keyboard), browser navigation, app installation, or complex planning.

Respond with EXACTLY one word: SIMPLE or COMPLEX."""
        
        response = chat(prompt, system="Task Triager", agent_name="CU_Triager").strip().upper()
        return "SIMPLE" if "SIMPLE" in response else "COMPLEX"

    async def execute_task_loop(self, user_input: str, on_step_callback: Any = None) -> List[Dict[str, Any]]:
        """Main loop: Dynamic Plan -> Execute -> Observe -> Continue."""
        from utils.loop_detector import ToolLoopDetector
        task_context = f"Initial Task: {user_input}\n"
        results = []
        loop_detector = ToolLoopDetector(warning_threshold=3, critical_threshold=5)
        
        # Start with initial plan
        plan = self.planner.plan_task(user_input)
        
        for i in range(7): # Max 7 steps
            if i >= len(plan):
                break

            step = plan[i]
            # Safety stop on repeated failures
            failures = sum(1 for r in results if not r.get("verified"))
            if failures >= 3:
                results.append({"step": "ABORTED", "description": "Too many failures", "verified": False})
                break

            action = step.get("action")
            params = step.get("params", {})
            description = step.get("description", "")
            
            # DYNAMIC RE-PLANNING: Instead of keywords, we ask the LLM to refine the step 
            # based on the real-time context gathered so far.
            from utils.llm import chat
            refine_prompt = (
                f"Context so far:\n{task_context}\n\n"
                f"Next planned step: {description}\n"
                f"Original Params: {params}\n\n"
                "Refine the parameters for this step based on the gathered context. "
                "Ensure any placeholders or instructions are replaced with the actual values or data found in the context. "
                "Return the refined JSON parameters ONLY."
            )
            refined_str = chat(refine_prompt, system="Task Refiner", agent_name="CU_Refiner").strip("` ").strip()
            try:
                import json
                new_params = json.loads(refined_str)
                if isinstance(new_params, dict):
                    params = new_params
            except Exception:
                pass # Use original if refinement fails

            if on_step_callback:
                on_step_callback(i+1, description, "running")

            # 1. Execute
            res = await self.execute_tool(action, params)
            
            # 2. Loop Detection — check for no-progress patterns
            loop_detector.record(action, params, str(res)[:500])
            check = loop_detector.check()
            if check.stuck:
                logger.warning(f"[ComputerUse] {check.message}")
                results.append({"step": "LOOP_DETECTED", "description": check.message, "verified": False})
                break
            
            # 3. Update Context with result
            task_context += f"\nStep {i+1} ({description}) Result:\n{str(res)[:1000]}\n"
            
            # 4. Verify
            success = self._step_ok(res)
            
            step_res = {
                "step": i + 1,
                "description": description,
                "result": res,
                "verified": success,
                "context_updated": True
            }
            
            results.append(step_res)
            if on_step_callback:
                on_step_callback(i+1, description, "done" if success else "failed")
                
        # Final Attachment Capture: If any step produced an attachment, bubble it up.
        final_attachment = None
        for r in results:
            res_val = r.get("result")
            # 1. Check if result is a dict with attachment
            if isinstance(res_val, dict) and res_val.get("attachment"):
                cand = res_val.get("attachment")
                if isinstance(cand, str) and os.path.isfile(cand):
                    if os.path.getsize(cand) > 0:
                        final_attachment = cand
                        logging.info(f"ATTACHMENT DETECTED: {final_attachment}")
                        break
                    logging.warning(f"Skipping zero-byte attachment from tool result: {cand}")
            # 2. Check if result is a string containing a path to a supported file
            elif isinstance(res_val, str):
                import re
                # Improved regex to support spaces in paths
                m = re.search(r"(/[^\n]+\.(png|jpg|jpeg|webp|gif|zip|pdf|docx|txt|py))", res_val)
                if m:
                    path = m.group(1).strip()
                    if os.path.isfile(path):
                        if os.path.getsize(path) > 0:
                            final_attachment = path
                            logging.info(f"ATTACHMENT DETECTED: {final_attachment}")
                            break
                        logging.warning(f"Skipping zero-byte path in shell output: {path}")

        return {"steps": results, "attachment": final_attachment}

    async def run_shell_only(self, user_input: str) -> Dict[str, Any]:
        """Fast-path for system queries via LLM-generated shell commands."""
        from utils.llm import chat
        
        prompt = f"Generate a safe, read-only shell command for: {user_input}. Return ONLY the command."
        cmd = chat(prompt, system="Shell generator", agent_name="ShellHelper").strip("` ").strip()

        # Execute
        output = shell.run_shell(cmd)
        
        # Format English Response
        reply = f"Command executed: `{cmd}`\nResult: {str(output)[:500]}"
        
        # Attachment logic (simplified)
        attachment = None
        file_match = re.search(r"(/[^\n]+\.(png|jpg|jpeg|webp|gif|zip|pdf|docx|txt|py))", output)
        if file_match:
            path = file_match.group(1).strip()
            if os.path.isfile(path) and os.path.getsize(path) > 0:
                attachment = path

        return {
            "chat_reply": reply,
            "attachment": attachment,
            "output": output
        }

    @staticmethod
    def _step_ok(res) -> bool:
        """Did this step actually work?

        Structured results are read from their own fields, so {"success": False}
        or {"error": ...} is not counted as progress. Plain strings fall back to
        looking for an explicit failure marker instead of a substring of "Error".
        """
        if isinstance(res, dict):
            if res.get("error"):
                return False
            for key in ("success", "ok"):
                if key in res:
                    return bool(res[key])
            status = res.get("status")
            if isinstance(status, str) and status.lower() in ("error", "failed", "failure"):
                return False
            return True

        lowered = str(res or "").strip().lower()
        if not lowered:
            return False
        for marker in ("error:", "error -", "failed", "unknown action", "not found", "traceback"):
            if marker in lowered:
                return False
        return True

    async def execute_tool(self, action: str, params: Dict[str, Any]):
        """Dispatcher for low-level OS tools."""
        try:
            if action == "open_app":
                return await asyncio.to_thread(app_launcher.open_app, params.get("app_name"))
            elif action == "click":
                return await asyncio.to_thread(mouse_keyboard.click, params.get("x"), params.get("y"))
            elif action == "type_text":
                return await asyncio.to_thread(mouse_keyboard.type_text, params.get("text"))
            elif action == "run_shell":
                return await asyncio.to_thread(shell.run_shell, params.get("command"), sandbox=params.get("sandbox", False))
            elif action == "list_files":
                return await asyncio.to_thread(file_manager.list_files, params.get("directory", "."))
            elif action == "take_screenshot":
                path = params.get("save_path", "/tmp/screenshot.png")
                await asyncio.to_thread(screen.take_screenshot, path)
                return f"Screenshot successfully saved to {path}"
            elif action == "web_browser":
                return await asyncio.to_thread(
                    browser.run_browser,
                    action=params.get("browser_action", "navigate"),
                    url=params.get("url"),
                    selector=params.get("selector"),
                    text=params.get("text")
                )
            elif action == "send_attachment":
                return await self.send_last_attachment(params.get("file_path", ""))
            return f"Error: unknown action '{action}'"
        except Exception as e:
            # This text goes into the step results and can reach the reply, so
            # it names the failure instead of repeating the tool's own words.
            logger.warning(
                "[ComputerUse] tool step failed (%s)", type(e).__name__
            )
            return f"Error: {type(e).__name__}"

    async def send_last_attachment(self, memory_context: str) -> Dict[str, Any]:
        # Support spaces and newlines in paths
        m = re.search(r"(/(?:home|media|mnt)/[^\n]+\.(png|jpg|jpeg|webp|gif|zip|pdf|docx|txt|py))", memory_context)
        path = m.group(1).strip() if m else None
        if path and os.path.exists(path):
            return {
                "chat_reply": f"Located file on disk: {path}",
                "attachment": path,
            }
        return {"chat_reply": "No recent attachment found."}
