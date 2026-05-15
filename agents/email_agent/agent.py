from graph.state import GraphState
from agents.email_agent.core import (
    EmailAgent, 
    GmailClient, 
    TOKEN_PATH, 
    db_get_pending_drafts
)

async def run(state: GraphState) -> dict:
    """Email Agent Node."""
    try:
        state["current_action"] = "Checking your Gmail inbox for new messages..."
        agent = EmailAgent()
        
        # Run the email pipeline (fetch, process, draft)
        state["current_action"] = "Analyzing and summarizing recent emails..."
        summary = agent.run_once()
        
        state["current_action"] = "Drafting automated responses..."
        
        reply = f"Processed {summary.processed} emails. Created {summary.drafts} drafts. You can view them in the Email tab above."
            
        emails_for_ui = [
            {
                "id": r.message_id,
                "sender": r.sender_name,
                "subject": r.subject,
                "snippet": r.summary,
                "date": "Today",
                "is_unread": True,
                "gmail_url": f"https://mail.google.com/mail/u/0/#inbox/{r.message_id}"
            } for r in summary.results if r.ok
        ]
        
        return {
            "email_results": [
                {
                    "message_id": r.message_id,
                    "sender": r.sender_name,
                    "subject": r.subject,
                    "summary": r.summary,
                    "draft_body": r.draft_body
                } for r in summary.results if r.ok
            ],
            "briefing_emails": emails_for_ui, # So the dashboard catches it
            "briefing_content": "Email check completed.", # Trigger dashboard
            "current_step": "email",
            "current_action": "Email check completed successfully.",
            "chat_reply": reply,
            "active_agents": ["Email Agent"]
        }
    except Exception as e:
        from utils.llm import log
        log("EmailAgent", f"Crash protected: {str(e)}", "ERROR")
        return {
            "current_step": "email",
            "chat_reply": "عذراً، حدث خطأ أثناء فحص البريد الإلكتروني. تأكد من اتصالك بالحساب وحاول مرة أخرى.",
            "active_agents": ["Email Agent"]
        }
