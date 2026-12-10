"""Optional one-time interactive setup. No passwords or client secret are requested."""
import json
import secrets
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from spotify_control import auth_manager, REDIRECT_URI

ROOT = Path(__file__).resolve().parent


def authorize(manager, notify=print, cancel_event=None):
    state = secrets.token_urlsafe(32)
    response = {}

    class Callback(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # Never log the callback URL, which contains the authorization code.

        def do_GET(self):
            parsed = urlparse(self.path)
            args = parse_qs(parsed.query)
            valid = parsed.path == '/callback' and secrets.compare_digest(args.get('state', [''])[0], state)
            if not valid:
                self.send_error(400, 'Invalid callback or state')
                return
            if args.get('error'):
                response['error'] = True
            elif args.get('code'):
                response['code'] = args['code'][0]
            else:
                self.send_error(400, 'No authorization code')
                return
            self.send_response(200)
            self.send_header('Content-Type', 'text/plain; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(b'Return to the voice assistant to finish Spotify setup. You may close this tab.')

    with HTTPServer(('127.0.0.1', 8888), Callback) as server:
        server.timeout = 0.5
        url = manager.get_authorize_url(state=state)
        notify('Opening Spotify sign-in. Complete it in your browser, then return here.')
        if not webbrowser.open(url):
            raise RuntimeError('Could not open the browser. Set a Windows default browser and retry.')
        end = time.monotonic() + 180
        while not response and time.monotonic() < end and not (cancel_event and cancel_event.is_set()):
            server.handle_request()
    if cancel_event and cancel_event.is_set():
        raise RuntimeError('Spotify connection cancelled.')
    if not response or response.get('error'):
        raise RuntimeError('Spotify sign-in timed out or was declined. No playback was requested.')
    manager.get_access_token(code=response['code'], check_cache=False)


def main():
    config_path = ROOT / 'config.json'
    config = json.loads(config_path.read_text(encoding='utf-8'))
    print('Spotify Premium and a Spotify developer app are required for direct song playback.')
    print('Register this exact Redirect URI in your Spotify app:', REDIRECT_URI)
    client_id = input('Spotify Client ID (Enter keeps the configured ID): ').strip() or config.get('spotify_client_id', '')
    if not client_id:
        raise ValueError('A Client ID is needed. See SPOTIFY_SETUP.md.')
    config['spotify_client_id'] = client_id
    manager = auth_manager(config)
    authorize(manager)
    import spotipy
    token = manager.validate_token(manager.cache_handler.get_cached_token())
    if not token:
        raise RuntimeError('Authorization could not be saved. Repeat setup.')
    client = spotipy.Spotify(auth=token['access_token'], requests_timeout=15, retries=0, status_retries=0)
    devices = [d for d in client.devices().get('devices', []) if d.get('id') and not d.get('is_restricted')]
    config['allow_spotify'] = True
    config_path.write_text(json.dumps(config, indent=2), encoding='utf-8')
    if not devices:
        print('Connected. Open Spotify on your laptop and start a song once, then run this setup again to select it.')
        return
    print('Choose the player on THIS laptop:')
    for index, device in enumerate(devices, 1):
        print(f"{index}. {device.get('name', 'Unnamed')} ({device.get('type', 'device')})")
    choice = input('Player number: ').strip()
    if not choice.isdigit() or not 1 <= int(choice) <= len(devices):
        raise ValueError('Invalid player number. Connection was saved; rerun setup to choose a player.')
    selected = devices[int(choice)-1]
    config['spotify_device_id'] = selected['id']
    config['spotify_device_name'] = selected.get('name', '')
    config_path.write_text(json.dumps(config, indent=2), encoding='utf-8')
    print('Connected and selected:', selected.get('name', 'your player'))
    print('Restart the assistant. Then try: Assistant, play SONG by ARTIST on Spotify.')


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print('\nSetup cancelled.')
    except Exception as exc:
        # Avoid dumping SDK responses/URLs that can contain account credentials.
        if isinstance(exc, (ValueError, RuntimeError)):
            print('Setup incomplete:', str(exc))
        else:
            print('Setup incomplete. Check spotipy installation, Client ID, Redirect URI, internet, and port 8888.')
