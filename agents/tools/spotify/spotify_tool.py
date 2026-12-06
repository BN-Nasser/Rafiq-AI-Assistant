import os
import spotipy
from spotipy.oauth2 import SpotifyOAuth
import logging

logger = logging.getLogger(__name__)

class SpotifyTool:
    """
    Spotify API wrapper.
    Allows Rafiq to control playback and search music.
    """
    
    def __init__(self):
        self.client_id = os.getenv("SPOTIFY_CLIENT_ID")
        self.client_secret = os.getenv("SPOTIFY_CLIENT_SECRET")
        self.redirect_uri = os.getenv("SPOTIFY_REDIRECT_URI", "http://localhost:8000/api/spotify/callback")
        self.scope = "user-read-playback-state user-modify-playback-state user-read-currently-playing playlist-read-private"
        self._sp = None

    def _get_client(self):
        if self._sp:
            return self._sp
        
        if not self.client_id or not self.client_secret:
            logger.warning("Spotify credentials missing in environment")
            return None
            
        try:
            auth_manager = SpotifyOAuth(
                client_id=self.client_id,
                client_secret=self.client_secret,
                redirect_uri=self.redirect_uri,
                scope=self.scope,
                cache_path="data/spotify_token.json"
            )
            self._sp = spotipy.Spotify(auth_manager=auth_manager)
            return self._sp
        except Exception as e:
            logger.error(f"Spotify auth failed: {e}")
            return None

    def get_current_track(self):
        sp = self._get_client()
        if not sp: return None
        try:
            return sp.current_user_playing_track()
        except Exception:
            return None

    def play(self, uri=None):
        sp = self._get_client()
        if not sp: return False
        try:
            sp.start_playback(uris=[uri] if uri else None)
            return True
        except Exception:
            return False

    def pause(self):
        sp = self._get_client()
        if not sp: return False
        try:
            sp.pause_playback()
            return True
        except Exception:
            return False

    def next_track(self):
        sp = self._get_client()
        if not sp: return False
        try:
            sp.next_track()
            return True
        except Exception:
            return False
