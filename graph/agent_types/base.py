import time
from abc import ABC, abstractmethod
from typing import Optional
from graph.state import GraphState

ROUTER = "router"
SCOUT = "scout"
MEMORY = "memory"
REPORT = "report"
FILE_INTEL = "file_intel"
BRIEFING = "briefing"
CODE = "code"
MEETING = "meeting"
TASK_AGGREGATOR = "task_aggregator"

RUNNING = "running"
DONE = "done"
ERROR = "error"
SKIPPED = "skipped"


def build_agent_event(agent: str, status: str, action: str, elapsed: float = 0, error: Optional[str] = None) -> dict:
    return {
        "type": "agent_event",
        "step": agent,
        "node": agent, # Added for frontend compatibility
        "status": status,
        "current_action": action, # Renamed to match app.js
        "elapsed": round(elapsed, 2),
        "error": error,
        "ts": time.time(),
    }


class BaseAgent(ABC):
    name: str

    @abstractmethod
    async def run(self, state: GraphState) -> GraphState:
        pass

    def emit(self, state: GraphState, step: str, status: str, action: str = "", elapsed: float = 0.0, error: Optional[str] = None):
        event = build_agent_event(step, status, action, elapsed, error)
        if not state.get("pipeline_log"):
            state["pipeline_log"] = []
        state["pipeline_log"].append(event)
        state["current_node"] = step
        state["current_action"] = action
        
        # Real-time SSE broadcast
        emitter = state.get("emitter")
        if emitter and callable(emitter):
            emitter(event)
