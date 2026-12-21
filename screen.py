"""Read what is on screen, and move the real mouse and keyboard.

Reading uses Windows UI Automation, the service screen readers use. It gives the name, kind and
exact position of each control, so nothing has to guess from a picture. No screenshot is taken.
"""
import ctypes
import ctypes.wintypes
import re
import sys
import threading
import time
from dataclasses import dataclass, field

KINDS = {50000: 'button', 50002: 'checkbox', 50003: 'dropdown', 50004: 'text box', 50005: 'link', 50007: 'list item',
         50009: 'menu', 50011: 'menu item', 50013: 'option', 50015: 'slider', 50016: 'number box', 50019: 'tab', 50020: 'text',
         50024: 'tree item', 50028: 'row', 50029: 'cell', 50030: 'document', 50031: 'split button', 50035: 'heading'}
USEFUL = set(KINDS) - {50009}
NAME, KIND, RECT, ENABLED, OFFSCREEN, PASSWORD, FOCUSED, VALUE, SELECTED, TOGGLED, PID, READONLY, FOCUSABLE = (
    30005, 30003, 30001, 30010, 30022, 30019, 30008, 30045, 30079, 30086, 30002, 30046, 30009)


@dataclass
class Element:
    id: int
    kind: str
    name: str
    box: tuple      # left, top, right, bottom in screen pixels
    value: str = ''
    password: bool = False
    focused: bool = False
    chosen: bool = False
    editable: bool = False

    @property
    def middle(self):
        return (self.box[0] + self.box[2]) // 2, (self.box[1] + self.box[3]) // 2

    def line(self):
        text = f'[{self.id}] {self.kind} "{self.name[:70]}"'
        if self.password:
            return text + ' (password, hidden)'
        if self.value and self.value != self.name:
            text += f' contains "{self.value[:80]}"'
        return text + (' (selected)' if self.chosen else '') + (' (cursor is here)' if self.focused else '')


@dataclass
class Screen:
    handle: int
    title: str
    app: str
    elements: list = field(default_factory=list)
    sensitive: bool = False

    def find(self, number):
        return next((e for e in self.elements if e.id == number), None)

    @property
    def focused(self):
        return next((e for e in self.elements if e.focused), None)

    def text(self):
        return '\n'.join(e.line() for e in self.elements)


_local = threading.local()


def automation():
    """The UI Automation service. Each thread that uses it must have called start_thread()."""
    if getattr(_local, 'service', None) is None:
        import comtypes.client
        comtypes.client.GetModule('UIAutomationCore.dll')
        from comtypes.gen import UIAutomationClient as api
        _local.service = comtypes.client.CreateObject('{e22ad333-b25f-460c-83d0-0581107395c9}', interface=api.IUIAutomation)
    return _local.service


def start_thread():
    if sys.platform == 'darwin':
        import mac_desktop
        return mac_desktop.require_accessibility()
    import comtypes
    comtypes.CoInitialize()
    _local.service = None


def clean(text):
    return re.sub(r'\s+', ' ', str(text or '')).strip()


def read(handle, title='', app='', limit=150):
    """The controls you can see in one window, top to bottom."""
    service = automation()
    cache = service.CreateCacheRequest()
    for prop in (NAME, KIND, RECT, ENABLED, OFFSCREEN, PASSWORD, FOCUSED, VALUE, SELECTED, TOGGLED, READONLY, FOCUSABLE):
        cache.AddProperty(prop)
    visible = service.CreateAndCondition(service.CreatePropertyCondition(OFFSCREEN, False), service.ControlViewCondition)
    root = service.ElementFromHandle(handle)
    found = root.FindAllBuildCache(4, visible, cache)  # 4: everything below this window
    window = ctypes.wintypes.RECT()
    ctypes.windll.user32.GetWindowRect(ctypes.c_void_p(handle), ctypes.byref(window))
    rows, seen = [], set()
    for index in range(min(found.Length, 3000)):
        item = found.GetElement(index)
        kind = item.GetCachedPropertyValue(KIND)
        if kind not in USEFUL or not item.GetCachedPropertyValue(ENABLED):
            continue
        left, top, width, height = item.GetCachedPropertyValue(RECT)
        box = (max(int(left), window.left), max(int(top), window.top), min(int(left + width), window.right), min(int(top + height), window.bottom))
        if box[2] - box[0] < 4 or box[3] - box[1] < 4:
            continue
        password = bool(item.GetCachedPropertyValue(PASSWORD))
        name, value = clean(item.GetCachedPropertyValue(NAME)), '' if password else clean(item.GetCachedPropertyValue(VALUE))
        editable = kind in (50004, 50030, 50003, 50016) and not bool(item.GetCachedPropertyValue(READONLY)) and bool(item.GetCachedPropertyValue(FOCUSABLE))
        if not name and not value and not editable:
            continue
        if kind in (50020, 50035) and any(name and name in other for other in seen):
            continue  # A button's own label is listed again as text.
        seen.add(name)
        rows.append(Element(0, KINDS[kind], name, box, value, password, bool(item.GetCachedPropertyValue(FOCUSED)),
                            item.GetCachedPropertyValue(SELECTED) is True or item.GetCachedPropertyValue(TOGGLED) == 1, editable))
    if len(rows) > limit:  # Too much to send for every step: drop plain text first, never controls.
        spare = len(rows) - limit
        keep = []
        for row in reversed(rows):
            if spare and row.kind in ('text', 'heading', 'cell') and not row.focused:
                spare -= 1
            else:
                keep.append(row)
        rows = keep[::-1][:limit]
    for number, row in enumerate(rows, 1):
        row.id = number
    return Screen(handle, title, app, rows)


# ---- mouse and keyboard --------------------------------------------------

def mouse():
    import pyautogui as pg
    pg.FAILSAFE, pg.PAUSE = True, 0.05
    return pg


class KeyInput(ctypes.Structure):
    _fields_ = [('vk', ctypes.c_ushort), ('scan', ctypes.c_ushort), ('flags', ctypes.c_ulong), ('time', ctypes.c_ulong),
                ('extra', ctypes.c_size_t)]


class Input(ctypes.Structure):
    class Body(ctypes.Union):
        _fields_ = [('key', KeyInput), ('space', ctypes.c_byte * 32)]
    _fields_ = [('type', ctypes.c_ulong), ('body', Body)]


LETTER_GAP = 0.025  # Any faster and Windows 11 Notepad drops and repeats letters.


def send_letter(letter):
    for unit in memoryview(letter.encode('utf-16-le')).cast('H'):
        for flags in (0x4, 0x4 | 0x2):
            event = Input(type=1)
            event.body.key = KeyInput(0, unit, flags, 0, 0)
            ctypes.windll.user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(Input))


def type_text(text, keep_going=lambda: True):
    """Type any characters, including other languages. Stops between letters when asked to."""
    for letter in text:
        if not keep_going():
            return False
        send_letter(letter)
        time.sleep(LETTER_GAP)
    return True


def put_text(text, keep_going=lambda: True):
    """Text in where the cursor is. Pasted, because some apps (Windows 11 Notepad) garble letters sent one by one;
    typed instead when a picture or files are copied, since those can't be put back afterwards."""
    if not text:
        return True
    if not keep_going():
        return False
    return paste(text) or type_text(text, keep_going)


def type_counted(text, keep_going):
    """The same, but returns how many letters were typed."""
    for number, letter in enumerate(text):
        if not keep_going():
            return number
        send_letter(letter)
        time.sleep(LETTER_GAP)
    return len(text)


def paste(text):
    """Put a long text in at once, then give back what the owner had copied. False if that would lose it."""
    import win32clipboard as board
    import win32con

    def opened():
        for _ in range(10):  # Another program may be using the clipboard for a moment.
            try:
                board.OpenClipboard()
                return True
            except Exception:
                time.sleep(0.05)
        return False
    if not opened():
        return False
    try:
        formats, number = [], 0
        while number := board.EnumClipboardFormats(number):
            formats.append(number)
        had_text = win32con.CF_UNICODETEXT in formats
        if formats and not had_text or win32con.CF_HDROP in formats or win32con.CF_DIB in formats:
            return False  # A picture or files are copied, and those can't be put back reliably.
        copied = board.GetClipboardData(win32con.CF_UNICODETEXT) if had_text else None
        board.EmptyClipboard()
        board.SetClipboardText(text.replace('\n', '\r\n'), win32con.CF_UNICODETEXT)
        # Keep it out of the Windows clipboard history.
        board.SetClipboardData(board.RegisterClipboardFormat('ExcludeClipboardContentFromMonitorProcessing'), b'\0')
    finally:
        board.CloseClipboard()
    mark = board.GetClipboardSequenceNumber()
    mouse().hotkey('ctrl', 'v')
    time.sleep(1.0)  # The app reads the clipboard a moment after the keys.
    if board.GetClipboardSequenceNumber() == mark and opened():
        try:
            board.EmptyClipboard()
            if copied is not None:
                board.SetClipboardText(copied, win32con.CF_UNICODETEXT)
        finally:
            board.CloseClipboard()
    return True
