"""macOS controls used by desktop.py. Targets are app process ids (PIDs), not window handles.

Needs pyobjc (AppKit, Quartz, ApplicationServices). Typing, clicking and window moves need
Accessibility permission for the app that runs Python (Terminal, VS Code, ...).
"""
import os
import subprocess
from pathlib import Path

# Voice Desk's app names mapped to the macOS app that does the same job.
MAC_APPS = {'notepad': 'TextEdit', 'calculator': 'Calculator', 'explorer': 'Finder',
            'paint': 'Preview', 'edge': 'Microsoft Edge', 'word': 'Microsoft Word',
            'excel': 'Microsoft Excel', 'powerpoint': 'Microsoft PowerPoint',
            'spotify': 'Spotify', 'vscode': 'Visual Studio Code', 'chrome': 'Google Chrome',
            'safari': 'Safari', 'terminal': 'Terminal', 'notes': 'Notes'}

# Same intent as the Windows shortcuts, with Mac keys. Window moves use Accessibility instead.
MAC_SHORTCUTS = {
    'copy': ('command', 'c'), 'paste': ('command', 'v'), 'cut': ('command', 'x'),
    'undo': ('command', 'z'), 'redo': ('command', 'shift', 'z'), 'select_all': ('command', 'a'),
    'save': ('command', 's'), 'find': ('command', 'f'), 'new_tab': ('command', 't'),
    'close_tab': ('command', 'w'), 'reopen_tab': ('command', 'shift', 't'),
    'next_tab': ('ctrl', 'tab'), 'previous_tab': ('ctrl', 'shift', 'tab'),
    'address_bar': ('command', 'l'), 'back': ('command', '['), 'forward': ('command', ']'),
    'refresh': ('command', 'r'), 'switch_window': ('command', 'tab'),
    'zoom_in': ('command', '='), 'zoom_out': ('command', '-'), 'zoom_reset': ('command', '0'),
}
WINDOW_ACTIONS = {'close_window', 'minimize', 'maximize', 'snap_left', 'snap_right', 'show_desktop'}

# NX_KEYTYPE_* codes for the hardware media keys.
MEDIA_KEYS = {'volume_up': 0, 'volume_down': 1, 'mute': 7,
              'play_pause': 16, 'next_track': 17, 'previous_track': 18}


def frontmost():
    from AppKit import NSWorkspace
    app = NSWorkspace.sharedWorkspace().frontmostApplication()
    return int(app.processIdentifier()) if app else 0


def running(pid):
    from AppKit import NSRunningApplication
    return NSRunningApplication.runningApplicationWithProcessIdentifier_(pid) if pid else None


def app_name(pid):
    app = running(pid)
    return str(app.localizedName()) if app and app.localizedName() else 'unknown app'


def activate(pid):
    from AppKit import NSApplicationActivateIgnoringOtherApps
    app = running(pid)
    if not app or app.isTerminated():
        raise ValueError('The target app has closed.')
    if app.isHidden():
        app.unhide()
    app.activateWithOptions_(NSApplicationActivateIgnoringOtherApps)


def accessibility_trusted():
    try:
        from ApplicationServices import AXIsProcessTrusted
        return bool(AXIsProcessTrusted())
    except Exception:
        return False


def require_accessibility():
    if not accessibility_trusted():
        raise ValueError('macOS blocked control. Allow the app running Voice Desk (for example '
                         'Terminal) in System Settings > Privacy & Security > Accessibility, then restart it.')


def keys_allowed():
    try:
        import Quartz
        return bool(Quartz.CGPreflightPostEventAccess())
    except Exception:
        return False


def require_keys():
    """Key presses and clicks go to the whole Mac, so access to a few chosen apps is not enough for them."""
    require_accessibility()
    if not keys_allowed():
        raise ValueError('Nothing was done. This needs key presses or clicks, and macOS only lets Voice Desk '
                         'control the apps you chose. Writing in those apps still works.')


def open_app(name, config):
    configured = config.get('applications', {}).get(name)
    if configured:
        # Trusted local config, never model-generated paths/arguments.
        path = Path(configured).expanduser()
        if path.suffix.lower() != '.app' or not path.is_dir():
            raise ValueError(f'App {name} not found. Set its full .app path under applications in config.json.')
        args = ['open', str(path)]
    elif name in MAC_APPS:
        args = ['open', '-a', MAC_APPS[name]]
    else:
        raise ValueError(f'App {name} not found. Add its .app path under applications in config.json.')
    result = subprocess.run(args, capture_output=True, text=True)
    if result.returncode:
        raise ValueError(f'App {name} not found on this Mac. Add its .app path under applications in config.json.')


def media_key(name):
    # Without permission macOS drops the key silently, so the command would falsely report success.
    require_keys()
    from AppKit import NSEvent
    import Quartz
    code = MEDIA_KEYS[name]
    for down in (True, False):
        flags = 0xa00 if down else 0xb00
        event = NSEvent.otherEventWithType_location_modifierFlags_timestamp_windowNumber_context_subtype_data1_data2_(
            Quartz.NSSystemDefined, (0, 0), flags, 0, 0, None, 8, (code << 16) | (flags & 0xff00), -1)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event.CGEvent())


def type_text(text):
    """Type text as Unicode key events, so capitals and symbols don't depend on Shift timing."""
    import time
    import Quartz
    for char in text:
        for down in (True, False):
            event = Quartz.CGEventCreateKeyboardEvent(None, 0, down)
            Quartz.CGEventKeyboardSetUnicodeString(event, len(char), char)
            Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)
        time.sleep(0.02)


def _focused_window(pid):
    from ApplicationServices import (AXUIElementCreateApplication, AXUIElementCopyAttributeValue,
                                     kAXFocusedWindowAttribute)
    err, window = AXUIElementCopyAttributeValue(AXUIElementCreateApplication(pid), kAXFocusedWindowAttribute, None)
    if err or window is None:
        raise ValueError(f'{app_name(pid)} has no window to control.')
    return window


def _visible_frame():
    """Usable area of the main screen (minus menu bar and Dock), in top-left coordinates."""
    from AppKit import NSScreen
    screens = NSScreen.screens()
    frame = NSScreen.mainScreen().visibleFrame()
    primary_height = screens[0].frame().size.height
    top = primary_height - (frame.origin.y + frame.size.height)
    return frame.origin.x, top, frame.size.width, frame.size.height


def _place(window, x, y, width, height):
    from ApplicationServices import (AXUIElementSetAttributeValue, AXValueCreate, kAXPositionAttribute,
                                     kAXSizeAttribute, kAXValueCGPointType, kAXValueCGSizeType)
    from Quartz import CGPoint, CGSize
    AXUIElementSetAttributeValue(window, kAXPositionAttribute, AXValueCreate(kAXValueCGPointType, CGPoint(x, y)))
    AXUIElementSetAttributeValue(window, kAXSizeAttribute, AXValueCreate(kAXValueCGSizeType, CGSize(width, height)))


def window_action(name, pid):
    require_accessibility()
    if name == 'show_desktop':
        from AppKit import NSWorkspace, NSApplicationActivationPolicyRegular
        for app in NSWorkspace.sharedWorkspace().runningApplications():
            if app.activationPolicy() == NSApplicationActivationPolicyRegular and app.bundleIdentifier() != 'com.apple.finder':
                app.hide()
        return
    from ApplicationServices import (AXUIElementCopyAttributeValue, AXUIElementPerformAction,
                                     AXUIElementSetAttributeValue, kAXCloseButtonAttribute,
                                     kAXMinimizedAttribute, kAXPressAction)
    window = _focused_window(pid)
    if name == 'minimize':
        AXUIElementSetAttributeValue(window, kAXMinimizedAttribute, True)
    elif name == 'close_window':
        err, button = AXUIElementCopyAttributeValue(window, kAXCloseButtonAttribute, None)
        if err or button is None:
            raise ValueError('This window has no close button.')
        AXUIElementPerformAction(button, kAXPressAction)
    else:
        x, y, width, height = _visible_frame()
        if name == 'snap_left':
            _place(window, x, y, width / 2, height)
        elif name == 'snap_right':
            _place(window, x + width / 2, y, width / 2, height)
        else:
            _place(window, x, y, width, height)


def osascript(script):
    result = subprocess.run(['osascript', '-e', script], capture_output=True, text=True)
    if result.returncode:
        raise ValueError('macOS refused: ' + (result.stderr.strip() or 'unknown error')[-300:])


LOGIN = '/System/Library/PrivateFrameworks/login.framework/Versions/Current/login'


def lock():
    """Lock the screen the way Lock Screen in the Apple menu does. Needs no key presses, so it works without that permission."""
    try:
        import ctypes
        ctypes.CDLL(LOGIN).SACLockScreenImmediate()
        return
    except (OSError, AttributeError):
        pass  # An older or newer macOS without it.
    require_keys()  # Control-Command-Q is the system Lock Screen shortcut.
    import pyautogui
    pyautogui.hotkey('ctrl', 'command', 'q', interval=0.05)


def power(name):
    if name == 'cancel_shutdown':
        raise ValueError('macOS shuts down at once, so there is no pending shutdown to cancel.')
    # Asked of the login window, as the Apple menu does: apps may still ask to save work, and nothing is forced.
    event = 'aevtrsdn' if name == 'shutdown' else 'aevtrrst'
    try:
        osascript(f'tell application "loginwindow" to «event {event}»')
    except Exception:
        osascript('tell application "System Events" to ' + ('shut down' if name == 'shutdown' else 'restart'))


def is_ours(pid):
    return bool(pid) and pid == os.getpid()
