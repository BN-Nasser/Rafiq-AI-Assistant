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

    def get_upcoming_events(self, limit: int = 100) -> list:
        """Fetches events from all available calendars for the current month."""
        service = self._get_service()
        if not service:
            return []
            
        try:
            # 1. Get all calendars
            calendar_list = service.calendarList().list().execute()
            items = calendar_list.get('items', [])
            logger.info(f"CalendarTool: Found {len(items)} total calendars")
            
            all_events = []
            now = datetime.now(timezone.utc)
            start_of_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()
            
            # 2. Fetch events from each calendar
            for cal in items:
                try:
                    cal_id = cal['id']
                    cal_name = cal.get('summary', 'Unknown')
                    
                    logger.info(f"CalendarTool: Fetching from '{cal_name}' ({cal_id})")
                    
                    events_result = service.events().list(
                        calendarId=cal_id, 
                        timeMin=start_of_month,
                        maxResults=limit, 
                        singleEvents=True,
                        orderBy='startTime'
                    ).execute()
                    
                    events = events_result.get('items', [])
                    logger.info(f"CalendarTool: Got {len(events)} events from '{cal_name}'")
                    all_events.extend([self._normalize(e) for e in events])
                except Exception as cal_err:
                    logger.warning(f"Could not fetch from calendar {cal.get('summary')}: {cal_err}")
            
            # Sort and return
            all_events.sort(key=lambda x: x.get('start', {}).get('dateTime') or x.get('start', {}).get('date') or '')
            logger.info(f"CalendarTool: Total merged events: {len(all_events)}")
            return all_events
        except Exception as e:
            logger.error(f"Failed to fetch events from all calendars: {e}")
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
        except Exception:
            return 0

    def create_event(self, title: str, start_time: str, end_time: str, 
                     description: str = "", add_meet_link: bool = True) -> dict:
        """Create a Google Calendar event, optionally with a Google Meet link."""
        service = self._get_service()
        if not service:
            raise RuntimeError("Google Calendar not configured. Run 'run setup' to connect.")

        event_body = {
            "summary": title,
            "start": {"dateTime": start_time, "timeZone": "Africa/Cairo"},
            "end": {"dateTime": end_time, "timeZone": "Africa/Cairo"},
        }
        if description:
            event_body["description"] = description
        if add_meet_link:
            event_body["conferenceData"] = {
                "createRequest": {
                    "requestId": f"rafiq-{datetime.now().strftime('%Y%m%d%H%M%S')}",
                    "conferenceSolutionKey": {"type": "hangoutsMeet"},
                }
            }

        try:
            created = service.events().insert(
                calendarId="primary",
                body=event_body,
                conferenceDataVersion=1 if add_meet_link else 0,
            ).execute()

            meet_link = ""
            if add_meet_link:
                conf = created.get("conferenceData", {})
                for ep in conf.get("entryPoints", []):
                    if ep.get("entryPointType") == "video":
                        meet_link = ep.get("uri", "")
                        break

            return {
                "id": created.get("id"),
                "link": meet_link or created.get("htmlLink", ""),
                "htmlLink": created.get("htmlLink", ""),
                "summary": created.get("summary"),
            }
        except Exception as e:
            logger.error(f"Failed to create calendar event: {e}")
            raise


async def create_calendar_event(title: str, start_time: str, end_time: str,
                                 description: str = "", add_meet_link: bool = True) -> dict:
    """Async wrapper for meeting agent to call."""
    import asyncio
    tool = CalendarTool()
    return await asyncio.to_thread(
        tool.create_event, title, start_time, end_time, description, add_meet_link
    )
