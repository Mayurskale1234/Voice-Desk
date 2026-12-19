"""Rename, move or delete one file or folder, in two separate steps.

prepare() finds the item and works out exactly what would happen. Nothing changes yet.
apply() runs only after the user confirms, and only on the same item that was shown to them.

Deleting always means the Recycle Bin. If Windows could not keep the item there, it is refused.
"""
import os
import re
import stat
import time
from dataclasses import dataclass
from pathlib import Path, PurePath
import computer

ROOT = Path(__file__).resolve().parent
KNOWN = ['Documents', 'Downloads', 'Desktop', 'Music', 'Pictures', 'Videos']
WINDOWS_FOLDERS = {'windows', 'program files', 'program files (x86)', 'programdata', 'recovery', 'perflogs', 'msocache',
                   'system volume information', 'config.msi'}
RESERVED = re.compile(r'(?:con|prn|aux|nul|com\d|lpt\d)(?:\..*)?', re.I)
VAGUE = {'it', 'this', 'that', 'these', 'those', 'everything', 'all', 'file', 'files', 'folder', 'folders', 'stuff'}


@dataclass(frozen=True)
class FileChange:
    """One exact change, waiting for a yes."""
    name: str      # rename_item, move_item or delete_item
    source: str
    target: str    # Full new path; empty when deleting.
    folder: bool
    stamp: tuple   # Identifies the item, so a different file cannot take its place.
    detail: str
    value: str = ''

    @property
    def question(self):
        item = os.path.basename(self.source)
        if self.name == 'rename_item':
            return f'Rename “{item}” to “{os.path.basename(self.target)}”?'
        if self.name == 'move_item':
            return f'Move “{item}” to {computer.place(self.target)}?'
        return f'Delete the {"folder" if self.folder else "file"} “{item}”?'


def inside(path, parent):
    return PurePath(os.path.normcase(path)).is_relative_to(os.path.normcase(parent))


def known_places(known_folder):
    places = {}
    for title in KNOWN:
        try:
            places[title] = str(known_folder(title))
        except (ValueError, OSError):
            pass  # This computer does not have that folder.
    return places


def check_allowed(path, places):
    """Refuse anything Windows, installed programs, the user's main folders or Voice Desk depend on."""
    name = os.path.basename(path) or path
    for version in {os.path.abspath(path), os.path.realpath(path)}:
        parts = [part.lower() for part in PurePath(version).parts[1:]]
        if not parts:
            raise ValueError('A whole drive can’t be changed from here.')
        if parts[0] in WINDOWS_FOLDERS or 'appdata' in parts or any(part.startswith('$') for part in parts):
            raise ValueError(f'{name} belongs to Windows or an installed program, so I won’t change it.')
        keep = [str(Path.home()), *places.values(), *filter(None, [os.environ.get('OneDrive')])]
        if any(inside(place, version) for place in keep):
            raise ValueError(f'{name} is one of your main folders, so I won’t change it. Name something inside it.')
        if inside(version, ROOT) or inside(ROOT, version):
            raise ValueError(f'{name} is part of Voice Desk, or contains it, so I won’t change it.')
    if getattr(os.lstat(path), 'st_reparse_tag', 0) in (stat.IO_REPARSE_TAG_SYMLINK, stat.IO_REPARSE_TAG_MOUNT_POINT):
        raise ValueError(f'{name} is a link to another place. Change it in File Explorer.')


def stamp(path):
    info = os.lstat(path)
    # A folder's time and size change whenever something inside it does.
    return (info.st_dev, info.st_ino) if stat.S_ISDIR(info.st_mode) else (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)


def only_match(matches, asked):
    """The single item that was meant. Unlike opening, changing never guesses between two."""
    best = [m for m in matches if m[0] == matches[0][0]]
    if len(best) == 1:
        return best[0]
    shown = '; '.join(f'{os.path.basename(m[1])} in {computer.place(m[1])}' for m in best[:3])
    more = f'; and {len(best)-3} more' if len(best) > 3 else ''
    raise ValueError(f'{len(best)} things match “{asked}”: {shown}{more}. Say the full name, or add where it is, '
                     f'such as “{asked} in {computer.place(best[0][1])}”.')


def find_folder(asked, places, cancel):
    asked = re.sub(r'\s+folder$', '', asked, flags=re.I)
    drive = re.fullmatch(r'([a-z]) drive|drive ([a-z])', asked.strip().lower())
    if drive:
        path = (drive[1] or drive[2]).upper() + ':\\'
        if os.path.isdir(path):
            return path
    for title, path in places.items():
        if computer.closeness(asked, title) == 4:
            return path
    matches = [m for m in computer.search(asked, 'folder', cancel, system=False) if m[0] >= 2]
    if not matches:
        raise ValueError(f'I couldn’t find a folder called “{asked}”.')
    return only_match(matches, asked)[1]


def find_item(asked, kind, places, cancel, least=2):
    """The item to change. Similar-sounding names (closeness 1) are fine for opening, but never for this."""
    if kind != 'file' and any(computer.closeness(asked, title) == 4 for title in places):
        raise ValueError(f'{asked} is one of your main folders, so I won’t change it. Name something inside it.')
    near_misses = computer.search(asked, kind, cancel, system=False)
    matches = [m for m in near_misses if m[0] >= least]
    where = re.fullmatch(r'(.+) (?:in|from|inside) (?:the |my )?(.+)', asked, re.I)
    if not matches and where:
        folder = find_folder(where[2], places, cancel)
        asked = where[1]
        near_misses = computer.search(asked, kind, cancel, roots=[folder], system=False)
        matches = [m for m in near_misses if m[0] >= least]
        # Directly in that folder beats somewhere deeper inside it.
        near = [m for m in matches if m[0] == matches[0][0] and os.path.normcase(os.path.dirname(m[1])) == os.path.normcase(folder.rstrip('\\'))]
        matches = near or matches
    if not matches:
        closest = f' The closest is {os.path.basename(near_misses[0][1])}; say its full name if you mean that.' if near_misses else ''
        raise ValueError(f'I couldn’t find “{asked}”. Nothing was changed.{closest}')
    _, path, folder = only_match(matches, asked)
    check_allowed(path, places)
    return path, folder


def new_name(path, folder, asked):
    """The new file name. The file type always stays the same, so files keep opening normally."""
    asked = asked.strip().rstrip('. ')
    if not asked or len(asked) > 120 or re.search(r'[<>:"/\\|?*\x00-\x1f]', asked) or RESERVED.fullmatch(asked):
        raise ValueError('That name can’t be used in Windows. Try plain words.')
    ending = '' if folder else os.path.splitext(path)[1]
    if folder or asked.lower().endswith(ending.lower()) and ending:
        return asked
    other = re.search(r'\.[a-z]\w{1,4}$', asked, re.I)
    if other:
        raise ValueError(f'Renaming can’t change the file type from {ending or "none"} to {other[0]}. Say the new name without an ending.')
    return asked + ending


def measure(path, cancel, seconds=10):
    """Files in a folder and their total size, or None when there are too many to count quickly."""
    count = size = 0
    waiting, deadline = [path], time.monotonic() + seconds
    while waiting:
        computer.cancelled(cancel)
        if time.monotonic() > deadline:
            return None
        with os.scandir(waiting.pop()) as entries:
            for entry in entries:
                info = entry.stat(follow_symlinks=False)
                if entry.is_dir(follow_symlinks=False):
                    if getattr(info, 'st_reparse_tag', 0) != stat.IO_REPARSE_TAG_MOUNT_POINT:
                        waiting.append(entry.path)
                else:
                    count, size = count + 1, size + info.st_size
    return count, size


def bin_room(path):
    """Bytes the Recycle Bin of this drive accepts: 0 when it is switched off, None when unknown."""
    import ctypes
    import winreg
    drive = os.path.splitdrive(os.path.abspath(path))[0] + '\\'
    if ctypes.windll.kernel32.GetDriveTypeW(drive) != 3:
        return 0  # USB sticks and network drives delete for good.
    volume = ctypes.create_unicode_buffer(64)
    if not ctypes.windll.kernel32.GetVolumeNameForVolumeMountPointW(drive, volume, 64):
        return None
    guid = re.search(r'\{.+\}', volume.value)
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\'
                            'BitBucket\\Volume\\' + guid[0]) as key:
            if winreg.QueryValueEx(key, 'NukeOnDelete')[0]:
                return 0
            return winreg.QueryValueEx(key, 'MaxCapacity')[0] * 1024 * 1024
    except OSError:
        return None  # Never customised. Windows still warns before anything is deleted for good.


def readable(size):
    for unit in ['bytes', 'KB', 'MB']:
        if size < 1024:
            return f'{size:.0f} {unit}'
        size /= 1024
    return f'{size:.1f} GB'


def prepare(command, known_folder, cancel=None):
    """Work out exactly what would change. This only reads."""
    kind, asked, extra = command.value.split('|')
    if set(computer.words(asked)) <= VAGUE | {'the', 'my', 'of', 'in', 'on', 'here'} or re.match(r'(?:all|every|everything)\b', asked, re.I):
        raise ValueError('Name one file or folder, such as “delete file old report”.')
    places = known_places(known_folder)
    # Deleting needs the full name: “delete Windows” must never offer “WindowsPowerShell”.
    path, folder = find_item(asked, kind, places, cancel, least=4 if command.name == 'delete_item' else 2)
    parent, target = os.path.dirname(path), ''
    if command.name == 'rename_item':
        target = os.path.join(parent, new_name(path, folder, extra))
        if target == path:
            raise ValueError('It already has that name.')
        detail = f'In {parent}'
    elif command.name == 'move_item':
        destination = find_folder(extra, places, cancel)
        if inside(destination, path):
            raise ValueError('A folder can’t be moved into itself.')
        if os.path.normcase(destination.rstrip('\\')) == os.path.normcase(parent.rstrip('\\')):
            raise ValueError(f'It’s already in {computer.place(path)}.')
        target = os.path.join(destination, os.path.basename(path))
        detail = f'From {parent}\nTo {destination}'
    else:
        total = measure(path, cancel) if folder else (1, os.path.getsize(path))
        room = bin_room(path)
        if room == 0:
            raise ValueError('This drive has no Recycle Bin, so deleting would be permanent. Delete it in File Explorer instead.')
        if total is None or room is not None and total[1] > room:
            raise ValueError('That’s too big for the Recycle Bin, so deleting would be permanent. Delete it in File Explorer instead.')
        holds = f' with {total[0]:,} {"file" if total[0] == 1 else "files"} inside' if folder else ''
        detail = f'From {parent}\n{readable(total[1])}{holds}. It goes to the Recycle Bin, so you can restore it.'
    check_free(path, target)
    computer.cancelled(cancel)
    return FileChange(command.name, path, target, folder, stamp(path), detail)


def check_free(path, target):
    """Never overwrite. Changing only capital letters is fine, because that is the same file."""
    if target and os.path.lexists(target) and os.path.normcase(target) != os.path.normcase(path):
        raise ValueError(f'{computer.place(target)} already has something called {os.path.basename(target)}. Nothing was changed.')


def shell_change(source, destination=None):
    """Let Windows do it: to the Recycle Bin, or to another drive. True when it finished."""
    import pythoncom
    from win32com.shell import shell
    pythoncom.CoInitialize()
    operation = item = folder = None
    try:
        operation = pythoncom.CoCreateInstance(shell.CLSID_FileOperation, None, pythoncom.CLSCTX_ALL, shell.IID_IFileOperation)
        item = shell.SHCreateItemFromParsingName(source, None, shell.IID_IShellItem)
        if destination is None:
            # Recycle, do not ask twice, but do warn if Windows would have to delete for good.
            operation.SetOperationFlags(0x40 | 0x10 | 0x4000 | 0x80000)
            operation.DeleteItem(item, None)
        else:
            operation.SetOperationFlags(0x40 | 0x08)  # Allow undo; keep both if the name was just taken.
            folder = shell.SHCreateItemFromParsingName(destination, None, shell.IID_IShellItem)
            operation.MoveItem(item, folder, None, None)
        operation.PerformOperations()
        return not operation.GetAnyOperationsAborted()
    except pythoncom.com_error as exc:
        raise ValueError(f'Windows couldn’t do that. {(exc.excepinfo or [None]*3)[2] or exc.strerror or ""}'.strip())
    finally:
        operation = item = folder = None
        pythoncom.CoUninitialize()


def apply(change, known_folder):
    """Make the confirmed change, after checking that nothing is different from what was shown."""
    name = os.path.basename(change.source)
    try:
        same = stamp(change.source) == change.stamp
    except OSError:
        same = False
    if not same:
        raise ValueError(f'{name} changed or moved since you asked, so I left it alone. Ask again.')
    check_allowed(change.source, known_places(known_folder))
    check_free(change.source, change.target)
    if change.name == 'delete_item':
        if not shell_change(change.source) or os.path.lexists(change.source):
            raise ValueError(f'{name} was not fully deleted. It may be open in another app.')
        return f'Moved {name} to the Recycle Bin.'
    try:
        os.rename(change.source, change.target)  # On Windows this fails, rather than overwrites, if the name is taken.
    except FileExistsError:
        raise ValueError(f'{computer.place(change.target)} already has something called {os.path.basename(change.target)}. Nothing was changed.')
    except OSError as exc:
        if getattr(exc, 'winerror', 0) == 17:  # Another drive: Windows copies it, then removes the original.
            if not shell_change(change.source, os.path.dirname(change.target)) or os.path.lexists(change.source):
                raise ValueError(f'{name} was not fully moved. Check both folders.')
        elif getattr(exc, 'winerror', 0) in (5, 32, 33):
            raise ValueError(f'Windows wouldn’t let me change {name}. It may be open in another app. Close it and ask again.')
        else:
            raise
    if change.name == 'rename_item':
        return f'Renamed {name} to {os.path.basename(change.target)}.'
    return f'Moved {name} to {computer.place(change.target)}.'
