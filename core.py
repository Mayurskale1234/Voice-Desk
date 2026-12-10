"""Small, inspectable core: local model -> validated intent -> fixed actions."""
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import urllib.request
import webbrowser
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ACTIONS = ['add_task', 'list_tasks', 'open_folder', 'chrome_tab', 'play_youtube',
           'play_local', 'help', 'desktop']
FIELDS = ['action', 'title', 'date', 'time', 'delay_minutes', 'query', 'folder', 'message']
SCHEMA = {
    'type': 'object', 'additionalProperties': False, 'required': FIELDS,
    'properties': {
        'action': {'type': 'string', 'enum': ACTIONS},
        **{k: {'type': 'string'} for k in ['title', 'date', 'time', 'query', 'folder', 'message']},
        'delay_minutes': {'type': 'integer', 'minimum': 0, 'maximum': 525600},
    },
}


def validate_intent(data):
    if not isinstance(data, dict) or set(data) != set(FIELDS):
        raise ValueError('The model returned an invalid command. Please rephrase.')
    if data['action'] not in ACTIONS:
        raise ValueError('Unsupported action.')
    for key in FIELDS:
        if key == 'delay_minutes':
            if type(data[key]) is not int or not 0 <= data[key] <= 525600:
                raise ValueError('Invalid reminder delay.')
        elif not isinstance(data[key], str) or len(data[key]) > 500:
            raise ValueError('Invalid command text.')
    if data['action'] == 'add_task' and not data['title'].strip():
        raise ValueError('Please say what you want to be reminded about.')
    if data['action'] == 'open_folder' and data['folder'] not in ['Documents', 'Downloads', 'Desktop', 'Music']:
        raise ValueError('Supported folders: Documents, Downloads, Desktop and Music.')
    if data['action'] in ['play_youtube', 'play_local'] and not data['query'].strip():
        raise ValueError('Please include a song name.')
    if data['action'] == 'desktop':
        from desktop import Command, validate
        if data['query'] in {'type', 'confirm_action', 'cancel_action', 'save_reminder'}:
            raise ValueError('Use the exact voice phrase for typing or confirmation.')
        validate(Command(data['query'], data['title']))
    return data


def resolve_due(intent, now=None):
    """OS local wall time; explicit dates must be future, bare times use next occurrence."""
    now = now or datetime.now()
    delay = intent['delay_minutes']
    if delay:
        if intent['date'] or intent['time']:
            raise ValueError('The model mixed a delay and a clock time. Please rephrase.')
        return now + timedelta(minutes=delay)
    clock = intent['time']
    if not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', clock):
        raise ValueError('Please include a clear time, such as 5 pm or in 2 minutes.')
    day = intent['date']
    if day and not re.fullmatch(r'\d{4}-\d{2}-\d{2}', day):
        raise ValueError('Invalid date. Please say the date again.')
    due = datetime.fromisoformat(f'{day or now.date().isoformat()}T{clock}')
    if due <= now:
        if day:
            raise ValueError('That date and time have passed. Please choose a future time.')
        due += timedelta(days=1)
    return due


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError('Local Ollama API must not redirect requests.')


def ollama_api(route, body=None):
    # Fixed loopback endpoint; no proxies and no redirects to external services.
    payload = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request('http://127.0.0.1:11434/api/' + route,
                                     data=payload, headers={'Content-Type': 'application/json'})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with opener.open(request, timeout=120) as response:
        return json.load(response)


def parse_command(text, model):
    if not model:
        raise ValueError('Set ollama_model in config.json to a local model from ollama list.')
    if 'cloud' in model.lower():
        raise ValueError('Select a downloaded local model, not a cloud model.')
    info = ollama_api('show', {'model': model})
    if info.get('remote_host') or info.get('remote_model'):
        raise ValueError('This model uses a remote service. Select a local model.')
    now = datetime.now()
    from desktop import NAMES
    desktop_names = sorted(NAMES - {'confirm_action', 'cancel_action', 'save_reminder', 'type'})
    prompt = f'''You classify one English request for a student laptop assistant.
Return only a JSON object matching this schema: {json.dumps(SCHEMA)}
Current laptop local date/time: {now.isoformat(timespec="seconds")}; weekday: {now:%A}.
Never generate code, shell commands, file paths or URLs. Use only the allowed actions.
Unused strings MUST be empty and unused delay_minutes MUST be 0.
add_task: title contains only the task; time is 24-hour HH:MM. date is YYYY-MM-DD.
If the user does not specify a date, leave date empty. For explicit today/tomorrow/weekday,
resolve the date using the current date above. For 'in N minutes/hours', use delay_minutes,
leaving date and time empty. Never invent a missing time.
If ambiguous AM/PM, multiple tasks, recurrence, or unsupported actions, return help and
a short message asking the user to clarify or explaining that only one-time reminders work.
list_tasks: show tasks. chrome_tab: open a new Chrome tab.
open_folder: folder must be Documents, Downloads, Desktop or Music.
play_youtube: query is the requested song or search phrase, without a URL.
play_local: query is a local song name.
help: use for questions and unsupported commands; message is a short helpful explanation.
desktop: query MUST be one of these exact operation names: {desktop_names}.
title is empty except: open_app -> a lowercase app name (e.g. notepad, chrome, word);
website -> a bare domain such as wikipedia.org; web_search -> a search phrase;
youtube_search or spotify_search -> a search phrase; youtube_play or spotify_play ->
song/video title, preferably with artist. open_google, open_youtube, open_spotify -> empty title.
spotify_pause, spotify_resume, spotify_next, spotify_previous, spotify_devices -> empty title.
Google searches use web_search. Searching is distinct from playing: never use a play
operation when the user only asked to search. Service commands may need internet.
grid -> digit 1 through 9; mouse/scroll movement -> an optional number as a string.
Never output type, confirm_action, cancel_action or save_reminder operations; these
are handled only by exact user phrases. If asked to dictate, explain to start with 'type'.
Never invent coordinates, generate executable text, or claim you can see the screen.
For named buttons, suggest 'show grid', then 'grid five', then 'click'.
Example: add maths homework at 5 pm -> action add_task, title maths homework,
time 17:00, date empty, delay_minutes 0.
Example: remind me to stretch in 2 minutes -> action add_task, title stretch,
delay_minutes 2, date and time empty.'''
    response = ollama_api('chat', {'model': model, 'stream': False, 'format': SCHEMA,
        'messages': [{'role': 'system', 'content': prompt}, {'role': 'user', 'content': text}],
        'options': {'temperature': 0, 'num_ctx': 4096}, 'keep_alive': '10m'})
    return validate_intent(json.loads(response['message']['content']))


class TaskStore:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.execute('''CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY, title TEXT NOT NULL, due REAL NOT NULL,
            state TEXT NOT NULL DEFAULT 'pending')''')
        self.db.commit()

    def add(self, title, due):
        with self.db:
            return self.db.execute('INSERT INTO tasks(title,due) VALUES (?,?)',
                                   (title, due.timestamp())).lastrowid

    def all(self):
        return self.db.execute('SELECT * FROM tasks ORDER BY due').fetchall()

    def due(self, now=None):
        return self.db.execute("SELECT * FROM tasks WHERE state='pending' AND due<=? ORDER BY due",
                               ((now or datetime.now()).timestamp(),)).fetchall()

    def mark(self, task_id, state):
        if state not in ['notified', 'cancelled']:
            raise ValueError('Invalid task state')
        with self.db:
            self.db.execute('UPDATE tasks SET state=? WHERE id=?', (state, task_id))


def folder_path(name, config):
    configured = config.get('folders', {}).get(name)
    if configured:
        path = Path(configured).expanduser()
    elif sys.platform == 'win32':
        # Reads Windows redirected known-folder paths, including OneDrive Documents.
        import winreg
        value = {'Documents': 'Personal', 'Desktop': 'Desktop', 'Music': 'My Music',
                 'Downloads': '{374DE290-123F-4565-9164-39C4925E467B}'}[name]
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                    r'Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders') as key:
                path = Path(os.path.expandvars(winreg.QueryValueEx(key, value)[0]))
        except OSError:
            path = Path.home() / name
    else:
        path = Path.home() / name
    if not path.is_dir():
        raise ValueError(f'{name} folder not found. Set its location in config.json.')
    return path


def open_path(path):
    if sys.platform == 'win32':
        os.startfile(str(path))
    else:
        subprocess.Popen(['open' if sys.platform == 'darwin' else 'xdg-open', str(path)])


def chrome_path(config):
    if config.get('chrome_path'):
        path = Path(config['chrome_path']).expanduser()
        if path.is_file():
            return str(path)
        raise ValueError('chrome_path in config.json does not exist.')
    for command in ['google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser']:
        if shutil.which(command):
            return shutil.which(command)
    candidates = [Path('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')]
    for env in ['PROGRAMFILES', 'PROGRAMFILES(X86)', 'LOCALAPPDATA']:
        if os.environ.get(env):
            candidates.append(Path(os.environ[env]) / 'Google/Chrome/Application/chrome.exe')
    for path in candidates:
        if path.is_file():
            return str(path)
    raise ValueError('Chrome not found. Set chrome_path in config.json.')


def run_action(intent, config):
    validate_intent(intent)
    action = intent['action']
    if action == 'chrome_tab':
        subprocess.Popen([chrome_path(config), 'about:blank'])
        return 'Requested a blank Chrome tab.'
    if action == 'open_folder':
        open_path(folder_path(intent['folder'], config))
        return f"Opened {intent['folder']}."
    if action == 'play_local':
        query = intent['query'].casefold()
        matches = sorted(p for p in folder_path('Music', config).iterdir()
            if p.is_file() and p.suffix.lower() in ['.mp3', '.wav', '.m4a', '.flac', '.ogg']
            and query in p.stem.casefold())
        if len(matches) != 1:
            raise ValueError('Use a song name matching exactly one audio file directly in your Music folder.')
        open_path(matches[0])
        return f'Opened {matches[0].name} in your music player.'
    if action == 'play_youtube':
        if not config.get('allow_youtube', False):
            return 'YouTube is disabled in offline mode. Enable allow_youtube in config.json to use it online.'
        from online import run_online
        return run_online('youtube_play', intent['query'], config)
    raise ValueError('This action is handled by the task interface.')
