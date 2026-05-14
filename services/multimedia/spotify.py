import os
import httpx
from typing import Optional

class SpotifyController:
    """
    Controls Spotify playback and playlists.
    Requires SPOTIFY_ACCESS_TOKEN.
    """
    def __init__(self):
        self.access_token = os.getenv("SPOTIFY_ACCESS_TOKEN")
        self.base_url = "https://api.spotify.com/v1"

    async def _request(self, method: str, endpoint: str, json_data: dict = None):
        headers = {"Authorization": f"Bearer {self.access_token}"}
        async with httpx.AsyncClient() as client:
            return await client.request(method, f"{self.base_url}{endpoint}", headers=headers, json=json_data)

    async def play(self, context_uri: Optional[str] = None):
        return await self._request("PUT", "/me/player/play", json_data={"context_uri": context_uri} if context_uri else None)

    async def pause(self):
        return await self._request("PUT", "/me/player/pause")

    async def get_current_track(self):
        resp = await self._request("GET", "/me/player/currently-playing")
        return resp.json() if resp.status_code == 200 else None

spotify_controller = SpotifyController()
