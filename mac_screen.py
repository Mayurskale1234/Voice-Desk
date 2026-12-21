"""The macOS side of writer.py: find the text box with the cursor or start a new note, and write in it.

Uses Accessibility, the service screen readers use, so no screenshot is taken. A "handle" here is an
app's process id, as in mac_desktop.py. Text only ever goes in as text, and Enter is never pressed.
"""
import re
import threading
import time
import agent
import mac_desktop as mac
from screen import Element, clean

PAGES = {'notes': 'com.apple.Notes', 'notepad': 'com.apple.TextEdit'}
KINDS = {'AXTextArea': 'text box', 'AXTextField': 'text box', 'AXComboBox': 'dropdown'}
# Pasted lines could run as commands in a terminal, and the others hold secrets or scripts.
OFF_LIMITS = re.compile(r'\b(?:ghostty|iterm2?|warp|kitty|alacritty|wezterm|hyper|keychain access|passwords|script editor|automator)\b', re.I)
KEYS = {'N': 45, 'V': 9}
KEY_ESCAPE = 53


def unsafe(*names):
    return agent.never(*names) or agent.sensitive(*names) or any(OFF_LIMITS.search(name or '') for name in names)


def bundle(pid):
    app = mac.running(pid)
    return str(app.bundleIdentifier() or '') if app else ''


def attribute(element, name):
    from ApplicationServices import AXUIElementCopyAttributeValue
    error, value = AXUIElementCopyAttributeValue(element, name, None)
    return None if error else value


def settable(element, name):
    from ApplicationServices import AXUIElementIsAttributeSettable
    error, yes = AXUIElementIsAttributeSettable(element, name, None)
    return not error and bool(yes)


def writing_box(pid):
    """The text box with the cursor in this app, or None when there is nowhere safe to write."""
    from ApplicationServices import AXUIElementCreateApplication
    if not pid or unsafe(mac.app_name(pid), bundle(pid)):
        return None
    import mac_window
    app = AXUIElementCreateApplication(pid)
    mac_window.show_contents(app, pid)  # Chrome and similar only show the box with the cursor once asked.
    found = attribute(app, 'AXFocusedUIElement')
    if found is None:
        return None
    role, subrole = attribute(found, 'AXRole'), attribute(found, 'AXSubrole')
    if role not in KINDS or subrole in ('AXSecureTextField', 'AXSearchField'):
        return None  # Passwords are only for the owner, and a search box is no place for an essay.
    if not settable(found, 'AXValue') and not settable(found, 'AXSelectedText'):
        return None  # Text that can be read but not changed.
    names = [clean(attribute(found, name)) for name in ('AXTitle', 'AXDescription', 'AXPlaceholderValue')]
    name = ' '.join(filter(None, names))
    if unsafe(name) or agent.SAFE_ENTER.search(name):
        return None
    return Element(1, KINDS[role], name, (0, 0, 0, 0), clean(attribute(found, 'AXValue')), focused=True, editable=True)


def running(page):
    """The process of an app we can write in, or 0 when it isn't open."""
    from AppKit import NSRunningApplication
    found = NSRunningApplication.runningApplicationsWithBundleIdentifier_(PAGES[page])
    return int(found[0].processIdentifier()) if found else 0


def menu_command(pid, letter, shift=False):
    """The app's own menu item for ⌘ and this letter, whatever language the menus are in. None if it has none."""
    from ApplicationServices import AXUIElementCreateApplication
    bar = attribute(AXUIElementCreateApplication(pid), 'AXMenuBar')
    for title in (attribute(bar, 'AXChildren') or [])[1:] if bar is not None else []:  # The first is the Apple menu.
        for menu in attribute(title, 'AXChildren') or []:
            for item in attribute(menu, 'AXChildren') or []:
                if attribute(item, 'AXMenuItemCmdChar') == letter and (attribute(item, 'AXMenuItemCmdModifiers') or 0) == int(shift):
                    return item
    return None


def command(pid, letter):
    """Do ⌘ and this letter in one app. Choosing it from the menu works when macOS only allows that app;
    key presses need permission for all apps."""
    from ApplicationServices import AXUIElementPerformAction
    item = menu_command(pid, letter)
    if item is not None and not AXUIElementPerformAction(item, 'AXPress'):
        return
    if not mac.keys_allowed():
        raise ValueError(f'macOS didn’t let me use the menus in {mac.app_name(pid)}.')
    press_command(letter)


def shortcut(pid, keys):
    """A ⌘ shortcut such as ('command', 'shift', 'z') chosen from the app's menu. False if it isn't there."""
    from ApplicationServices import AXUIElementPerformAction
    if keys[0] != 'command' or len(keys[-1]) != 1:
        return False
    item = menu_command(pid, keys[-1].upper(), 'shift' in keys)
    if item is None:
        return False
    for _ in range(20):  # Menus catch up a moment after the app comes to the front.
        if attribute(item, 'AXEnabled'):
            break
        time.sleep(0.05)
    else:
        raise ValueError(f'{mac.app_name(pid)} can’t do that right now.')
    return not AXUIElementPerformAction(item, 'AXPress')


def type_at_cursor(pid, text, back=0):
    """Put text at the cursor, or remove `back` letters before it. False when this app doesn't take text this way."""
    if not writing_box(pid):
        return False
    box = TextBox(pid)
    length, selection = box.length(), box.selection()
    if length is None or not selection:
        return False
    start, chosen = selection
    if back and not chosen:
        chosen = min(back, start)
        start -= chosen
    if not box.replace(start, chosen, text):
        return False
    for _ in range(20):
        if box.length() == length - chosen + size(text):
            return True
        time.sleep(0.025)
    if box.length() == length:
        return False
    raise ValueError('Only part of that was typed. Say “undo” if it looks wrong.')


def press_command(letter):
    """⌘ and one key. The flag travels with the key, so it can't arrive without ⌘."""
    import Quartz
    for down in (True, False):
        event = Quartz.CGEventCreateKeyboardEvent(None, KEYS[letter], down)
        Quartz.CGEventSetFlags(event, Quartz.kCGEventFlagMaskCommand)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)
        time.sleep(0.03)


def escape_pressed():
    import Quartz
    return bool(Quartz.CGEventSourceKeyState(Quartz.kCGEventSourceStateHIDSystemState, KEY_ESCAPE))


def copied_items(board):
    """Everything that is copied now, pictures and files included, so it can be put back."""
    return [[(kind, data) for kind in item.types() if (data := item.dataForType_(kind)) is not None]
            for item in board.pasteboardItems() or []]


def put_back(board, items):
    from AppKit import NSPasteboardItem
    board.clearContents()
    fresh = []
    for kinds in items:
        item = NSPasteboardItem.alloc().init()
        for kind, data in kinds:
            item.setData_forType_(data, kind)
        fresh.append(item)
    if fresh:
        board.writeObjects_(fresh)


def paste(text, press, board=None):
    """Paste the text with press(), then give back what the owner had copied."""
    from AppKit import NSPasteboard, NSPasteboardTypeString
    board = board or NSPasteboard.generalPasteboard()
    before = copied_items(board)
    board.clearContents()
    board.setString_forType_(text, NSPasteboardTypeString)
    board.setString_forType_('', 'org.nspasteboard.TransientType')  # Asks clipboard managers not to keep it.
    mark = board.changeCount()
    try:
        press()
        time.sleep(1.0)  # The app reads the clipboard a moment later.
    finally:
        if board.changeCount() == mark:  # Otherwise the owner copied something new meanwhile.
            put_back(board, before)


def new_page(desktop, page, stop):
    """Open a new, empty note or document. Never uses one that already has something in it."""
    mac.open_app(page, {})
    asked = False
    for _ in range(240):
        if stop.wait(0.05):
            raise ValueError('Stopped.')
        pid = desktop.foreground()
        if bundle(pid) != PAGES[page]:
            continue
        if not asked:
            item = menu_command(pid, 'N')
            if item is not None and attribute(item, 'AXEnabled'):  # Not yet while the app is still starting.
                command(pid, 'N')
                asked = True
                stop.wait(0.15)
            continue
        box = writing_box(pid)
        if box and not box.value:
            return pid
    raise ValueError(f'I couldn’t open an empty page in {mac.MAC_APPS[page]}.')


def destination(desktop, target, page, stop):
    """The app to write in, ready for text: where the owner's cursor is, or a new note."""
    mac.require_accessibility()
    if not page and target and not desktop.is_ours(target):
        desktop.focus(target)
        if writing_box(target):
            return target
    return new_page(desktop, page or 'notes', stop)


def paste_at_cursor(desktop, pid, text, stop):
    """Put a finished text in at once. Returns what is left over."""
    if stop.is_set() or escape_pressed() or desktop.foreground() != pid:
        return text
    paste(text, lambda: command(pid, 'V'))
    box = writing_box(pid)
    # Some apps don't let their text be read. Only report a problem when it can be read and isn't there.
    return text if box and box.value and clean(text)[-30:] not in box.value else ''


def place(desktop, text, target, page, stop):
    """Write a finished text at the cursor or in a new note. Returns what is left over."""
    return paste_at_cursor(desktop, destination(desktop, target, page, stop), text, stop)


# ---- writing while the AI is still thinking of the words -----------------

def size(text):
    return len(text.encode('utf-16-le')) // 2  # macOS counts an emoji as two.


class TextBox:
    """One text box in another app. It stays the same box when the owner switches to something else."""
    def __init__(self, pid=0, element=None):
        from ApplicationServices import AXUIElementCreateApplication
        self.element = element if element is not None else attribute(AXUIElementCreateApplication(pid), 'AXFocusedUIElement')

    def length(self):
        return attribute(self.element, 'AXNumberOfCharacters')

    def selection(self):
        from ApplicationServices import AXValueGetValue, kAXValueCFRangeType
        value = attribute(self.element, 'AXSelectedTextRange')
        found, chosen = AXValueGetValue(value, kAXValueCFRangeType, None) if value is not None else (False, None)
        return tuple(chosen) if found else None

    def choose(self, start, length):
        """Select this part."""
        from ApplicationServices import AXUIElementSetAttributeValue, AXValueCreate, kAXValueCFRangeType
        from CoreFoundation import CFRange
        return not AXUIElementSetAttributeValue(self.element, 'AXSelectedTextRange', AXValueCreate(kAXValueCFRangeType, CFRange(start, length)))

    def replace(self, start, length, text):
        """Put text in place of this part, without the clipboard or any key presses."""
        from ApplicationServices import AXUIElementSetAttributeValue
        return self.choose(start, length) and not AXUIElementSetAttributeValue(self.element, 'AXSelectedText', text)


class Live:
    """Opens the page at once, then adds the words there as they are written.

    It stops if the text changes in any other way, such as the owner typing or opening another note,
    so words never land in the wrong place.
    """
    def __init__(self, desktop, target, page, stop):
        self.desktop, self.stop = desktop, stop
        self.pid, self.box, self.error = 0, None, None
        self.written, self.start, self.expected = '', 0, 0
        self.interrupted = False
        self.finished = threading.Event()
        self.opening = threading.Thread(target=self.open, args=(target, page), daemon=True)
        self.opening.start()
        threading.Thread(target=self.watch_escape, daemon=True).start()

    def open(self, target, page):
        try:
            self.pid = destination(self.desktop, target, page, self.stop)
            box = TextBox(self.pid)
            length, selection = box.length(), box.selection()
            if length is not None and selection:  # Otherwise the finished text is pasted instead.
                self.start, self.expected = selection[0], length
                self.selected = selection[1]
                self.box = box  # Last, because the writing thread starts using it now.
        except Exception as exc:
            self.error = exc

    def watch_escape(self):
        while not self.finished.wait(0.03):
            if escape_pressed():
                front = self.desktop.foreground()
                if front == self.pid or self.desktop.is_ours(front):  # Esc in another app is not meant for this.
                    self.stop.set()

    def put(self, old, new):
        """Replace the last `old` characters written with new text, and check that it arrived."""
        if self.box.length() != self.expected:
            self.interrupted = True
            return False
        if not self.written:
            old = self.selected  # Like typing, the first words replace what was selected.
        expected = self.expected - old + size(new)
        done = self.box.replace(self.start + size(self.written) - (old if self.written else 0), old, new)
        for _ in range(20):
            if not done or self.box.length() == expected:
                break
            time.sleep(0.025)
        if self.box.length() == expected and done:
            self.expected = expected
            return True
        if not self.written and self.box.length() == self.expected:
            self.box = None  # This app doesn't take text this way. Paste it at the end.
        else:
            self.interrupted = True
        return False

    def add(self, text):
        """Everything written so far. Only the new part is added."""
        if self.box and not self.interrupted and len(text) > len(self.written) and text.startswith(self.written) \
                and self.put(0, text[len(self.written):]):
            self.written = text

    def finish(self, text):
        """Add the rest. Returns what is left over."""
        self.opening.join()
        try:
            if self.error:
                raise self.error
            if self.stop.is_set():
                return text
            self.add(text)
            if not self.box:
                return paste_at_cursor(self.desktop, self.pid, text, self.stop)
            if self.written != text and not self.interrupted and self.put(size(self.written), text):
                self.written = text  # Tidying the finished text changed something earlier on.
            return text[len(self.written):] if text.startswith(self.written) else text
        finally:
            self.finished.set()
