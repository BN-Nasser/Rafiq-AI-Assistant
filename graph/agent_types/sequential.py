"""
SequentialAgent Class

Replaces the static 'blocks' system with a controlled, sequential execution of agents.
Handles state propagation, conditional steps, and SSE event emission for each step.
"""

import time
import asyncio
import logging
from typing import List, Callable, Dict, Optional
from graph.state import GraphState
from graph.agent_types.base import BaseAgent
from graph.agent_types.base import RUNNING, DONE, ERROR

logger = logging.getLogger("Rafiq.SequentialAgent")

class SequentialAgent(BaseAgent):
    def __init__(
        self, 
        name: str, 
        steps: List[Callable], 
        step_names: List[str],
        conditional_steps: Optional[Dict[str, Callable]] = None
    ):
        self.name = name
        self.steps = steps
        self.step_names = step_names
        self.conditional_steps = conditional_steps or {}

    async def run(self, state: GraphState) -> GraphState:
        """
        Executes a fixed ordered list of sub-agents.
        """
        # Initialize pipeline tracking
        state["agent_type"] = "sequential"
        
        for i, step_fn in enumerate(self.steps):
            step_name = self.step_names[i]
            
            # 1. Check conditionals
            if step_name in self.conditional_steps:
                if not self.conditional_steps[step_name](state):
                    logger.info(f"Skipping step {step_name} due to false conditional.")
                    continue
            
            # 2. Emit start event
            start_time = time.time()
            action = f"Running {step_name.replace('_', ' ').title()}..."
            self.emit(state, step_name, RUNNING, action=action)
            
            try:
                # 3. Execute step
                # Sub-agents can be sync or async
                if asyncio.iscoroutinefunction(step_fn):
                    res = await step_fn(state)
                else:
                    res = await asyncio.to_thread(step_fn, state)
                
                # Merge result back into state
                if isinstance(res, dict):
                    state.update(res)
                
                # 4. Emit success event
                elapsed = time.time() - start_time
                self.emit(state, step_name, DONE, action="Step completed.", elapsed=elapsed)
                
            except Exception as e:
                # Never crash the whole pipeline
                elapsed = time.time() - start_time
                error_msg = str(e)
                logger.error(f"Error in step {step_name}: {error_msg}")
                self.emit(state, step_name, ERROR, action=f"Error: {error_msg}", elapsed=elapsed, error=error_msg)
                
                if "errors" not in state or state["errors"] is None:
                    state["errors"] = []
                state["errors"].append(f"[{step_name}] {error_msg}")
                
        return state
