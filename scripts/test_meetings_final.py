import asyncio
import os
import sys
from datetime import datetime, timedelta

# Set project root
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(PROJECT_ROOT)

from agents.meeting_agent.agent import run as run_agent

async def test_meetings():
    # Test 1: Google Meet (Future)
    print("--- Testing Google Meet (Future) ---")
    meet_state = {
        "user_input": "اعمل لي ميتنج ميت بكرة الساعة ٩ مساءً",
        "current_step": "start"
    }
    res_meet = await run_agent(meet_state)
    print(f"Reply: {res_meet.get('chat_reply')}\n")

    # Test 2: Zoom (Future)
    print("--- Testing Zoom + Calendar Sync (Future) ---")
    zoom_state = {
        "user_input": "اعمل لي ميتنج زوم بكرة الساعة ١٠ مساءً",
        "current_step": "start"
    }
    res_zoom = await run_agent(zoom_state)
    print(f"Reply: {res_zoom.get('chat_reply')}\n")

if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv("config/envs/services.env")
    asyncio.run(test_meetings())
