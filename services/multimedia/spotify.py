import os
import re
import httpx
from typing import Optional


class SpotifyController:
    """
    Controls Spotify playback via the Web API.
    Requires SPOTIFY_ACCESS_TOKEN (read at call time).
    """
    def __init__(self):
        self.base_url = "https://api.spotify.com/v1"

    @property
    def access_token(self) -> Optional[str]:
        return os.getenv("SPOTIFY_ACCESS_TOKEN") or None

    async def _request(self, method: str, endpoint: str, json_data: dict = None):
        """Returns the response, or None when no token is configured."""
        token = self.access_token
        if not token:
            return None
        headers = {"Authorization": f"Bearer {token}"}
        async with httpx.AsyncClient(timeout=15) as client:
            return await client.request(method, f"{self.base_url}{endpoint}", headers=headers, json=json_data)

    async def play(self, context_uri: Optional[str] = None):
        return await self._request("PUT", "/me/player/play", json_data={"context_uri": context_uri} if context_uri else None)

    async def pause(self):
        return await self._request("PUT", "/me/player/pause")

    async def get_current_track(self):
        resp = await self._request("GET", "/me/player/currently-playing")
        if resp is None or resp.status_code != 200:
            return None
        try:
            return resp.json()
        except ValueError:
            return None

    @staticmethod
    def failure_text(resp) -> str:
        """Honest explanation for a failed playback command."""
        if resp is None:
            return "Spotify isn't connected: SPOTIFY_ACCESS_TOKEN is not set."
        code = resp.status_code
        if code == 401:
            return "Spotify rejected the token (expired?). Refresh SPOTIFY_ACCESS_TOKEN."
        if code == 403:
            return "Spotify refused: playback control needs Premium and the right token scope."
        if code == 404:
            return "No active Spotify device. Open Spotify on a device and try again."
        return f"Spotify returned an error ({code})."

    async def handle(self, user_input: str) -> str:
        text = (user_input or "").lower()
        if re.search(r"\b(pause|stop)\b|ايقاف|إيقاف|وقف", text):
            resp = await self.pause()
            ok_msg = "⏸️ Spotify paused."
        elif re.search(r"\bplay\b|شغل", text):
            resp = await self.play()
            ok_msg = "🎵 Playing your Spotify music."
        else:
            if not self.access_token:
                return "⚠️ " + self.failure_text(None)
            track = await self.get_current_track()
            if track and track.get("item"):
                item = track["item"]
                artists = item.get("artists") or [{}]
                return f"🎶 Currently playing: {item.get('name', '?')} by {artists[0].get('name', '?')}"
            return "I couldn't find any active Spotify playback."
        if resp is not None and 200 <= resp.status_code < 300:
            return ok_msg
        return "⚠️ " + self.failure_text(resp)


spotify_controller = SpotifyController()
