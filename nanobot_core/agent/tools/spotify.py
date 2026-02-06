
import os
from typing import Any, Optional
import spotipy
from spotipy.oauth2 import SpotifyOAuth
from nanobot_core.agent.tools.base import Tool
from nanobot_core.config.loader import load_config

class SpotifyTool(Tool):
    """Tool to control Spotify playback."""

    def __init__(self):
        config = load_config()
        self.scope = "user-modify-playback-state user-read-playback-state user-read-currently-playing"
        self.client_id = config.tools.spotify.client_id
        self.client_secret = config.tools.spotify.client_secret
        self.redirect_uri = config.tools.spotify.redirect_uri
        self._sp = None

    @property
    def name(self) -> str:
        return "spotify_control"

    @property
    def description(self) -> str:
        return "Control Spotify music: play, pause, skip, or play specific tracks/playlists. Examples: 'play', 'pause', 'skip', 'play Starboy', 'play my playlist'."

    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "Action to perform: 'play', 'pause', 'skip', 'previous', 'search_play', 'now_playing'",
                    "enum": ["play", "pause", "skip", "previous", "search_play", "now_playing"]
                },
                "query": {
                    "type": "string",
                    "description": "Search query if action is 'search_play' (e.g., song title, artist, or playlist)"
                }
            },
            "required": ["action"]
        }

    def _get_client(self):
        if self._sp:
            return self._sp
        
        if not self.client_id or not self.client_secret:
            raise Exception("Spotify credentials not configured in ~/.nanobot/config.json. Please add client_id and client_secret.")

        auth_manager = SpotifyOAuth(
            client_id=self.client_id,
            client_secret=self.client_secret,
            redirect_uri=self.redirect_uri,
            scope=self.scope,
            cache_path=os.path.join(os.path.expanduser("~/.nanobot"), ".spotify_cache")
        )
        self._sp = spotipy.Spotify(auth_manager=auth_manager)
        return self._sp

    async def execute(self, action: str, query: Optional[str] = None, **kwargs: Any) -> str:
        try:
            sp = self._get_client()
            
            if action == "now_playing":
                track = sp.current_user_playing_track()
                if not track or not track.get('item'):
                    return "Spotify: No track is currently playing."
                item = track['item']
                return f"Spotify: Currently playing '{item['name']}' by {item['artists'][0]['name']}."

            devices = sp.devices()
            if not devices.get('devices'):
                return "Error: No active Spotify devices found. Please open Spotify on your phone or computer first."

            if action == "play":
                sp.start_playback()
                return "Spotify: Playback resumed."
            elif action == "pause":
                sp.pause_playback()
                return "Spotify: Playback paused."
            elif action == "skip":
                sp.next_track()
                return "Spotify: Skipped to next track."
            elif action == "previous":
                sp.previous_track()
                return "Spotify: Went back to previous track."
            elif action == "search_play":
                if not query:
                    return "Error: Please provide a song or playlist name to play."
                
                # Check for playlist first if query mentions it
                if "playlist" in query.lower():
                    results = sp.search(q=query, limit=1, type='playlist')
                    if results['playlists']['items']:
                        pl = results['playlists']['items'][0]
                        sp.start_playback(context_uri=pl['uri'])
                        return f"Spotify: Now playing playlist '{pl['name']}'."

                results = sp.search(q=query, limit=1, type='track')
                if not results['tracks']['items']:
                    return f"Spotify: Sorry, I couldn't find any tracks matching '{query}'."
                
                track = results['tracks']['items'][0]
                sp.start_playback(uris=[track['uri']])
                return f"Spotify: Now playing '{track['name']}' by {track['artists'][0]['name']}."
            
            return f"Error: Unknown action '{action}'."

        except Exception as e:
            if "Restricted device" in str(e):
                return "Spotify Error: Playback control is restricted on this device (it might be a Spotify Connect device that doesn't allow remote control)."
            return f"Spotify Error: {str(e)}"
