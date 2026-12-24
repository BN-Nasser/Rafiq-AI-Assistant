import os
import logging
from typing import Optional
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
        # Why the last read came back empty, or None when it succeeded.
        # An empty list alone cannot tell a caller "nothing is scheduled"
        # from "Google was never reached".
        self.last_error: Optional[str] = None

    def _get_service(self):
        if self._service:
            return self._service
        
        if not os.path.exists(self.token_path):
            self.last_error = f"no saved Google token at {self.token_path}"
            logger.warning(f"Calendar token not found at {self.token_path}")
            return None
            
        try:
            creds = Credentials.from_authorized_user_file(self.token_path)
            self._service = build("calendar", "v3", credentials=creds)
            return self._service
        except Exception as e:
            # Google's error text can quote the token or the account, and
            # last_error is shown to the user, so the message stays generic and
            # the log keeps the exception class only.
            self.last_error = "could not open the saved Google token"
            logger.error(
                "Failed to build Calendar service (%s)", type(e).__name__
            )
            return None

    def get_upcoming_events(self, limit: int = 100) -> list:
        """Fetches events from all available calendars for the current month."""
        return self.get_upcoming_events_result(limit=limit)["events"]

    def get_upcoming_events_result(self, limit: int = 100) -> dict:
        """Reads the calendar and says whether the read worked.

        Returns {"ok": bool, "events": list, "error": str | None,
        "configured": bool}. A caller that shows the result to a person should
        use this: an empty list with ok False means the calendar could not be
        read, not that it is empty. configured separates the two cases that
        deserve different words: Google was never connected (a setup hint, not
        a failure) and Google is connected but the read failed (a real error).
        On a partial read ok is True, the events that were read are returned,
        and error names what was missed.
        """
        self.last_error = None
        service = self._get_service()
        if not service:
            configured = os.path.exists(self.token_path)
            return {
                "ok": False,
                "events": [],
                "error": self.last_error,
                "configured": configured,
            }

        try:
            # 1. Get all calendars
            calendar_list = service.calendarList().list().execute()
            items = calendar_list.get('items', [])
            logger.info(f"CalendarTool: Found {len(items)} total calendars")

            all_events = []
            failed = []
            now = datetime.now(timezone.utc)
            start_of_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()

            # 2. Fetch events from each calendar
            for cal in items:
                try:
                    cal_id = cal['id']
                    cal_name = cal.get('summary', 'Unknown')

                    logger.info("CalendarTool: fetching events from a calendar")

                    events_result = service.events().list(
                        calendarId=cal_id,
                        timeMin=start_of_month,
                        maxResults=limit,
                        singleEvents=True,
                        orderBy='startTime'
                    ).execute()

                    events = events_result.get('items', [])
                    logger.info(
                        "CalendarTool: got %d events from a calendar", len(events)
                    )
                    all_events.extend([self._normalize(e) for e in events])
                except Exception as cal_err:
                    # Naming the calendar helps him act on it, because it is his
                    # own calendar. The provider's error text does not belong in
                    # either place, and the name stays out of the log.
                    failed.append(cal.get('summary') or "an unnamed calendar")
                    logger.warning(
                        "Could not fetch from a calendar (%s)",
                        type(cal_err).__name__,
                    )

            # Sort
            all_events.sort(key=lambda x: x.get('start', {}).get('dateTime') or x.get('start', {}).get('date') or '')
            logger.info(f"CalendarTool: Total merged events: {len(all_events)}")

            if items and len(failed) == len(items):
                self.last_error = (
                    "no calendar could be read (" + ", ".join(failed[:3]) + ")"
                )
                return {"ok": False, "events": all_events, "error": self.last_error,
                        "configured": True}
            if failed:
                self.last_error = (
                    "some calendars could not be read ("
                    + ", ".join(failed[:3])
                    + ")"
                )
                return {"ok": True, "events": all_events, "error": self.last_error,
                        "configured": True}
            return {"ok": True, "events": all_events, "error": None, "configured": True}
        except Exception as e:
            self.last_error = "Google Calendar request failed"
            logger.error(
                "Failed to fetch events from all calendars (%s)", type(e).__name__
            )
            return {"ok": False, "events": [], "error": self.last_error,
                    "configured": True}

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
            logger.error(
                "Failed to create calendar event (%s)", type(e).__name__
            )
            # Callers show this message to the user, so the provider's text is
            # replaced; the original stays attached as the cause.
            raise RuntimeError("Google Calendar could not create the event") from e


async def create_calendar_event(title: str, start_time: str, end_time: str,
                                 description: str = "", add_meet_link: bool = True) -> dict:
    """Async wrapper for meeting agent to call."""
    import asyncio
    tool = CalendarTool()
    return await asyncio.to_thread(
        tool.create_event, title, start_time, end_time, description, add_meet_link
    )
