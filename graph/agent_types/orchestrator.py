"""
LLMOrchestrator Class

A dynamic agent that uses an LLM to decide which agents to call as tools.
Replaces the static router for complex, ambiguous, or multi-intent requests.
"""

import time
import asyncio
import logging
import json
from typing import Dict, List, Any, Callable, Optional
from graph.state import GraphState
from graph.agent_types.base import BaseAgent
from graph.agent_types.base import RUNNING, DONE, ERROR
from utils.model_router import ModelRouter

logger = logging.getLogger("Rafiq.LLMOrchestrator")

class LLMOrchestrator(BaseAgent):
    def __init__(
        self,
        name: str,
        available_agents: Dict[str, Callable],
        model_router: ModelRouter,
        max_steps: int = 5,
        system_prompt: Optional[str] = None
    ):
        self.name = name
        self.available_agents = available_agents
        self.model_router = model_router
        self.max_steps = max_steps
        from agents.memory_agent.tools.user_profile import UserProfile
        user_profile_text = UserProfile().to_prompt_string()
        base_prompt = system_prompt or (
            "You are the Rafiq Orchestrator. Your goal is to solve the user's request "
            "by calling specialized agents as tools. Plan your steps carefully."
        )
        self.system_prompt = f"{user_profile_text}\n\n{base_prompt}" if user_profile_text else base_prompt

    async def run(self, state: GraphState) -> GraphState:
        """
        Dynamic tool-calling loop using an LLM.
        """
        state["agent_type"] = "orchestrator"
        state["orchestrator_steps"] = []
        
        user_input = state.get("user_input", "")
        llm = self.model_router.get_llm_for_task("dynamic_planner")
        
        # 1. Build tool descriptions
        tools = []
        for agent_name, _ in self.available_agents.items():
            # In a real scenario, we'd have a registry with descriptions.
            # For now, we use a simple mapping or docstrings.
            tools.append({
                "type": "function",
                "function": {
                    "name": agent_name,
                    "description": f"Specialized agent for {agent_name.replace('_', ' ')} tasks.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "reason": {"type": "string", "description": "Why are you calling this agent?"}
                        },
                        "required": ["reason"]
                    }
                }
            })

        messages = [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": f"User Request: {user_input}\n\nCurrent context: {state.get('memory_context', '')}"}
        ]

        for step in range(1, self.max_steps + 1):
            start_time = time.time()
            self.emit(state, self.name, RUNNING, action=f"Planning step {step}...")
            
            try:
                # 2. Call LLM to decide next action
                # We assume the LLM wrapper supports tool calling if configured
                response = await asyncio.to_thread(llm.invoke, messages, tools=tools)
                
                # Handle response (Check for tool calls)
                # This depends on the specific LLM wrapper's output format
                # Assuming standard LangChain/OpenAI format for tool_calls
                tool_calls = getattr(response, "tool_calls", [])
                
                if not tool_calls:
                    # Final answer reached
                    state["chat_reply"] = response.content
                    self.emit(state, self.name, DONE, action="Task complete.", elapsed=time.time() - start_time)
                    break
                
                # 3. Execute tool calls
                for tool_call in tool_calls:
                    agent_name = tool_call["name"]
                    args = tool_call["args"]
                    reason = args.get("reason", "No reason provided.")
                    
                    state["orchestrator_reasoning"] = reason
                    self.emit(state, agent_name, RUNNING, action=f"Orchestrator choice: {reason}")
                    
                    if agent_name in self.available_agents:
                        agent_fn = self.available_agents[agent_name]
                        
                        # Execute Agent
                        if asyncio.iscoroutinefunction(agent_fn):
                            res = await agent_fn(state)
                        else:
                            res = await asyncio.to_thread(agent_fn, state)
                        
                        if isinstance(res, dict):
                            state.update(res)
                        
                        # Record step
                        state["orchestrator_steps"].append({
                            "step": step,
                            "agent": agent_name,
                            "reason": reason,
                            "status": "success"
                        })
                        
                        # Feed result back to LLM context
                        # Simple summary of state change
                        messages.append(response)
                        messages.append({
                            "role": "tool",
                            "tool_call_id": tool_call["id"],
                            "content": f"Agent {agent_name} finished. Result summary: {str(res)[:200]}..."
                        })
                    else:
                        state["orchestrator_steps"].append({
                            "step": step,
                            "agent": agent_name,
                            "reason": reason,
                            "status": "error",
                            "error": "Agent not found"
                        })
                        messages.append({
                            "role": "tool",
                            "tool_call_id": tool_call["id"],
                            "content": f"Error: Agent '{agent_name}' is not available."
                        })

            except Exception as e:
                elapsed = time.time() - start_time
                error_msg = str(e)
                logger.error(f"Error in orchestrator step {step}: {error_msg}")
                self.emit(state, self.name, ERROR, action=f"Error: {error_msg}", elapsed=elapsed, error=error_msg)
                break
        
        if step == self.max_steps and not state.get("chat_reply"):
            logger.warning("Orchestrator reached max steps without final answer.")
            state["chat_reply"] = "I've processed the request as far as I could within the step limit."

        return state
