
import httpx
import logging

logger = logging.getLogger(__name__)

class IntegrationService:
    async def get_whatsapp_status(self):
        try:
            async with httpx.AsyncClient() as client:
                res = await client.get("http://localhost:3001/status", timeout=5)
                return res.json()
        except Exception as e:
            return {"status": "error", "message": str(e)}

    async def reset_whatsapp(self):
        try:
            async with httpx.AsyncClient() as client:
                res = await client.post("http://localhost:3001/reset", timeout=5)
                return res.json()
        except Exception as e:
            return {"status": "error", "message": str(e)}

    def authenticate_google(self):
        from agents.email_agent.agent import GmailClient
        client = GmailClient()
        client.authenticate()
