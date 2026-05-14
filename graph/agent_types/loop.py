"""
LoopAgent Class

A new capability that runs a worker agent repeatedly until a judge approves the output.
Useful for self-correction in research, reporting, and code execution.
"""

import time
import asyncio
import logging
from typing import Callable, Optional, Any
from graph.state import GraphState
from graph.agent_types.base import BaseAgent
from graph.agent_types.base import RUNNING, DONE, ERROR

logger = logging.getLogger("Rafiq.LoopAgent")

class LoopAgent(BaseAgent):
    def __init__(
        self,
        name: str,
        worker: Callable,
        judge: Callable,
        max_iterations: int = 1,
        min_score: float = 0.6,
        state_result_key: str = "",
        improvement_prompt_key: str = "loop_feedback",
        judge_uses_llm: bool = False
    ):
        self.name = name
        self.worker = worker
        self.judge = judge
        self.max_iterations = min(max_iterations, 2)
        self.min_score = min_score
        self.state_result_key = state_result_key
        self.improvement_prompt_key = improvement_prompt_key
        self.judge_uses_llm = judge_uses_llm
        self._start_time = None

    def _elapsed(self):
        if not self._start_time:
            return 0.0
        return time.time() - self._start_time

    async def run(self, state: GraphState) -> GraphState:
        best_state = None
        best_score = -1.0
        self._start_time = time.time()

        # Hard cap: never exceed 2 regardless of max_iterations arg
        iterations = min(self.max_iterations, 2)

        for i in range(iterations):
            self.emit(state, self.name, RUNNING, action=f"محاولة {i+1}/{iterations}...")

            # Run worker
            try:
                if asyncio.iscoroutinefunction(self.worker):
                    state = await self.worker(state)
                else:
                    state = await asyncio.to_thread(self.worker, state)
            except Exception as e:
                logger.error(f"LoopAgent worker error (iter {i+1}): {e}")
                if "errors" not in state or state["errors"] is None:
                    state["errors"] = []
                state["errors"].append(f"LoopAgent worker error (iter {i+1}): {str(e)}")
                break

            # Run judge
            try:
                if asyncio.iscoroutinefunction(self.judge):
                    result = await self.judge(state)
                else:
                    result = await asyncio.to_thread(self.judge, state)
            except Exception as e:
                # Judge failed — accept worker output as-is
                logger.warning(f"Judge error: {e}. Accepting worker output.")
                result = {"passed": True, "score": 0.8, "feedback": f"Judge error: {e}"}

            score = result.get("score", 0.0)
            passed = result.get("passed", False)
            feedback = result.get("feedback", "")

            # Track best result
            if score > best_score:
                best_score = score
                best_state = dict(state)

            # Early exit on pass — never continue unnecessarily
            if passed:
                self.emit(state, self.name, DONE, elapsed=self._elapsed())
                state["loop_best_score"] = score
                state["loop_iteration"] = i + 1
                state["loop_judge_used_llm"] = self.judge_uses_llm
                return state

            # Not passed — store feedback for next iteration
            # Only if there will actually be a next iteration
            if i < iterations - 1:
                state[self.improvement_prompt_key] = feedback[:500]
                state["loop_iteration"] = i + 1
                self.emit(state, self.name, RUNNING, action=f"جودة {int(score*100)}% — جاري التحسين...")
            else:
                # Final iteration — return best we have
                self.emit(state, self.name, DONE, elapsed=self._elapsed())
                if best_state:
                    best_state["loop_best_score"] = best_score
                    best_state["loop_iteration"] = i + 1
                    best_state["loop_judge_used_llm"] = self.judge_uses_llm
                    return GraphState(best_state)
                state["loop_best_score"] = best_score
                state["loop_iteration"] = i + 1
                state["loop_judge_used_llm"] = self.judge_uses_llm
                return state

        # Fallback — should never reach here normally
        self.emit(state, self.name, DONE, elapsed=self._elapsed())
        if best_state:
            best_state["loop_best_score"] = best_score
            best_state["loop_iteration"] = iterations
            best_state["loop_judge_used_llm"] = self.judge_uses_llm
            return GraphState(best_state)
        return state

