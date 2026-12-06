import os
from fastapi.responses import JSONResponse

from fastapi import APIRouter

router = APIRouter()

@router.get("/api/gmail/status")
def gmail_status():
    import os
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    TOKEN_PATH = os.path.join(BASE_DIR, "../data/gmail_token.json")
    connected = os.path.exists(TOKEN_PATH)
    return {"connected": connected}

@router.get("/api/gmail/auth")
def gmail_auth():
    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
        from config.settings import GMAIL_CREDENTIALS
        import os
        
        BASE_DIR = os.path.dirname(os.path.abspath(__file__))
        TOKEN_PATH = os.path.join(BASE_DIR, "../data/gmail_token.json")
        GMAIL_SCOPES = [
            "https://www.googleapis.com/auth/gmail.readonly",
            "https://www.googleapis.com/auth/gmail.send",
            "https://www.googleapis.com/auth/gmail.modify",
            "https://www.googleapis.com/auth/gmail.labels",
            "https://www.googleapis.com/auth/calendar",
            "https://www.googleapis.com/auth/calendar.events",
            "https://www.googleapis.com/auth/calendar.readonly",
            "https://www.googleapis.com/auth/calendar.events.readonly",
        ]
        
        if not os.path.exists(GMAIL_CREDENTIALS):
            return JSONResponse(status_code=400, content={"error": f"Credentials file not found at {GMAIL_CREDENTIALS}"})
            
        flow = InstalledAppFlow.from_client_secrets_file(GMAIL_CREDENTIALS, GMAIL_SCOPES)
        creds = flow.run_local_server(port=0)
        with open(TOKEN_PATH, "w", encoding="utf-8") as token:
            token.write(creds.to_json())
            
        from fastapi.responses import RedirectResponse
        return RedirectResponse(url="/?auth=success")
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})
