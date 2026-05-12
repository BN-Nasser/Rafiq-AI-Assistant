from graph.state import GraphState
from agents.meeting_agent.core import MeetingAgent

async def run(state: GraphState) -> dict:
    """Meeting Agent Node."""
    
    agent = MeetingAgent()
    user_input = state.get("user_input", "")
    
    # Normally we would pass an audio file or transcript from state.
    # For now, if there is a file content loaded via File Analysis agent or uploaded files,
    # we process it as a transcript.
    
    file_content = state.get("file_content", "")
    uploaded_files = state.get("uploaded_files", [])
    
    audio_file = None
    for f in uploaded_files:
        if f.endswith(('.mp3', '.wav', '.m4a')):
            audio_file = f
            break
            
    if audio_file:
        import os
        with open(audio_file, "rb") as f:
            audio_bytes = f.read()
        _, ext = os.path.splitext(audio_file)
        result = agent.process_audio_bytes(audio_bytes, file_extension=ext, title=user_input or "Audio Meeting")
    elif file_content:
        result = agent.process_transcript(file_content, title=user_input or "Meeting Analysis")
    else:
        # If no file is provided, we can still ask the user to upload one.
        return {
            "current_step": "meeting",
            "chat_reply": "I need a meeting transcript or audio file to analyze. Please upload one using the microphone icon.",
            "active_agents": ["Meeting Agent"]
        }
    
    if result.ok:
        minutes = result.minutes
        reply = f"✅ **Meeting Analysis Complete:** {minutes.title}\n\n"
        reply += f"**Summary:** {minutes.summary}\n\n"
        
        if minutes.decisions:
            reply += "**Key Decisions:**\n"
            for d in minutes.decisions:
                reply += f"- {d.decision}\n"
            reply += "\n"
            
        if minutes.action_items:
            reply += "**Action Items:**\n"
            for a in minutes.action_items:
                reply += f"- {a.task} (Owner: {a.owner or 'Unassigned'}, Deadline: {a.deadline or 'None'})\n"
                
        reply += f"\n*Exported files: {result.export.docx_path}*"
    else:
        reply = f"❌ Failed to process meeting: {result.error}"

    return {
        "meeting_minutes": result.minutes.model_dump() if result.ok else None,
        "meeting_export_paths": {
            "docx": result.export.docx_path,
            "pdf": result.export.pdf_path
        } if result.ok else {},
        "current_step": "meeting",
        "chat_reply": reply,
        "active_agents": ["Meeting Agent"]
    }
