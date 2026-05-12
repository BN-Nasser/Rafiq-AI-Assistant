# agents/task_aggregator/agent.py — SHIM
# Logic moved to agents/tools/tasks/aggregator.py

from agents.tools.tasks.aggregator import TaskAggregator

class TaskAggregatorAgent:
    """Shim for backward compatibility."""

    async def run(self, state):
        import json
        config = {}
        try:
            with open("config/config.json") as f:
                config = json.load(f)
        except Exception:
            pass

        aggregator = TaskAggregator()
        tasks = aggregator.fetch_all(config)
        state["briefing_tasks_structured"] = tasks
        return state

async def run(state):
    return await TaskAggregatorAgent().run(state)
