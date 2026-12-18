"""Windows and macOS controls. No LLM-generated shell, paths, scripts, or arbitrary hotkeys."""
import ctypes
import os
import re
import shutil
import subprocess
import sys
import time
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote_plus
from online import ONLINE_ACTIONS, QUERY_ACTIONS, parse_online, run_online
import mac_desktop as mac

SHORTCUTS = {
    'copy': ('ctrl', 'c'), 'paste': ('ctrl', 'v'), 'cut': ('ctrl', 'x'),
    'undo': ('ctrl', 'z'), 'redo': ('ctrl', 'y'), 'select_all': ('ctrl', 'a'),
    'save': ('ctrl', 's'), 'find': ('ctrl', 'f'), 'new_tab': ('ctrl', 't'),
    'close_tab': ('ctrl', 'w'), 'reopen_tab': ('ctrl', 'shift', 't'),
    'next_tab': ('ctrl', 'tab'), 'previous_tab': ('ctrl', 'shift', 'tab'),
    'address_bar': ('ctrl', 'l'), 'back': ('alt', 'left'), 'forward': ('alt', 'right'),
    'refresh': ('ctrl', 'r'), 'switch_window': ('alt', 'tab'),
    'close_window': ('alt', 'f4'), 'minimize': ('win', 'down'),
    'maximize': ('win', 'up'), 'show_desktop': ('win', 'd'),
    'snap_left': ('win', 'left'), 'snap_right': ('win', 'right'),
    'zoom_in': ('ctrl', '+'), 'zoom_out': ('ctrl', '-'), 'zoom_reset': ('ctrl', '0'),
}
KEYS = {'enter': 'enter', 'escape': 'esc', 'tab': 'tab', 'backspace': 'backspace',
        'space': 'space', 'up': 'up', 'down': 'down', 'left': 'left', 'right': 'right',
        'page_up': 'pageup', 'page_down': 'pagedown', 'home': 'home', 'end': 'end',
        'volume_up': 'volumeup', 'volume_down': 'volumedown', 'mute': 'volumemute',
        'play_pause': 'playpause', 'next_track': 'nexttrack', 'previous_track': 'prevtrack'}
UI_ACTIONS = {'show_grid', 'hide_grid', 'grid', 'confirm_action', 'cancel_action',
              'save_reminder', 'stop_listening', 'show_assistant'}
GLOBAL_ACTIONS = {'volume_up', 'volume_down', 'mute', 'play_pause', 'next_track',
                  'previous_track', 'open_app', 'website', 'web_search',
                  'lock', 'shutdown', 'restart', 'cancel_shutdown'} | ONLINE_ACTIONS
CONFIRM_ACTIONS = {'close_window', 'close_tab', 'lock', 'shutdown', 'restart'}
NAMES = set(SHORTCUTS) | set(KEYS) | UI_ACTIONS | GLOBAL_ACTIONS | {
    'type', 'click', 'double_click', 'right_click', 'scroll_up', 'scroll_down',
    'mouse_up', 'mouse_down', 'mouse_left', 'mouse_right'}
APP_EXES = {'notepad': 'notepad.exe', 'calculator': 'calc.exe', 'explorer': 'explorer.exe',
            'paint': 'mspaint.exe', 'edge': 'msedge.exe', 'word': 'WINWORD.EXE',
            'excel': 'EXCEL.EXE', 'powerpoint': 'POWERPNT.EXE', 'spotify': 'Spotify.exe',
            'vscode': 'Code.exe'}
ALIASES = {
    'switch window': 'switch_window', 'switch windows': 'switch_window',
    'next window': 'switch_window', 'close window': 'close_window',
    'minimize window': 'minimize', 'maximize window': 'maximize',
    'show desktop': 'show_desktop', 'snap left': 'snap_left', 'snap right': 'snap_right',
    'new tab': 'new_tab', 'open new tab': 'new_tab', 'close tab': 'close_tab',
    'reopen tab': 'reopen_tab', 'next tab': 'next_tab', 'previous tab': 'previous_tab',
    'address bar': 'address_bar', 'go back': 'back', 'go forward': 'forward',
    'select all': 'select_all', 'double click': 'double_click', 'right click': 'right_click',
    'scroll up': 'scroll_up', 'scroll down': 'scroll_down',
    'volume up': 'volume_up', 'volume down': 'volume_down', 'mute volume': 'mute',
    'pause music': 'play_pause', 'resume music': 'play_pause', 'play pause': 'play_pause',
    'next track': 'next_track', 'previous track': 'previous_track',
    'show grid': 'show_grid', 'hide grid': 'hide_grid',
    'confirm action': 'confirm_action', 'cancel action': 'cancel_action',
    'save reminder': 'save_reminder', 'stop listening': 'stop_listening',
    'show assistant': 'show_assistant', 'lock computer': 'lock',
    'shut down computer': 'shutdown', 'shutdown computer': 'shutdown',
    'restart computer': 'restart', 'cancel shutdown': 'cancel_shutdown',
}
APP_ALIASES = {'file explorer': 'explorer', 'visual studio code': 'vscode',
               'google chrome': 'chrome', 'microsoft edge': 'edge',
               'microsoft word': 'word', 'microsoft excel': 'excel',
               'power point': 'powerpoint', 'spotify app': 'spotify',
               'textedit': 'notepad', 'finder': 'explorer'}
WORDS = dict(zip('one two three four five six seven eight nine ten'.split(), range(1, 11)))


@dataclass(frozen=True)
class Command:
    name: str
    value: str = ''


def validate(command):
    if command.name not in NAMES or not isinstance(command.value, str):
        raise ValueError('Unsupported desktop command.')
    if len(command.value) > 500:
        raise ValueError('Use a shorter command or dictation segment.')
    if command.name == 'type':
        if not command.value or any(ord(c) < 32 or ord(c) > 126 for c in command.value):
            raise ValueError('This version types printable English text only; say Enter separately.')
    elif command.name == 'open_app':
        if not re.fullmatch(r'[a-z][a-z0-9 _-]{0,39}', command.value):
            raise ValueError('Use a configured application name.')
    elif command.name == 'website' or command.name in QUERY_ACTIONS:
        if not command.value.strip() or any(ord(c) < 32 for c in command.value):
            raise ValueError('Specify a website or search phrase.')
        if command.name == 'website' and not re.fullmatch(
                r'(?=.{1,253}$)(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+[a-zA-Z]{2,63}', command.value):
            raise ValueError('Say a domain such as wikipedia.org, without a path or URL scheme.')
    elif command.name == 'grid':
        if command.value not in list('123456789'):
            raise ValueError('Grid numbers are 1 to 9.')
    elif command.name.startswith(('mouse_', 'scroll_')):
        if command.value and (not command.value.isdigit() or not 1 <= int(command.value) <= 500):
            raise ValueError('Movement must be between 1 and 500.')
    elif command.value:
        raise ValueError('Unexpected argument for desktop command.')
    return command


def fast_command(text):
    """Exact control phrases bypass Ollama; literal dictation is never rewritten by it."""
    raw = text.strip()
    lower = raw.lower().rstrip('.!?').strip()
    if lower.startswith('type '):
        return validate(Command('type', raw[5:].strip()))
    online = parse_online(raw)
    if online:
        return validate(Command(*online))
    if lower in ALIASES:
        return Command(ALIASES[lower])
    simple = lower.replace(' ', '_')
    if simple in NAMES - ({'type', 'open_app', 'website', 'grid'} | QUERY_ACTIONS):
        return Command(simple)
    if lower.startswith('press '):
        key = lower[6:].replace(' ', '_')
        if key in KEYS:
            return Command(key)
    match = re.fullmatch(r'(grid|scroll up|scroll down|mouse up|mouse down|mouse left|mouse right) (\d+|one|two|three|four|five|six|seven|eight|nine|ten)', lower)
    if match:
        number = str(WORDS.get(match[2], match[2]))
        return validate(Command(match[1].replace(' ', '_'), number))
    for prefix, name in [('open website ', 'website'), ('search web for ', 'web_search')]:
        if lower.startswith(prefix):
            return validate(Command(name, raw[len(prefix):].strip().rstrip('.')))
    if lower.startswith('open '):
        app = lower[5:]
        app = APP_ALIASES.get(app, app)
        if app in set(APP_EXES) | set(mac.MAC_APPS):
            return Command('open_app', app)
    return None


def wake_command(text, wake='assistant'):
    # Require the wake phrase at the start, not somewhere in TV audio or dictation.
    match = re.match(r'^\s*' + re.escape(wake) + r'\b[\s,.:;!?-]*(.*)$', text, re.I)
    return match[1].strip() if match else None


def grid_cell(bounds, number):
    x0, y0, x1, y1 = bounds
    row, col = divmod(int(number) - 1, 3)
    return (x0 + (x1-x0)*col/3, y0 + (y1-y0)*row/3,
            x0 + (x1-x0)*(col+1)/3, y0 + (y1-y0)*(row+1)/3)


class Desktop:
    def __init__(self, config):
        self.config = config

    def foreground(self):
        if sys.platform == 'darwin':
            return mac.frontmost()
        if sys.platform != 'win32':
            return 0
        api = ctypes.windll.user32
        api.GetForegroundWindow.restype = ctypes.c_void_p
        return api.GetForegroundWindow() or 0

    def is_ours(self, hwnd):
        if sys.platform == 'darwin':
            return mac.is_ours(hwnd)
        if sys.platform != 'win32' or not hwnd:
            return False
        pid = ctypes.c_ulong()
        ctypes.windll.user32.GetWindowThreadProcessId(ctypes.c_void_p(hwnd), ctypes.byref(pid))
        return pid.value == os.getpid()

    def title(self, hwnd):
        if hwnd and sys.platform == 'darwin':
            return mac.app_name(hwnd)
        if not hwnd or sys.platform != 'win32':
            return 'unknown window'
        buf = ctypes.create_unicode_buffer(512)
        ctypes.windll.user32.GetWindowTextW(ctypes.c_void_p(hwnd), buf, 512)
        return buf.value or 'untitled window'

    def focus(self, target):
        if not target or self.is_ours(target):
            raise ValueError('First select the app you want to control, then speak a command.')
        current = self.foreground()
        if current != target:
            if current and not self.is_ours(current):
                raise ValueError('The active window changed while processing. Repeat the command in the intended app.')
            if sys.platform == 'darwin':
                mac.activate(target)
            else:
                api = ctypes.windll.user32
                if not api.IsWindow(ctypes.c_void_p(target)):
                    raise ValueError('The target window has closed.')
                if api.IsIconic(ctypes.c_void_p(target)):
                    api.ShowWindow(ctypes.c_void_p(target), 9)
                api.SetForegroundWindow(ctypes.c_void_p(target))
            for _ in range(10):
                time.sleep(0.1)
                if self.foreground() == target:
                    break
            else:
                raise ValueError('The system blocked focus restoration. Select the intended app and try hands-free mode.')

    def open_app(self, name):
        if sys.platform == 'darwin':
            return mac.open_app(name, self.config)
        if name == 'chrome':
            from core import chrome_path
            path = chrome_path(self.config)
        elif name in self.config.get('applications', {}):
            # Trusted local config, never model-generated paths/arguments.
            path = self.config['applications'][name]
        elif name in APP_EXES:
            filename = APP_EXES[name]
            path = shutil.which(filename)
            if not path:
                import winreg
                for hive in [winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE]:
                    for access in [winreg.KEY_READ, winreg.KEY_READ | winreg.KEY_WOW64_32KEY]:
                        try:
                            key_path = 'Software\\Microsoft\\Windows\\CurrentVersion\\App Paths\\' + filename
                            with winreg.OpenKey(hive, key_path, 0, access) as key:
                                path = winreg.QueryValueEx(key, '')[0].strip('"')
                            break
                        except OSError:
                            pass
                    if path:
                        break
        else:
            path = None
        if not path or not Path(path).is_file() or Path(path).suffix.lower() != '.exe':
            raise ValueError(f'App {name} not found. Add its full .exe path under applications in config.json.')
        subprocess.Popen([str(path)])

    def execute(self, command, target=0, confirmed=False, cancel_event=None):
        validate(command)
        if cancel_event and cancel_event.is_set():
            raise ValueError('Command cancelled.')
        name, value = command.name, command.value
        if name in UI_ACTIONS:
            raise ValueError('This command belongs to the assistant interface.')
        if name in CONFIRM_ACTIONS and not confirmed:
            raise ValueError('This action needs a pending confirmation.')
        if name in ONLINE_ACTIONS:
            return run_online(name, value, self.config, cancel_event)
        if sys.platform not in ('win32', 'darwin'):
            raise ValueError('Desktop controls in this version require Windows or macOS.')
        if name not in GLOBAL_ACTIONS and not (sys.platform == 'darwin' and name == 'show_desktop'):
            self.focus(target)
        if sys.platform == 'darwin':
            return self.execute_mac(command, target, cancel_event)
        if name == 'open_app':
            self.open_app(value)
        elif name == 'website':
            if not self.config.get('allow_web', False):
                raise ValueError('Web browsing is disabled. Enable allow_web in config.json to use it online.')
            url = 'https://' + value
            if not webbrowser.open(url, new=2):
                raise ValueError('Could not open your browser.')
        elif name == 'lock':
            ctypes.windll.user32.LockWorkStation()
        elif name in ['shutdown', 'restart', 'cancel_shutdown']:
            exe = str(Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32/shutdown.exe')
            # A positive Windows shutdown timeout implies /f. Use zero, without /f.
            args = ['/a'] if name == 'cancel_shutdown' else ['/s' if name == 'shutdown' else '/r', '/t', '0']
            subprocess.run([exe, *args], check=True, capture_output=True)
        elif name in ['minimize', 'maximize']:
            ctypes.windll.user32.ShowWindow(ctypes.c_void_p(target), 6 if name == 'minimize' else 3)
        else:
            self.pointer_and_keys(name, value, target, cancel_event, SHORTCUTS)
        return self.done(name, value)

    @staticmethod
    def done(name, value):
        if name in ['shutdown', 'restart']:
            return 'Requested immediate ' + name + '. Open apps may ask you to save your work.'
        return 'Done: ' + name.replace('_', ' ') + (f' {value}' if name != 'type' and value else '')

    def execute_mac(self, command, target, cancel_event=None):
        name, value = command.name, command.value
        if name == 'open_app':
            self.open_app(value)
        elif name == 'website':
            if not self.config.get('allow_web', False):
                raise ValueError('Web browsing is disabled. Enable allow_web in config.json to use it online.')
            if not webbrowser.open('https://' + value, new=2):
                raise ValueError('Could not open your browser.')
        elif name == 'lock':
            mac.lock()
        elif name in ['shutdown', 'restart', 'cancel_shutdown']:
            mac.power(name)
        elif name in mac.MEDIA_KEYS:
            mac.media_key(name)
        elif name in mac.WINDOW_ACTIONS:
            mac.window_action(name, target)
        else:
            mac.require_accessibility()
            self.pointer_and_keys(name, value, target, cancel_event, mac.MAC_SHORTCUTS)
        return self.done(name, value)

    def pointer_and_keys(self, name, value, target, cancel_event, shortcuts):
        import pyautogui as pg
        pg.FAILSAFE = True
        pg.PAUSE = 0.1
        # PyAutoGUI drops Shift on macOS ("Hello" → "hello"), so type Unicode there.
        write = (lambda text: (pg.failSafeCheck(), mac.type_text(text))) if sys.platform == 'darwin' \
            else (lambda text: pg.write(text, interval=0.02))
        if name in shortcuts:
            pg.hotkey(*shortcuts[name], interval=0.05)
        elif name in KEYS:
            pg.press(KEYS[name])
        elif name == 'type':
            # Chunk typing so corner fail-safe is checked throughout a long sentence.
            for offset in range(0, len(value), 20):
                if cancel_event and cancel_event.is_set():
                    raise ValueError('Dictation cancelled.')
                if self.foreground() != target:
                    raise ValueError('Window changed during dictation; stopped typing.')
                write(value[offset:offset+20])
        elif name in ['click', 'double_click', 'right_click']:
            pg.click(clicks=2 if name == 'double_click' else 1,
                     button='right' if name == 'right_click' else 'left', interval=0.12)
        elif name.startswith('scroll_'):
            pg.scroll(min(int(value or 5), 30) * (1 if name == 'scroll_up' else -1))
        elif name.startswith('mouse_'):
            amount = int(value or 100)
            dx, dy = {'mouse_left': (-amount, 0), 'mouse_right': (amount, 0),
                      'mouse_up': (0, -amount), 'mouse_down': (0, amount)}[name]
            pos = pg.position()
            width, height = pg.size()
            pg.moveTo(max(1, min(width-2, pos.x+dx)), max(1, min(height-2, pos.y+dy)), 0.2)
        else:
            raise ValueError('This command is not available on this computer.')
