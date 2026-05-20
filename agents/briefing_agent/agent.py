import time
import logging
from typing import Dict, Any
from graph.state import GraphState
from graph.agent_types.base import build_agent_event, RUNNING, DONE
from agents.briefing_agent.core import BriefingCore

logger = logging.getLogger("Rafiq.BriefingAgent")

class BriefingAgent:
    """
    Parent orchestrator for the daily briefing (LangGraph wrapper).
    """

    def __init__(self):
        self.core = BriefingCore()
        self.start_time = time.time()

    def _elapsed(self) -> float:
        return round(time.time() - self.start_time, 2)

    def _emit(self, state: GraphState, step: str, status: str, action: str = "", elapsed: float = 0.0):
        """Publishes an SSE event and updates state logs."""
        event = build_agent_event(step, status, action, elapsed)
        
        if "pipeline_log" not in state or state["pipeline_log"] is None:
            state["pipeline_log"] = []
        state["pipeline_log"].append(event)
        
        state["current_node"] = step
        state["current_action"] = action

    async def run(self, state: GraphState) -> GraphState:
        self.start_time = time.time()
        self._emit(state, "briefing", RUNNING, "Starting daily briefing...")

        # Step 1: Tasks
        self._emit(state, "task_aggregator", RUNNING, "Fetching tasks from Notion and Calendar...")
        state = await self.core.run_task_aggregator(state)
        self._emit(state, "task_aggregator", DONE, elapsed=self._elapsed())

        # Step 2: Email
        self._emit(state, "email", RUNNING, "Fetching important emails...")
        state = await self.core.run_email(state)
        self._emit(state, "email", DONE, elapsed=self._elapsed())

        # Step 3: Scout
        self._emit(state, "scout", RUNNING, "Scouting important news...")
        state = await self.core.run_scout(state)
        self._emit(state, "scout", DONE, elapsed=self._elapsed())

        # Step 4: Assemble briefing content
        self._emit(state, "briefing", RUNNING, "Assembling briefing summary...")
        state = self.core.assemble(state)

        # Step 5: Report (optional)
        if self.core.should_generate_report(state):
            self._emit(state, "report", RUNNING, "Generating briefing report...")
            state = await self.core.run_report(state)
            self._emit(state, "report", DONE, elapsed=self._elapsed())

        self._emit(state, "briefing", DONE, elapsed=self._elapsed())
        return state

async def run(state: GraphState) -> GraphState:
    """Entry point for the daily briefing intent."""
    try:
        agent = BriefingAgent()
        return await agent.run(state)
    except Exception as e:
        from utils.llm import log
        log("BriefingAgent", f"Crash protected: {str(e)}", "ERROR")
        state["chat_reply"] = "عذراً، حدث خطأ أثناء تحضير الموجز اليومي. سأحاول جلب ما استطعت الوصول إليه."
        state["current_step"] = "briefing_done"
        return state
