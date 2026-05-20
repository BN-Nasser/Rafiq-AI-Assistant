import json
import time

# Global jobs dictionary (shared with server.py)
# Note: In a real production app, this would be a Redis/PubSub system.
# Here we'll use a helper to reach the server's job store if possible,
# or we'll pass the emitter through the state.

def notify_progress(state, action_message):
    """
    Updates the current_action in the state and can be extended 
    to send immediate side-channel updates.
    """
    state["current_action"] = action_message
    # In our current setup, the server's astream will pick this up 
    # if the agent yields or when it finishes.
    # To be TRULY real-time mid-node, we'd need an emitter.
    pass
