import logging
import json
import time
from graph.pipeline import get_pipeline

logger = logging.getLogger("Rafiq.Server")

jobs = {}

# Shown when a run raises. The exception text can quote what the model or a
# provider was reading, and this field goes to the browser, so the page gets
# a fixed sentence and the log gets the error type only.
FAILED_MESSAGE = "The assistant hit a problem while answering. Please try again."

# Build the pipeline
pipeline = get_pipeline()

async def run_pipeline_task(job_id: str, state: dict):
    jobs[job_id]["status"] = "running"
    jobs[job_id]["events"] = []
    
    try:
        # Define real-time emitter for agent events
        def sse_emitter(agent_event: dict):
            logger.info(f"[SSE Emitter] Queuing event: {agent_event.get('step')} - {agent_event.get('current_action')}")
            jobs[job_id]["events"].append({
                "event": "progress",
                "data": json.dumps(agent_event)
            })

        # Initial event to show immediate activity
        initial_event = {
            "step": "memory_recall",
            "node": "memory_recall",
            "status": "running",
            "current_action": "Recalling context and checking personal memory...",
            "timestamp": time.time()
        }
        sse_emitter(initial_event)
        
        config = {"configurable": {"thread_id": job_id}}
        final_state = state.copy()
        final_state["emitter"] = sse_emitter # Inject the bridge
        
        # Iterate over the graph stream to capture intermediate state updates
        async for chunk in pipeline.astream(final_state, config):
            current_node = list(chunk.keys())[0]
            node_state = chunk[current_node]
            logger.info(f"DEBUG: Node {current_node} completed. Updates: {list(node_state.keys())}")
            if "show_task_input" in node_state:
                logger.info(f"DEBUG: show_task_input found in {current_node} update: {node_state['show_task_input']}")
            
            final_state.update(node_state)
            logger.info(f"DEBUG: Final State show_task_input after {current_node}: {final_state.get('show_task_input')}")
            
            jobs[job_id]["state"] = final_state.copy()
            jobs[job_id]["events"].append({
                "event": "progress",
                "data": json.dumps({
                    "step": final_state.get("current_step", current_node),
                    "node": current_node,
                    "intent": final_state.get("intent"),
                    "selected_block": final_state.get("selected_block"),
                    "agent_queue": final_state.get("agent_queue"),
                    "router_thinking": final_state.get("router_thinking"),
                    "router_confidence": final_state.get("router_confidence"),
                    "auto_searched": final_state.get("auto_searched"),
                    "current_action": final_state.get("current_action"),
                    "timestamp": time.time()
                })
            })
            
        logger.info(f"DEBUG: Job {job_id} COMPLETED. Final State Keys: {list(final_state.keys())}")
        logger.info(f"DEBUG: show_task_input value: {final_state.get('show_task_input')}")
        jobs[job_id]["status"] = "completed"
        jobs[job_id]["state"] = final_state

        raw_reply = final_state.get("chat_reply", "")
        if isinstance(raw_reply, list):
            reply = "\n".join(
                (item.get("text") or item.get("content") or str(item))
                if isinstance(item, dict) else str(item)
                for item in raw_reply
            ).strip()
        elif isinstance(raw_reply, dict):
            reply = str(raw_reply.get("text") or raw_reply.get("content") or raw_reply)
        else:
            reply = str(raw_reply or "")
        jobs[job_id]["reply"] = reply
        
    except Exception as e:
        # The exception text can quote what the model or a provider was
        # reading, and both of these fields reach the browser, so only the
        # error type goes to the log. A quota message is already written for a
        # person, so it is passed through; anything else becomes a fixed
        # sentence.
        logger.error("chat job failed (error category: %s)", type(e).__name__)
        quota = str(e) if str(e).startswith("Quota Exceeded") else ""
        jobs[job_id]["status"] = "error"
        jobs[job_id]["error"] = quota or FAILED_MESSAGE
        jobs[job_id]["reply"] = quota or (
            "Sorry, something went wrong while handling that. Please try again. "
            "The details are in the server log."
        )
