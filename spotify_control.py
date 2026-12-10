"""Optional Spotify Premium playback. OAuth tokens stay outside the project directory."""
import hashlib
import os
import re
from pathlib import Path
from online import check_cancel

REDIRECT_URI = 'http://127.0.0.1:8888/callback'
SCOPES = 'user-read-playback-state user-modify-playback-state'


class SpotifySetupRequired(Exception):
    pass


def auth_manager(config):
    client_id = config.get('spotify_client_id', '').strip()
    if not client_id:
        raise SpotifySetupRequired('Run setup_spotify.py first.')
    try:
        from spotipy.oauth2 import SpotifyPKCE
        from spotipy.cache_handler import CacheFileHandler
    except ImportError:
        raise SpotifySetupRequired('Install spotipy for direct Spotify playback.') from None
    base = Path(os.environ.get('LOCALAPPDATA', str(Path.home() / '.local/share')))
    folder = base / 'LaptopVoiceAssistant' / 'spotify'
    folder.mkdir(parents=True, exist_ok=True)
    cache_path = folder / (hashlib.sha256(client_id.encode()).hexdigest()[:16] + '.json')
    return SpotifyPKCE(client_id=client_id, redirect_uri=REDIRECT_URI, scope=SCOPES,
                       cache_handler=CacheFileHandler(cache_path=str(cache_path)),
                       open_browser=False, requests_timeout=15)


def choose_device(devices, config):
    devices = [d for d in devices if d.get('id') and not d.get('is_restricted')]
    preferred_id = config.get('spotify_device_id', '')
    if preferred_id:
        matches = [d for d in devices if d['id'] == preferred_id]
        if len(matches) == 1:
            return matches[0]
    preferred_name = config.get('spotify_device_name', '').strip().casefold()
    matches = [d for d in devices if d.get('name', '').casefold() == preferred_name] if preferred_name else []
    if len(matches) == 1:
        return matches[0]
    raise ValueError('Your configured Spotify player is unavailable or ambiguous. Open Spotify on your '
                     'laptop, sign in, start a song once, then run setup_spotify.py to select that player.')


def search_query(text):
    match = re.fullmatch(r'(.+?)\s+by\s+(.+)', text, re.I)
    if not match:
        return text
    title, artist = (part.replace('"', ' ').strip() for part in match.groups())
    return f'track:"{title}" artist:"{artist}"'


class SpotifyControl:
    def __init__(self, config, client=None):
        self.config = config
        if client is not None:
            self.client = client
            return
        manager = auth_manager(config)
        cached = manager.cache_handler.get_cached_token()
        if not cached:
            raise SpotifySetupRequired('Spotify is not connected.')
        try:
            token = manager.validate_token(cached)
        except Exception:
            raise ValueError('Spotify authorization refresh failed. Check internet or run setup_spotify.py again.') from None
        if not token:
            raise SpotifySetupRequired('Spotify authorization expired or scopes changed.')
        import spotipy
        # Explicit cached token: a voice command never launches an interactive sign-in.
        self.client = spotipy.Spotify(auth=token['access_token'], requests_timeout=15,
                                      retries=0, status_retries=0)

    def run(self, name, query='', cancel_event=None):
        if name not in {'spotify_play', 'spotify_pause', 'spotify_resume', 'spotify_next',
                        'spotify_previous', 'spotify_devices'}:
            raise ValueError('Unsupported Spotify playback action.')
        check_cancel(cancel_event)
        try:
            devices = self.client.devices().get('devices', [])
            if name == 'spotify_devices':
                available = [d.get('name', 'Unnamed') for d in devices if not d.get('is_restricted')]
                return 'Available Spotify players: ' + (', '.join(available) or 'none; open Spotify and sign in') + '.'
            device = choose_device(devices, self.config)
            device_id = device['id']
            if name == 'spotify_play':
                results = self.client.search(q=search_query(query), type='track', limit=1)
                tracks = (results.get('tracks') or {}).get('items') or []
                if not tracks:
                    raise ValueError('Spotify found no matching track. Include both the song title and artist.')
                track = tracks[0]
                uri = track.get('uri', '')
                if not re.fullmatch(r'spotify:track:[A-Za-z0-9]{22}', uri):
                    raise ValueError('Spotify returned an unusable track.')
                check_cancel(cancel_event)
                self.client.start_playback(device_id=device_id, uris=[uri])
                artist = ', '.join(a.get('name', '') for a in track.get('artists', []))
                return f"Spotify accepted playback of {track.get('name', query)} by {artist} on {device.get('name', 'your player')}."
            check_cancel(cancel_event)
            if name == 'spotify_pause':
                self.client.pause_playback(device_id=device_id)
            elif name == 'spotify_resume':
                self.client.start_playback(device_id=device_id)
            elif name == 'spotify_next':
                self.client.next_track(device_id=device_id)
            elif name == 'spotify_previous':
                self.client.previous_track(device_id=device_id)
            return 'Spotify accepted ' + name.removeprefix('spotify_') + ' on ' + device.get('name', 'your player') + '.'
        except ValueError:
            raise
        except Exception as exc:
            status = getattr(exc, 'http_status', None)
            details = {401: 'Reconnect by running setup_spotify.py.',
                       403: 'Check Spotify Premium, app access, and playback permissions.',
                       404: 'Open your configured Spotify player and start a song once.',
                       429: 'Spotify is rate limiting requests; try again later.'}
            raise ValueError('Spotify did not confirm the action. ' + details.get(status,
                             'Check internet, account setup, and your selected player.')) from None
