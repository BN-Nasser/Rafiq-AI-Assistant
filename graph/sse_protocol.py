import time
import json
from typing import Dict, Any, Optional
from contextlib import contextmanager

# Agents
ROUTER = "router"
SCOUT = "scout"
MEMORY = "memory"
REPORT = "report"
FILE_INTEL = "file_intel"
BRIEFING = "briefing"
CODE = "code"
MEETING = "meeting"
TASK_AGGREGATOR = "task_aggregator"

# Statuses
RUNNING = "running"
DONE = "done"
ERROR = "error"
SKIPPED = "skipped"

def build_agent_event(agent: str, status: str, action: str, elapsed: float = 0, error: Optional[str] = None) -> Dict[str, Any]:
    """
    Builds a unified agent event dictionary for SSE.
    """
    return {
        "type": "agent_event",
        "step": agent,
        "status": status,
        "action": action,
        "elapsed": round(elapsed, 2),
        "error": error,
        "ts": time.time()
    }

class AgentEventEmitter:
    """
    Context manager to handle agent event emission automatically.
    """
    def __init__(self, agent_name: str, state: Dict[str, Any], initial_action: str = "Starting..."):
        self.agent_name = agent_name
        self.state = state
        self.start_time = time.time()
        self.initial_action = initial_action

    def __enter__(self):
        self._emit(RUNNING, self.initial_action)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        elapsed = time.time() - self.start_time
        if exc_type:
            error_msg = str(exc_val)
            self._emit(ERROR, f"Error: {error_msg}", elapsed, error_msg)
        else:
            self._emit(DONE, "Completed successfully", elapsed)

    def update(self, action: str):
        """Send a descriptive update event."""
        elapsed = time.time() - self.start_time
        self._emit(RUNNING, action, elapsed)

    def _emit(self, status: str, action: str, elapsed: float = 0, error: Optional[str] = None):
        event = build_agent_event(self.agent_name, status, action, elapsed, error)
        
        # Initialize pipeline_log if not present
        if "pipeline_log" not in self.state or self.state["pipeline_log"] is None:
            self.state["pipeline_log"] = []
            
        self.state["pipeline_log"].append(event)
        
        # Update current node and action for legacy compatibility if needed
        self.state["current_node"] = self.agent_name
        self.state["current_action"] = action
