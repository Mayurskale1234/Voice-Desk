"""Apps, files and settings on a Mac: find them by name, open, switch, hide and close them.

None of this needs Accessibility. Apps are asked to quit, never forced, so they can still ask about unsaved work.
"""
import difflib
import json
import os
import re
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
import computer

FOLDERS = ['/Applications', '/Applications/Utilities', '/System/Applications', '/System/Applications/Utilities', str(Path.home() / 'Applications')]
# What people call an app, in case that name isn't installed: the first one that is gets opened.
ALSO = {'notepad': ['Notes'], 'explorer': ['Finder'], 'file explorer': ['Finder'], 'files': ['Finder'], 'vscode': ['Visual Studio Code'], 'vs code': ['Visual Studio Code'],
        'code': ['Visual Studio Code'], 'word': ['Microsoft Word', 'Pages'], 'excel': ['Microsoft Excel', 'Numbers'], 'powerpoint': ['Microsoft PowerPoint', 'Keynote'],
        'edge': ['Microsoft Edge'], 'chrome': ['Google Chrome'], 'paint': ['Preview'], 'email': ['Mail'], 'mails': ['Mail'], 'gallery': ['Photos'], 'camera': ['Photo Booth'],
        'zoom': ['zoom.us'], 'settings': ['System Settings'], 'system preferences': ['System Settings'], 'task manager': ['Activity Monitor'], 'sms': ['Messages'], 'imessage': ['Messages'],
        'git hub': ['GitHub Desktop'], 'github': ['GitHub Desktop'], 'chat gpt': ['ChatGPT'], 'brave': ['Brave Browser'], 'store': ['App Store'], 'torrent': ['qBittorrent'], 'amazon prime': ['Prime Video'],
        'sticky notes': ['Stickies'], 'zen browser': ['Zen'], 'google mail': ['Gmail', 'Mail'], 'apple notes': ['Notes']}
BROWSERS = ['Safari', 'Google Chrome', 'Brave Browser', 'Firefox', 'Zen', 'Microsoft Edge', 'Arc']
OTHER_BROWSER = re.compile(r'(?:(?:google )?chrome|(?:microsoft )?edge|firefox|brave|safari|opera|arc)(?: browser)?', re.I)
KNOWN_FOLDERS = {name.lower(): Path.home() / name for name in ['Downloads', 'Documents', 'Desktop', 'Music', 'Pictures', 'Movies', 'Applications']}
# Opening one of these could run something, so it is only shown in Finder.
CAN_RUN = {'.app', '.command', '.sh', '.py', '.pkg', '.mpkg', '.dmg', '.scpt', '.applescript', '.workflow', '.terminal', '.tool', '.jar', '.action', '.prefpane', '.webloc', '.inetloc', '.fileloc'}
PAGES = {'wifi': 'com.apple.wifi-settings-extension', 'wi fi': 'com.apple.wifi-settings-extension', 'bluetooth': 'com.apple.BluetoothSettings', 'sound': 'com.apple.Sound-Settings.extension',
         'display': 'com.apple.Displays-Settings.extension', 'displays': 'com.apple.Displays-Settings.extension', 'battery': 'com.apple.Battery-Settings.extension',
         'notification': 'com.apple.Notifications-Settings.extension', 'notifications': 'com.apple.Notifications-Settings.extension', 'keyboard': 'com.apple.Keyboard-Settings.extension',
         'wallpaper': 'com.apple.Wallpaper-Settings.extension', 'general': 'com.apple.systempreferences.GeneralSettings', 'network': 'com.apple.Network-Settings.extension',
         'accessibility': 'com.apple.preference.security?Privacy_Accessibility', 'microphone': 'com.apple.preference.security?Privacy_Microphone',
         'privacy': 'com.apple.settings.PrivacySecurity.extension', 'security': 'com.apple.settings.PrivacySecurity.extension'}
DOCUMENTS = {'.pdf', '.doc', '.docx', '.pages', '.txt', '.md', '.rtf', '.xls', '.xlsx', '.csv', '.numbers', '.key', '.ppt', '.pptx', '.png', '.jpg', '.jpeg', '.heic', '.mp3', '.m4a', '.mp4', '.mov'}
TERMINALS = re.compile(r'\b(?:terminal|ghostty|iterm2?|warp|kitty|alacritty|wezterm)\b', re.I)


@dataclass(frozen=True)
class Ask:
    """Something that waits for a yes. `do` carries out exactly what the question said."""
    question: str
    detail: str
    do: object = field(compare=False, default=None)
    name: str = 'mac_ask'
    value: str = ''


_found, _when = {}, 0


def installed():
    """{name: path} of every app."""
    global _found, _when
    if _found and time.monotonic() - _when < 300:
        return _found
    from AppKit import NSFileManager
    shown, found = NSFileManager.defaultManager(), {'Finder': '/System/Library/CoreServices/Finder.app'}
    for folder in map(Path, FOLDERS):
        try:
            items = list(folder.iterdir())
        except OSError:
            continue
        for item in items:
            # WhatsApp and others sit inside a folder of their own.
            for app in [item] if item.suffix == '.app' else [*item.glob('*.app')] if item.is_dir() and folder.name != 'Utilities' else []:
                name = str(shown.displayNameAtPath_(str(app))).removesuffix('.app')
                found.setdefault(name, str(app))
    _found, _when = found, time.monotonic()
    return found


def running():
    """Open apps that have windows, as (name, NSRunningApplication)."""
    from AppKit import NSWorkspace
    return [(str(app.localizedName()), app) for app in NSWorkspace.sharedWorkspace().runningApplications()
            if app.activationPolicy() == 0 and app.localizedName() and app.processIdentifier() != os.getpid()]


def named(asked, names, least=2):
    """The name that fits best, or ''. "Apple Music" is just called Music on a Mac, and "Google Docs" is Docs."""
    asked = asked.strip(' .!?')
    without_maker = re.sub(r'^(?:(?:the|my) )?(?:apple|google|microsoft|mac)(?:\'s|’s)? (?=\w)', '', asked, flags=re.I)
    return _named(asked, names, least) or (_named(without_maker, names, least) if without_maker != asked else '')


def _named(asked, names, least):
    asked = re.sub(r'^(?:the|my|a|an) |\s+(?:app|application|program|window)$', '', asked.strip(' .!?'), flags=re.I)
    if asked.lower() in ('browser', 'web browser', 'internet'):
        return next((name for name in [default_browser(), *BROWSERS] if name in names), '')
    best = max(((computer.closeness(asked, name), -len(name), name) for name in names), default=(0, 0, ''))
    if asked.lower() in ALSO:  # "Chrome" means Google Chrome, not another app that starts with it.
        return best[2] if best[0] == 4 else next((name for name in ALSO[asked.lower()] if name in names), '')
    return best[2] if best[0] >= least else ''


def default_browser():
    from AppKit import NSURL, NSWorkspace
    path = NSWorkspace.sharedWorkspace().URLForApplicationToOpenURL_(NSURL.URLWithString_('https://example.com'))
    return Path(str(path.path())).stem if path else ''


def launch(path):
    done = subprocess.run(['open', str(path)], capture_output=True, text=True, timeout=20)
    if done.returncode:
        raise ValueError('macOS couldn’t open that.')


def open_app(asked):
    apps = installed()
    name = named(asked, apps) or named(asked, apps, 1)
    browser = default_browser()
    if not name and OTHER_BROWSER.fullmatch(asked.strip(' .')) and browser in apps:
        launch(apps[browser])
        return f'{asked.title()} isn’t on this Mac, so I’ve opened {browser} for you.'
    if not name:
        close = difflib.get_close_matches(asked.lower(), [a.lower() for a in apps], 1, 0.6)
        guess = next((a for a in apps if close and a.lower() == close[0]), '')
        browsers = [b for b in BROWSERS if b in apps] if asked.lower() in ('chrome', 'google chrome', 'edge', 'microsoft edge', 'firefox', 'arc') else []
        raise ValueError(f'I couldn’t find {asked} on this Mac.' + (f' Did you mean {guess}?' if guess else f' You do have {" and ".join(browsers[:2])}.' if browsers else ''))
    launch(apps[name])
    return f'Opened {name}.'


def open_anything(asked, kind='any', cancel=None):
    """An app, then a well known folder, then a file or folder in the owner's home."""
    plain = re.sub(r'^(?:my|the) | folder$', '', asked.lower().strip(' .')).replace('down load', 'download')
    folder = KNOWN_FOLDERS.get(plain) or KNOWN_FOLDERS.get(plain + 's')  # "Downloads" is often heard as "download".
    if folder and kind == 'any' and 'folder' not in asked.lower() and named(asked, installed(), 3):
        folder = None  # "Open Music" is the app; "open my Music folder" is the folder.
    if folder and folder.exists():
        launch(folder)
        return f'Opened {folder.name}.'
    if kind == 'any' and named(asked, installed()):
        return open_app(asked)
    found = files(asked, kind)
    computer.cancelled(cancel)
    if not found:
        return open_app(asked) if kind == 'any' else _missing(asked)
    path = found[0]
    if path.suffix.lower() in CAN_RUN or not path.is_dir() and os.access(path, os.X_OK):
        subprocess.run(['open', '-R', str(path)], timeout=20)
        return f'Showing {path.name} in Finder. I don’t start programs I found by searching.'
    launch(path)
    return f'Opened {path.name}.'


def _missing(asked):
    raise ValueError(f'I couldn’t find anything called {asked} in your files.')


def files(asked, kind='any'):
    """Files and folders whose name fits, newest first among equally good names. Uses Spotlight's index."""
    words = re.findall(r'\w+', asked)
    if not words:
        return []
    query = ' && '.join(f'kMDItemFSName == "*{word}*"cd' for word in words)
    try:
        listed = subprocess.run(['mdfind', '-onlyin', str(Path.home()), query], capture_output=True, text=True, timeout=8).stdout.splitlines()
    except (OSError, subprocess.SubprocessError):
        return []
    found = []
    for path in map(Path, listed[:3000]):
        if '/Library/' in str(path) or any(part.startswith('.') or part in ('node_modules', 'site-packages') for part in path.parts):
            continue
        if kind != 'any' and (kind == 'folder') != path.is_dir():
            continue
        score = max(computer.closeness(asked, path.stem), computer.closeness(asked, path.name))
        if score:
            try:
                document = path.is_dir() or path.suffix.lower() in DOCUMENTS
                found.append(((document, score), path.stat().st_mtime, path))
            except OSError:
                pass
    return [path for _, _, path in sorted(found, key=lambda f: f[:2], reverse=True)]


def switch_to(asked):
    from AppKit import NSApplicationActivateIgnoringOtherApps
    open_now = dict(running())
    name = named(asked, open_now)
    if not name:
        return open_app(asked)
    app = open_now[name]
    app.unhide()
    app.activateWithOptions_(NSApplicationActivateIgnoringOtherApps)
    launch(app.bundleURL().path())  # Also brings back a window that was minimized or closed.
    return f'Switched to {name}.'


def hide(asked):
    open_now = dict(running())
    name = named(asked, open_now)
    if not name:
        raise ValueError(f'{asked} isn’t open.')
    open_now[name].hide()
    return f'Hid {name}.'


def ours():
    """The process ids of whatever Voice Desk runs in, which must not be closed."""
    found, pid = set(), os.getpid()
    while pid > 1 and pid not in found:
        found.add(pid)
        parent = subprocess.run(['ps', '-o', 'ppid=', '-p', str(pid)], capture_output=True, text=True).stdout.strip()
        pid = int(parent) if parent.isdigit() else 0
    return found


def quit_apps(apps):
    for _, app in apps:
        app.terminate()
    deadline = time.monotonic() + 4
    while time.monotonic() < deadline and any(not app.isTerminated() for _, app in apps):
        time.sleep(0.1)
    open_still = {name for name, _ in running()}
    left = [name for name, _ in apps if name in open_still]
    if left:
        return f'{" and ".join(left)} may be asking about unsaved work. Please check it.'
    return f'Closed {" and ".join(name for name, _ in apps)}.'


def close(asked):
    everything = re.fullmatch(r'(?:all|every|everything)(?: (?:of )?(?:the |my )?(?:open )?(?:apps?|applications?|windows?|programs?))?', asked.strip(' .'), re.I)
    safe, mine = running(), ours()
    if everything:
        apps = [(name, app) for name, app in safe if name != 'Finder' and not TERMINALS.search(name) and app.processIdentifier() not in mine]
        if not apps:
            raise ValueError('There are no other apps to close.')
        return Ask(f'Close {len(apps)} apps?', ', '.join(name for name, _ in apps) + '. Each one can still ask about unsaved work.', lambda: quit_apps(apps))
    chosen = []
    for part in re.split(r',\s*(?:and )?|\s+and\s+', asked):
        name = named(part, dict(safe))
        if not name:
            raise ValueError(f'{part} isn’t open.')
        chosen.append((name, dict(safe)[name]))
    for name, app in chosen:
        if app.processIdentifier() in mine:
            raise ValueError(f'Voice Desk is running in {name}, so closing it would stop me too.')
        if name == 'Finder':
            raise ValueError('Finder always stays open on a Mac.')
    names = ' and '.join(name for name, _ in chosen)
    detail = 'Anything running in it would stop.' if TERMINALS.search(names) else 'It can still ask about unsaved work.'
    return Ask(f'Close {names}?', detail, lambda: quit_apps(chosen))


def open_settings(asked):
    page = PAGES.get(' '.join(computer.words(asked)))
    subprocess.run(['open', 'x-apple.systempreferences:' + page if page else '/System/Applications/System Settings.app'], check=True, timeout=20)
    return f'Opened {asked} settings.' if page else 'Opened System Settings.'


def volume(name, level=None):
    """Change or tell the Mac's volume. Works without any permission, unlike the volume keys."""
    script = {'volume_up': 'set volume output muted false\nset volume output volume ((output volume of (get volume settings)) + 12)',
              'volume_down': 'set volume output volume ((output volume of (get volume settings)) - 12)',
              'set_volume': f'set volume output volume {int(level or 0)}\nset volume output muted {"true" if level == 0 else "false"}',
              'mute': 'set volume output muted true', 'unmute': 'set volume output muted false', 'volume_level': ''}[name]
    script += '\nset now to get volume settings\nreturn ((output volume of now) as text) & "|" & ((output muted of now) as text)'
    done = subprocess.run(['osascript', '-e', script], check=True, capture_output=True, text=True, timeout=10)
    now, _, muted = done.stdout.strip().partition('|')
    if not now.isdigit():  # Some speakers and TVs set their own volume.
        return 'Muted.' if name == 'mute' else 'This speaker’s volume can’t be changed from the Mac.'
    if name == 'mute':
        return 'Muted.'
    if name == 'unmute':
        return f'Sound is back on, at {now}%.'
    if name == 'volume_level':
        return f'The sound is muted. The volume is set to {now}%.' if muted == 'true' else f'The volume is at {now}%.'
    return {'volume_up': f'Turned it up to {now}%.', 'volume_down': f'Turned it down to {now}%.', 'set_volume': f'Volume set to {now}%.'}[name]


_library, _library_when = [], 0


def library():
    """[(name, artist, id)] of every song in the Music app, kept for ten minutes."""
    global _library, _library_when
    if _library and time.monotonic() - _library_when < 600:
        return _library
    script = '''tell application "Music"
set songNames to name of every track of library playlist 1
set songArtists to artist of every track of library playlist 1
set songIds to persistent ID of every track of library playlist 1
end tell
set AppleScript's text item delimiters to (character id 30)
return (songNames as text) & (character id 31) & (songArtists as text) & (character id 31) & (songIds as text)'''
    done = subprocess.run(['osascript', '-e', script], capture_output=True, text=True, timeout=60)
    if done.returncode:
        raise ValueError('I can’t control Music yet.' if '-1743' in done.stderr else 'Music didn’t answer.')
    names, artists, ids = (part.split('\x1e') for part in done.stdout.rstrip('\n').split('\x1f'))
    _library = list(zip(names, artists, ids)) if len(names) == len(artists) == len(ids) else []
    _library_when = time.monotonic()
    return _library


def find_song(asked, songs):
    """The song that fits what was said best: by name, by name and artist, or by artist. None if nothing fits."""
    wanted = re.sub(r"\b(?:the|a|song|songs|track|music|please|for me|by|from|movie|film|wala|vala|gaana|gana)\b", ' ', asked.lower())
    wanted = ' '.join(re.findall(r"[\w']+", wanted))
    if not wanted:
        return None
    def plain(text):
        return ' '.join(re.findall(r"[\w']+", re.sub(r'\(.*?\)|\[.*?\]', '', text.lower())))
    best, score = None, 0.0
    for song in songs:
        name, artist = plain(song[0]), plain(song[1])
        squashed, joined = wanted.replace(' ', ''), name.replace(' ', '')
        mark = max(difflib.SequenceMatcher(None, wanted, name).ratio(), difflib.SequenceMatcher(None, squashed, joined).ratio())
        if joined and (joined.startswith(squashed) or squashed.startswith(joined)) and min(len(joined), len(squashed)) >= 4:
            mark = max(mark, 0.9)
        if name and wanted.startswith(name + ' ') and len(name) >= 4:  # "tum tak arijit singh"
            mark = max(mark, 0.88)
        if any(len(word) > 3 and word in artist.split() for word in wanted.split()) and len(wanted.split()) <= 3:
            mark = max(mark, 0.75 if all(word in artist for word in wanted.split()) else 0)
        if mark > score:
            best, score = song, mark
    return best if score >= (0.72 if len(wanted) > 6 else 0.86) else None


class NotInLibrary(ValueError):
    def __init__(self, asked):
        super().__init__(f'{asked} isn’t in your music library.')
        self.asked = asked


def playlists():
    """Your own playlists and the ones added from Apple Music, with their exact names (some end in a space)."""
    script = 'tell application "Music" to set found to name of every playlist whose special kind is none\nset AppleScript\'s text item delimiters to (character id 30)\nreturn found as text'
    done = subprocess.run(['osascript', '-e', script], capture_output=True, text=True, timeout=30)
    return [name for name in done.stdout.rstrip('\n').split('\x1e') if name.strip() and name.strip() not in ('Library', 'Music', 'Music Videos')] if not done.returncode else []


def play_from_store(asked):
    """Play a song from the Apple Music catalogue: open its album, press the album's Play button, then skip to the song.
    Needs Voice Desk to be allowed to use Music. Music's own volume is at zero while it skips, so the first song isn't heard."""
    import json, urllib.parse, urllib.request
    import mac_screen as ms
    import mac_window
    from ApplicationServices import AXUIElementPerformAction
    query = urllib.parse.urlencode({'term': asked, 'entity': 'song', 'limit': 1, 'country': store_country()})
    with urllib.request.urlopen('https://itunes.apple.com/search?' + query, timeout=10) as reply:
        found = (json.load(reply).get('results') or [{}])[0]
    link = found.get('trackViewUrl', '')
    if not link.startswith('https://music.apple.com/'):
        raise NotInLibrary(asked)
    launch('music://' + link.removeprefix('https://'))
    music = dict(running()).get('Music')
    deadline = time.monotonic() + 12
    while music is None and time.monotonic() < deadline:
        time.sleep(0.3)
        music = dict(running()).get('Music')
    app = mac_window.allowed(int(music.processIdentifier()))  # Raises when Voice Desk may not use Music.
    button = None
    while button is None and time.monotonic() < deadline:
        time.sleep(0.4)
        waiting = list(ms.attribute(app, 'AXWindows') or [])[:1]
        for _ in range(6000):
            if not waiting:
                break
            element = waiting.pop(0)
            if ms.attribute(element, 'AXRole') == 'AXButton' and ms.attribute(element, 'AXIdentifier') == 'play':
                button = element
                break
            waiting.extend(ms.attribute(element, 'AXChildren') or [])
    if button is None:
        raise NotInLibrary(asked)
    def tell(script):
        return subprocess.run(['osascript', '-e', f'tell application "Music"\n{script}\nend tell'], capture_output=True, text=True, timeout=30).stdout.strip()
    volume = tell('return sound volume') or '100'
    tell('set sound volume to 0\nset shuffle enabled to false')
    try:
        if AXUIElementPerformAction(button, 'AXPress'):
            raise NotInLibrary(asked)
        wanted = re.sub(r'\W+', ' ', found.get('trackName', '')).lower().strip()
        same = lambda title: re.sub(r'\W+', ' ', re.sub(r'\s*[(\[].*', '', title)).lower().strip() == re.sub(r'\s*[(\[].*', '', wanted).strip() or re.sub(r'\W+', ' ', title).lower().strip() == wanted
        song, seen = '', []
        for _ in range(60):  # Wait for the album to start.
            song = tell('if player state is playing then return name of current track')
            if song:
                break
            time.sleep(0.15)
        time.sleep(0.8)  # Music ignores "next track" until its queue has loaded.
        while song and not same(song) and len(seen) < 30 and song not in seen[:-1]:
            seen.append(song)
            tell('next track')
            for _ in range(20):
                time.sleep(0.15)
                now = tell('return name of current track')
                if now and now != song:
                    break
            song = now
    finally:
        tell(f'set sound volume to {int(volume) if volume.isdigit() else 100}')
    name, artist = found.get('trackName', asked), re.split(r',| & ', found.get('artistName', ''))[0]
    if not same(song or ''):
        tell('pause')
        return f'I’ve started {found.get("collectionName", "the album")} in Apple Music, but couldn’t get to {name} itself.'
    return f'Playing {name} by {artist}.'


def search_store(asked):
    """Search Apple Music in the Music app, for a song that isn't in the library."""
    import urllib.parse
    launch(f'music://music.apple.com/{store_country().lower()}/search?' + urllib.parse.urlencode({'term': asked}))
    return f'{asked[:1].upper()}{asked[1:]} isn’t in your library, so I’ve searched for it in Apple Music.'


def show_in_store(asked):
    """Open the song's page in Apple Music. Apple lets only the owner start songs that aren't in their library."""
    import json, urllib.parse, urllib.request
    url = 'https://itunes.apple.com/search?' + urllib.parse.urlencode({'term': asked, 'entity': 'song', 'limit': 1, 'country': store_country()})
    with urllib.request.urlopen(url, timeout=10) as reply:
        found = json.load(reply).get('results', [])
    link = found[0].get('trackViewUrl', '') if found else ''
    if not link.startswith('https://music.apple.com/'):
        raise ValueError(f'I couldn’t find {asked} on Apple Music.')
    launch('music://' + link.removeprefix('https://'))
    return f'Here’s {found[0]["trackName"]} by {found[0]["artistName"]} in Apple Music. It isn’t in your library, so press play to start it.'


def store_country():
    from Foundation import NSLocale
    return str(NSLocale.currentLocale().countryCode() or 'US')


def music_playing():
    """Whether Music or Spotify is playing a song right now."""
    return 'playing' in player_states().values()


def has_spotify():
    return any(name == 'Spotify' for name in installed())


def spotify_play(asked):
    """Find a song in the Spotify app and start it. Pressing Play needs Voice Desk to be allowed to use Spotify."""
    import urllib.parse
    import mac_screen as ms
    import mac_window
    from ApplicationServices import AXUIElementPerformAction, AXUIElementSetAttributeValue
    if 'playing' == player_states().get('Music'):
        player('pause_music', 'Music')  # So two songs don't play at once.
    launch('spotify:search:' + urllib.parse.quote(asked))
    words = [word for word in re.findall(r'[a-z0-9]+', asked.lower()) if word not in ('the', 'a', 'song', 'by')]
    try:
        deadline = time.monotonic() + 12
        spotify = None
        while spotify is None and time.monotonic() < deadline:
            time.sleep(0.3)
            spotify = dict(running()).get('Spotify')
        app = mac_window.allowed(int(spotify.processIdentifier()))
        AXUIElementSetAttributeValue(app, 'AXManualAccessibility', True)  # Spotify shows its page to Accessibility only when asked.
        button = None
        while button is None and time.monotonic() < deadline:
            time.sleep(0.5)
            waiting = list(ms.attribute(app, 'AXWindows') or [])[:1]
            for _ in range(15000):
                if not waiting:
                    break
                element = waiting.pop(0)
                label = (mac_window.label(element) or '').lower()
                if ms.attribute(element, 'AXRole') == 'AXButton' and label.startswith('play ') and words and all(word in label for word in words[:2]):
                    button = element
                    break
                waiting.extend(ms.attribute(element, 'AXChildren') or [])
        if button is None or AXUIElementPerformAction(button, 'AXPress'):
            raise ValueError
        for _ in range(30):
            time.sleep(0.2)
            state = subprocess.run(['osascript', '-e', 'tell application "Spotify" to if player state is playing then return (name of current track) & "|" & (artist of current track)'],
                                   capture_output=True, text=True, timeout=20).stdout.strip()
            if state:
                song, _, artist = state.partition('|')
                return f'Playing {song} by {artist} on Spotify.'
    except Exception:
        pass
    return f'Here’s {asked} in Spotify. Press play on the top result.'


def spotify(name, asked=''):
    """Spotify commands, in the Spotify app."""
    if name == 'open_spotify':
        launch(installed()['Spotify'])
        return 'Opened Spotify.'
    if name in ('spotify_play', 'spotify_search'):
        if name == 'spotify_search':
            launch('spotify:search:' + __import__('urllib.parse').parse.quote(asked))
            return f'Here’s {asked} in Spotify.'
        return spotify_play(asked)
    if 'Spotify' not in dict(running()):
        launch(installed()['Spotify'])
        time.sleep(3)
    return player({'spotify_pause': 'pause_music', 'spotify_resume': 'resume_music', 'spotify_next': 'next_track', 'spotify_previous': 'previous_track'}[name], 'Spotify')


def playlist_asked(asked):
    """The playlist in "a song from my favourites" or "my Slow playlist"; None when no playlist is meant."""
    said = asked.lower().strip(' .!?')
    found = re.fullmatch(r"(?:(?:any |a |some |one )?(?:songs?|music|tracks?|something|anything) )?(?:from|in|off|out of|on) (?:my |the )?(.+?)(?: playlist| list)?", said) \
        or re.fullmatch(r"(?:my |the )(.+?) playlist|(?:my )?(favou?rites?|favou?rite songs|liked songs|loved songs)|my (playlists?)", said)
    if not found:
        return None
    name = next((group for group in found.groups() if group), '')
    return '' if name in ('playlist', 'playlists') else name


def play_music(asked=''):
    """Play a song or artist from the Music library, or carry on with the music when nothing is named."""
    if not asked.strip():
        script = '''tell application "Music"
if player state is paused then
play
else
set shuffle enabled to true
play library playlist 1
end if
delay 1
try
return (name of current track) & "|" & (artist of current track)
end try
return "|"
end tell'''
        args = []
    else:
        wanted = playlist_asked(asked)
        song = None if wanted else find_song(asked, library())
        if not song:
            names = playlists()
            playlist = find_song(wanted or asked, [(name.strip(), '', name) for name in names])
            if wanted and not playlist and re.fullmatch(r'(?:my |the )?(?:favou?rites?|liked|loved)(?: songs?| music)?', wanted):
                playlist = next(((name.strip(), '', name) for name in names if re.search(r'favou?rite|loved|liked', name, re.I)), None)
            if wanted in ('', 'playlist', 'playlists') and asked and not playlist and names:
                playlist = (names[0].strip(), '', names[0])
            if wanted is not None and not playlist:
                raise ValueError(f'I couldn’t find a playlist called {wanted}. Your playlists are {", ".join(names[:6])}.' if names else 'You don’t have any playlists in Music yet.')
            if playlist:
                done = subprocess.run(['osascript', '-e', 'on run argv\ntell application "Music"\nset shuffle enabled to true\nplay playlist (item 1 of argv)\nend tell\nend run', playlist[2]],
                                      capture_output=True, text=True, timeout=60)
                if not done.returncode:
                    return f'Playing your {playlist[0]} playlist.'
            raise NotInLibrary(asked)
        script = '''on run argv
tell application "Music" to play (first track of library playlist 1 whose persistent ID is (item 1 of argv))
return (item 2 of argv) & "|" & (item 3 of argv)
end run'''
        args = [song[2], song[0], song[1]]
    done = subprocess.run(['osascript', '-e', script, *args], capture_output=True, text=True, timeout=60)
    if done.returncode:
        raise ValueError('I can’t control Music yet.' if '-1743' in done.stderr else 'Music didn’t start playing.')
    song, _, artist = done.stdout.strip().partition('|')
    artist = re.split(r',| & ', artist)[0].strip()
    return f'Playing {song}' + (f' by {artist}' if artist else '') + '.' if song else 'Playing your music.'


def sound_makers():
    """Process ids that are sending out sound right now. Needs no permission."""
    import ctypes, struct
    audio = ctypes.cdll.LoadLibrary('/System/Library/Frameworks/CoreAudio.framework/CoreAudio')
    class Address(ctypes.Structure):
        _fields_ = [('selector', ctypes.c_uint32), ('scope', ctypes.c_uint32), ('element', ctypes.c_uint32)]
    def read(thing, selector, size):
        where, length, value = Address(struct.unpack('>I', selector.encode())[0], struct.unpack('>I', b'glob')[0], 0), ctypes.c_uint32(size), (ctypes.c_uint32 * (size // 4))()
        if audio.AudioObjectGetPropertyData(thing, ctypes.byref(where), 0, None, ctypes.byref(length), value):
            return []
        return list(value)[:length.value // 4]
    found = []
    for process in read(1, 'prs#', 4096):
        if (read(process, 'piro', 4) or [0])[0]:
            found += [ctypes.c_int32(pid).value for pid in read(process, 'ppid', 4)]
    return found


def parent_of(pid):
    done = subprocess.run(['ps', '-o', 'ppid=', '-p', str(pid)], capture_output=True, text=True, timeout=5)
    return int(done.stdout.strip() or 0)


def browser_playing(seconds=8):
    """Whether a web browser starts making sound within a few seconds.
    Chrome, Edge and Brave play sound from a helper process, so a helper counts for the browser that started it."""
    browsers = {int(app.processIdentifier()) for name, app in running() if name in BROWSERS or name == default_browser()}
    deadline = time.monotonic() + seconds
    while True:
        try:
            if any(pid in browsers or parent_of(pid) in browsers for pid in sound_makers()):
                return True
        except Exception:
            return False
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.5)


KEY_K = 40  # YouTube's play/pause key.


def front_browser():
    """The pid of the browser in front, or 0."""
    from AppKit import NSWorkspace
    front = NSWorkspace.sharedWorkspace().frontmostApplication()
    return int(front.processIdentifier()) if front and str(front.localizedName()) in (*BROWSERS, default_browser()) else 0


def press_k():
    """YouTube's play/pause key, to the browser in front. False when macOS doesn't allow key presses."""
    import mac_desktop
    if not front_browser() or not mac_desktop.keys_allowed():
        return False
    import Quartz
    for down in (True, False):
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, Quartz.CGEventCreateKeyboardEvent(None, KEY_K, down))
        time.sleep(0.03)
    return True


def start_browser_video(seconds=6):
    """Wait for the video that was just opened to make sound. Browsers often block autoplay;
    then press YouTube's K key once, if the browser is in front, and wait again."""
    if browser_playing(seconds):
        return True
    return press_k() and browser_playing(4)


# The label of YouTube's own play button: "Pause (k)", "Play (k)" or "Pause keyboard shortcut k".
VIDEO_BUTTON = re.compile(r'(pause|play)(?: \(k\)| keyboard shortcut k)?', re.I)


def video_button(pause):
    """Pause or carry on with the YouTube video in the browser, with YouTube's own button.
    This goes through Accessibility, so it works when macOS doesn't allow key presses."""
    import mac_window
    from ApplicationServices import AXUIElementPerformAction
    browsers = [(name, int(app.processIdentifier())) for name, app in running() if name in BROWSERS or name == default_browser()]
    if not browsers:
        raise ValueError('Nothing is playing. Open a song or a video first.')
    pid = front_browser() or browsers[0][1]
    try:
        window = mac_window.window_of(mac_window.allowed(pid))
        for role, element in mac_window.walk(window, 3.0, 8000):
            found = VIDEO_BUTTON.fullmatch(mac_window.label(element)) if role == 'AXButton' else None
            if not found:
                continue
            if (found[1].lower() == 'pause') != pause:  # The button shows what a press would do.
                return 'The video is already paused.' if pause else 'The video is already playing.'
            if AXUIElementPerformAction(element, 'AXPress'):
                break
            return 'Paused the video.' if pause else 'Playing the video again.'
    except ValueError:
        pass
    if browser_playing(0) == pause and press_k():  # K switches, so only press it when that does what was asked.
        return 'Paused the video.' if pause else 'Playing the video again.'
    raise ValueError('I couldn’t find the video’s play button. Click the video to ' + ('pause it.' if pause else 'play it.'))


def pause_or_resume(name, app=''):
    """Pause or carry on with Apple Music, Spotify or a YouTube video, whichever was asked for or is playing."""
    pause = name == 'pause_music'
    if app == 'YouTube':
        return video_button(pause)
    if app == 'Music' and not pause:
        return play_music('')  # Carries on with the song, or plays the library when nothing was playing.
    states = player_states()
    if app:
        return player(name, app)
    if pause and 'playing' not in states.values() and browser_playing(0):
        return video_button(True)
    if not states:
        return video_button(pause)
    return player(name)


def player_states():
    """What Music and Spotify are doing, for the ones that are open."""
    script = '''set found to ""
if application "Music" is running then tell application "Music" to set found to found & "Music=" & (player state as text) & ","
if application "Spotify" is running then tell application "Spotify" to set found to found & "Spotify=" & (player state as text) & ","
return found'''
    done = subprocess.run(['osascript', '-e', script], capture_output=True, text=True, timeout=20)
    return dict(item.split('=', 1) for item in done.stdout.strip().strip(',').split(',') if '=' in item)


def which_player(name, prefer=''):
    """The music app a play, pause or skip is meant for: the one playing, then the one paused, then the one asked for."""
    states = player_states()
    order = sorted(states, key=lambda app: app != prefer)
    for wanted in ('playing', 'paused'):
        for app in order:
            if states[app] == wanted and not (wanted == 'paused' and name == 'pause_music'):
                return app
    return prefer if prefer in states else next(iter(order), '')


def player(name, prefer=''):
    """Play, pause or skip in Music or Spotify, whichever is playing. macOS asks once whether Terminal may control it."""
    app = which_player(name, prefer)
    if not app:
        raise ValueError('Open Music or Spotify and play something first.')
    verb = {'play_pause': 'playpause', 'pause_music': 'pause', 'resume_music': 'play', 'next_track': 'next track', 'previous_track': 'previous track'}[name]
    script = f'''tell application "{app}"
{'' if name in ('play_pause', 'resume_music') else 'if player state is stopped then return "stopped"'}
{verb}
delay 0.8
if player state is stopped then return "stopped"
return (player state as text) & "|" & (name of current track)
end tell'''
    done = subprocess.run(['osascript', '-e', script], capture_output=True, text=True, timeout=60)
    if done.returncode:
        if '-1743' in done.stderr:
            raise ValueError(f'I can’t control {app} yet.')  # Terminal needs it allowed under Privacy & Security, Automation.
        raise ValueError(f'{app} didn’t react. Is a song playing?')
    state, _, song = done.stdout.strip().partition('|')
    if state == 'stopped':
        raise ValueError(f'Nothing is playing in {app} yet. Start a song first.')
    return f'Now playing {song}.' if state == 'playing' else 'Paused the music.'


# A friendly reason to open each app. Only ones that are installed are ever offered.
INVITES = {
    'Music': 'Shall I open Apple Music to lift your mood?', 'Notes': 'Shall I open Notes so you can jot something down?', 'Photos': 'Fancy a look through your photos?',
    'WhatsApp': 'Want me to open WhatsApp so you can catch up with friends?', 'Calendar': 'Shall I open your calendar to see what’s coming up?', 'Mail': 'Want me to open Mail so you can check your inbox?',
    'YouTube': 'Feel like watching something? I can open YouTube.', 'Maps': 'Going somewhere? I can open Maps for you.', 'Weather': 'Want me to open Weather before you head out?',
    'Prime Video': 'Movie time? I can open Prime Video for you.', 'Reminders': 'Shall I open Reminders so nothing slips your mind?', 'Calculator': 'Any sums to do? I can open Calculator.',
    'Podcasts': 'How about a podcast? I can open Podcasts.', 'Visual Studio Code': 'Ready to write some code? I can open Visual Studio Code.', 'Books': 'In the mood for a good book? I can open Books.',
    'FaceTime': 'Want to see a friendly face? I can open FaceTime.', 'Keynote': 'Got a presentation coming up? I can open Keynote.', 'Messages': 'Shall I open Messages so you can text someone?',
    'Voice Memos': 'Want to record a thought? I can open Voice Memos.', 'Photo Booth': 'How about a quick selfie? I can open Photo Booth.', 'News': 'Curious about the world? I can open News.',
    'Pages': 'Writing a longer document? I can open Pages.', 'Numbers': 'Need a spreadsheet? I can open Numbers.', 'Chess': 'Up for a game of chess? I can open it for you.', 'TV': 'Want to unwind with a show? I can open the TV app.',
    'Journal': 'Want to write about your day? I can open Journal.', 'Freeform': 'Got an idea to sketch? I can open Freeform.', 'Clock': 'Need a timer or an alarm? I can open Clock.', 'Stocks': 'Want to check the markets? I can open Stocks.',
    'zoom.us': 'Got a meeting? I can open Zoom for you.', 'GitHub Desktop': 'Want to check your code changes? I can open GitHub Desktop.', 'Spotify': 'Shall I put Spotify on for you?', 'Gmail': 'Want me to open Gmail so you can check your inbox?',
    'Docs': 'Got something to write up? I can open Google Docs.', 'Stickies': 'Need a quick sticky note? I can open Stickies.', 'Contacts': 'Looking for someone’s number? I can open Contacts.'}
# Things it can do besides opening apps. The ones for a window are only offered when it may use the window in front.
SKILLS = [('Need to focus? I can play some study music on YouTube.', 'play study music on YouTube'), ('Is there anything I should remind you about?', 'ask:remind'),
          ('Tired of typing? I can type what you say.', 'ask:type'), ('Looking for a file? I can open your Downloads.', 'open Downloads'), ('Want to hear what’s on your task list?', 'show my tasks'),
          ('Shall I open Spotify for some tunes?', 'open Spotify'), ('Want to tidy up? I can open your Desktop folder.', 'open Desktop'), ('Is it too quiet? I can turn the volume up.', 'volume up')]
WINDOW_SKILLS = [('Want this window on the left half of the screen?', 'snap left'), ('Hands full? I can scroll down for you.', 'scroll down'),
                 ('Want to click without the mouse? I can show the grid.', 'show grid'), ('Shall I select everything, so you can copy it?', 'select all')]
CHEERING = ['Music', 'Spotify', 'YouTube', 'Prime Video', 'Photos', 'Podcasts', 'TV']


def invitations(cheer=False, window=False):
    """[(friendly question, command)] for apps on this Mac, the everyday ones first. `cheer` is for someone who is tired, sad or bored."""
    import mac_screen
    apps, browser = installed(), default_browser()
    found = [(INVITES[name], 'open ' + {'zoom.us': 'Zoom'}.get(name, name)) for name in (CHEERING if cheer else INVITES) if name in apps]
    if cheer:
        return [SKILLS[0], *found] if not found else [found[0], SKILLS[0], *found[1:]]
    if not cheer:
        if browser in apps:
            found.insert(3, (f'Want to look something up? I can open {browser}.', f'open {browser}'))
        # The rest of what the owner installed, without system tools or anything it must not touch.
        found += [(f'Shall I open {name} for you?', f'open {name}') for name, path in sorted(apps.items())
                  if path.startswith('/Applications/') and '/Utilities/' not in path and name not in INVITES and name != browser and not mac_screen.unsafe(name)]
    # Take turns: an app, then something else it can do.
    mixed, skills = [], [*SKILLS[:4], *(WINDOW_SKILLS if window else []), *SKILLS[4:]]
    for place, idea in enumerate(found):
        mixed += [idea, *skills[place:place+1]]
    return mixed + skills[len(found):]


# A wish rather than a name: "I want to listen to music".
WISH = re.compile(r"(?:i(?:'d| would)? (?:want|need|like|wanna)|i have to|let's|let me|help me|can (?:you|we|i)|could you|please|start|launch|use|show me|time to)\b", re.I)


def choose(text, model, ask_model):
    """The installed app that fits a wish, picked by the AI from the real list, or ''."""
    if not model or 'cloud' in model.lower():
        return ''
    names = sorted(installed())
    schema = {'type': 'object', 'properties': {'app': {'type': 'string', 'enum': ['none', *names]}}, 'required': ['app']}
    prompt = (f'These apps are installed on a Mac: {", ".join(names)}.\nThe default web browser is {default_browser() or "Safari"}.\n'
              'Which one app does the person need for what they want to do? Answer "none" when no app clearly fits, or when they want information, a chat, or help with a text.')
    reply = ask_model('chat', {'model': model, 'stream': False, 'keep_alive': '30m', 'format': schema,
                               'messages': [{'role': 'system', 'content': prompt}, {'role': 'user', 'content': text}], 'options': {'temperature': 0, 'num_ctx': 4096, 'num_predict': 30}})
    name = json.loads(reply['message']['content']).get('app', '')
    return name if name in names else ''
