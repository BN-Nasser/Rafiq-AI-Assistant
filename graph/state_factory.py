"""graph/state_factory.py - builds the starting GraphState for an incoming message.

Every channel (web UI, Telegram, WhatsApp, Discord, Slack) calls create_initial_state
so the graph always starts from the same minimal set of keys.
"""
import os
from typing import Dict, Any, List

def create_initial_state(
    user_input: str,
    sender_id: str,
    channel: str,
    has_files: bool = False,
    uploaded_files: List[Any] = None,
    session_id: str = None,
    user_id: str = "default_user",
    current_step: str = "init",
    is_voice_call: bool = False
) -> Dict[str, Any]:
    """
    Unified template constructor for all incoming channels (Telegram, WhatsApp, Web UI, Discord, Slack, etc.).
    Maintains a robust, standardized GraphState dictionary schema across the workspace.
    """
    return {
        "user_input": user_input,
        "sender_id": sender_id,
        "channel": channel,
        "has_files": has_files,
        "uploaded_files": uploaded_files or [],
        "session_id": session_id or f"{channel}_{sender_id}",
        "user_id": user_id,
        "current_step": current_step,
        "is_voice_call": is_voice_call
    }
