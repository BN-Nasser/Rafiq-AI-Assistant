import logging
import threading
from datetime import datetime
from graph.state import GraphState
from graph.agent_types.base import MEMORY
from agents.memory_agent.core import MemoryCore

logger = logging.getLogger(__name__)

# Singleton Core
_core_instance = MemoryCore()

def get_memory_manager():
    """Compatibility for external imports."""
    return _core_instance.get_manager()

async def memory_recall_node(state: GraphState) -> dict:
    """Entry point for the memory recall node."""
    import time
    from graph.agent_types.base import build_agent_event, RUNNING, DONE, ERROR, MEMORY
    
    start_time = time.time()
    def emit(status, action, error=None):
        elapsed = time.time() - start_time
        event = build_agent_event(MEMORY, status, action, elapsed, error)
        if not state.get("pipeline_log"): state["pipeline_log"] = []
        state["pipeline_log"].append(event)
        state["current_node"] = MEMORY
        state["current_action"] = action
        
        # Real-time SSE broadcast
        emitter = state.get("emitter")
        if emitter and callable(emitter):
            emitter(event)

    try:
        emit(RUNNING, "Recalling context...")
        user_input = state.get("user_input", "")
        session_id = state.get("session_id")
        
        emit(RUNNING, "Loading profile and history...")
        has_files = bool(state.get("uploaded_files") or state.get("file_paths"))
        block = state.get("selected_block", "chat")
        intent = state.get("intent_detail", "qa")
        res = _core_instance.recall_full_context(
            user_input, session_id,
            has_files=has_files,
            block=block,
            intent=intent
        )
        
        # Restore session-specific logic (kept in agent as it's state-heavy)
        restored_files = []
        suite_keywords = ["analysis", "eda", "clean", "risk", "model"]
        if any(k in user_input.lower() for k in suite_keywords) and not state.get("uploaded_files"):
            recent = _core_instance.get_manager().recall_recent_events("file_analyzed", days=1)
            if recent:
                path = recent[0].get("metadata", {}).get("file_path")
                if path: restored_files.append(path)

        updates = {
            "memory_context": res["context_string"],
            "user_preferences": res["preferences"],
            "user_name": res["profile_data"].get("name", ""),
            "current_step": "memory_recall"
        }
        
        if restored_files:
            updates["uploaded_files"] = restored_files
            updates["has_files"] = True
            
        emit(DONE, "Context recalled.")
        return updates
    except Exception as e:
        emit(ERROR, f"Error: {str(e)}", error=str(e))
        raise e

async def memory_store_node(state: GraphState) -> dict:
    """Entry point for the memory store node."""
    import time
    from graph.agent_types.base import build_agent_event, RUNNING, DONE, ERROR, MEMORY
    
    start_time = time.time()
    def emit(status, action, error=None):
        elapsed = time.time() - start_time
        event = build_agent_event(MEMORY, status, action, elapsed, error)
        if not state.get("pipeline_log"): state["pipeline_log"] = []
        state["pipeline_log"].append(event)
        state["current_node"] = MEMORY
        state["current_action"] = action

        # Real-time SSE broadcast
        emitter = state.get("emitter")
        if emitter and callable(emitter):
            emitter(event)

    try:
        emit(RUNNING, "Archiving conversation...")
        user_input = state.get("user_input", "")
        session_id = state.get("session_id")
        chat_reply = str(state.get("chat_reply", ""))
        
        # 1. Store and get background task
        extract_task = _core_instance.store_conversation(user_input, chat_reply, session_id)
        threading.Thread(target=extract_task, daemon=True).start()
        
        # 2. Event Logging
        intent_detail = state.get("intent_detail")
        if intent_detail == "eda" or state.get("selected_block") == "file_intelligence":
            file_paths = state.get("uploaded_files") or []
            if file_paths:
                _core_instance.log_event("file_analyzed", f"Analyzed file: {file_paths[0]}", {"file_path": file_paths[0]})
                _core_instance.index_documents(file_paths)

        # 3. Compact conversation buffer if too large (saves 50-70% tokens)
        try:
            from utils.compactor import get_compactor
            manager = _core_instance.get_manager()
            if manager and hasattr(manager, 'get_conversation_buffer'):
                buffer = manager.get_conversation_buffer()
                compactor = get_compactor()
                if compactor.needs_compaction(buffer):
                    compacted = await compactor.compact(buffer)
                    if hasattr(manager, '_conversation_buffer'):
                        manager._conversation_buffer = compacted
                    logger.info(f"[Compactor] Buffer compacted: {len(buffer)} → {len(compacted)} turns")
        except Exception as ce:
            logger.debug(f"[Compactor] Compaction skipped: {ce}")
                
        emit(DONE, "Conversation archived.")
        return {"current_step": "memory_store"}
    except Exception as e:
        emit(ERROR, f"Error: {str(e)}", error=str(e))
        raise e

async def run(state: GraphState) -> dict:
    """Generic memory operation node."""
    user_input = state.get("user_input", "")
    from utils.llm import chat
    system = "You are Rafiq. Warmly acknowledge that information has been saved."
    reply = chat(user_input, system=system, agent_name="MemoryAgent")
    return {"chat_reply": reply, "current_step": "memory_op"}
