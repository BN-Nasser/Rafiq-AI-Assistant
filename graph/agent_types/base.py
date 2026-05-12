"""
BaseAgent Abstract Class

This file defines the foundation for the 3-tier agent architecture in Rafiq.
All orchestration agents (Sequential, Loop, Orchestrator) inherit from this class.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
import time
from graph.state import GraphState
from graph.sse_protocol import build_agent_event, RUNNING, DONE, ERROR

class BaseAgent(ABC):
    name: str

    @abstractmethod
    async def run(self, state: GraphState) -> GraphState:
        """
        Main execution logic for the agent.
        """
        pass

    def emit(self, state: GraphState, step: str, status: str, action: str = "", elapsed: float = 0.0, error: Optional[str] = None):
        """
        Publishes an SSE-compatible event to the state's pipeline log.
        Matches the format expected by the Rafiq UI.
        """
        event = build_agent_event(step, status, action, elapsed, error)
        
        if "pipeline_log" not in state or state["pipeline_log"] is None:
            state["pipeline_log"] = []
            
        state["pipeline_log"].append(event)
        
        # Keep track of current node and action for live UI updates
        state["current_node"] = step
        state["current_action"] = action
