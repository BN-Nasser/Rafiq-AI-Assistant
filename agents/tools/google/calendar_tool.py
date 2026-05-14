import os
import logging
from datetime import datetime, timezone
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

logger = logging.getLogger(__name__)

class CalendarTool:
    """
    Google Calendar API wrapper.
    Zero LLM calls. Pure API data fetching.
    """
    
    def __init__(self, token_path: str = "data/gmail_token.json"):
        self.token_path = token_path
        self._service = None

    def _get_service(self):
        if self._service:
            return self._service
        
        if not os.path.exists(self.token_path):
            logger.warning(f"Calendar token not found at {self.token_path}")
            return None
            
        try:
            creds = Credentials.from_authorized_user_file(self.token_path)
            self._service = build("calendar", "v3", credentials=creds)
            return self._service
        except Exception as e:
            logger.error(f"Failed to build Calendar service: {e}")
            return None

    def get_upcoming_events(self, limit: int = 10) -> list:
        """Fetches upcoming events from primary calendar."""
        service = self._get_service()
        if not service:
            return []
            
        try:
            now = datetime.now(timezone.utc).isoformat()
            events_result = service.events().list(
                calendarId='primary', 
                timeMin=now,
                maxResults=limit, 
                singleEvents=True,
                orderBy='startTime'
            ).execute()
            
            events = events_result.get('items', [])
            return [self._normalize(e) for e in events]
        except Exception as e:
            logger.error(f"Failed to fetch events: {e}")
            return []

    def _normalize(self, e: dict) -> dict:
        start = e.get('start', {}).get('dateTime') or e.get('start', {}).get('date')
        end = e.get('end', {}).get('dateTime') or e.get('end', {}).get('date')
        
        return {
            "id": f"calendar_{e.get('id')}",
            "title": e.get('summary', 'No Title'),
            "source": ["calendar"],
            "priority": "medium",
            "due": start,
            "status": "pending",
            "tags": ["meeting"],
            "duration_minutes": self._calc_duration(start, end),
            "agent_insight": e.get('description'),
            "url": e.get('htmlLink')
        }

    def _calc_duration(self, start: str, end: str) -> int:
        try:
            s = datetime.fromisoformat(start.replace('Z', '+00:00'))
            e = datetime.fromisoformat(end.replace('Z', '+00:00'))
            return int((e - s).total_seconds() / 60)
        except:
            return 0
