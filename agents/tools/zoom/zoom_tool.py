import os
import requests
import logging
import base64
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

class ZoomTool:
    def __init__(self):
        self.account_id = os.getenv("ZOOM_ACCOUNT_ID")
        self.client_id = os.getenv("ZOOM_CLIENT_ID")
        self.client_secret = os.getenv("ZOOM_CLIENT_SECRET")
        self._access_token = None

    def _get_access_token(self):
        if self._access_token:
            return self._access_token
        
        if not all([self.account_id, self.client_id, self.client_secret]):
            logger.error("Zoom credentials missing in environment.")
            return None

        url = f"https://zoom.us/oauth/token?grant_type=account_credentials&account_id={self.account_id}"
        auth_header = base64.b64encode(f"{self.client_id}:{self.client_secret}".encode()).decode()
        
        headers = {
            "Authorization": f"Basic {auth_header}",
            "Content-Type": "application/x-www-form-urlencoded"
        }
        
        try:
            response = requests.post(url, headers=headers, timeout=10)
            if response.status_code != 200:
                logger.error(f"Zoom Auth Failed: {response.status_code} - {response.text}")
                return None
            data = response.json()
            self._access_token = data.get("access_token")
            return self._access_token
        except Exception as e:
            logger.error(f"Failed to get Zoom access token: {e}")
            return None

    def create_meeting(self, topic="Rafiq Meeting", start_time=None, duration=40):
        token = self._get_access_token()
        if not token:
            return {"error": "Authentication failed"}

        url = "https://api.zoom.us/v2/users/me/meetings"
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        }
        
        # Default to now if no start_time
        if not start_time:
            start_time = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        payload = {
            "topic": topic,
            "type": 2, # Scheduled meeting
            "start_time": start_time,
            "duration": duration,
            "timezone": "UTC",
            "settings": {
                "host_video": True,
                "participant_video": True,
                "join_before_host": False,
                "mute_upon_entry": True,
                "waiting_room": True
            }
        }

        try:
            response = requests.post(url, headers=headers, json=payload, timeout=15)
            if response.status_code != 201:
                logger.error(f"Zoom Meeting Creation Failed: {response.status_code} - {response.text}")
                return {"error": f"{response.status_code} - {response.text}"}
            return response.json()
        except Exception as e:
            logger.error(f"Failed to create Zoom meeting: {e}")
            return {"error": str(e)}
