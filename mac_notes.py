"""Control of Apple Notes by voice: edit the text, format it, and open, search, close or delete notes.

Uses the text box, menus and note list that Notes offers through Accessibility, so it only needs access to
Notes: no key presses, clicks or clipboard. These commands only ever come from the owner's own words, never
from the AI. Clearing or deleting a whole note is prepared first, and only done after a yes.
"""
import re
import time
from dataclasses import dataclass
import computer
import mac_desktop as mac
import mac_screen as ms

NOTES = 'com.apple.Notes'
COUNTS = dict(zip('one two three four five six seven eight nine ten'.split(), range(1, 11))) | {'couple of': 2, 'couple': 2, 'a': 1}
ORDINALS = dict(zip('first second third fourth fifth sixth seventh eighth ninth tenth'.split(), range(1, 11)))
UNITS = {'word': 'word', 'sentence': 'sentence', 'line': 'line', 'paragraph': 'paragraph', 'para': 'paragraph', 'paragraf': 'paragraph'}
UNIT = r'(word|sentence|line|paragraph|paragraf|para)s?'
NUMBER = r'(\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten|couple of|couple)'

# What people call a style: (menu titles, whether it styles whole paragraphs).
STYLES = {}
for names, titles, whole in [
        ('bold', ['Bold'], False), ('italic|italics', ['Italic'], False), ('underline|underlined', ['Underline'], False),
        ('strikethrough|strike through|strike|crossed out', ['Strikethrough'], False), ('highlight|highlighted', ['Highlight'], False),
        ('bigger|larger', ['Bigger'], False), ('smaller', ['Smaller'], False),
        ('uppercase|upper case|capitals|all caps', ['Make Upper Case'], False), ('lowercase|lower case', ['Make Lower Case'], False),
        ('title', ['Title'], True), ('heading|header', ['Heading'], True), ('subheading|sub heading', ['Subheading'], True),
        ('body|body text|normal text|normal|plain text', ['Body'], True), ('monostyled|monospaced|code', ['Monostyled'], True),
        ('bulleted list|bullet list|bullets|bullet points|bullet point', ['Bulleted List'], True), ('dashed list', ['Dashed List'], True),
        ('numbered list|number list|numbers', ['Numbered List'], True), ('quote|block quote', ['Block Quote'], True),
        ('checklist|check list|to do list|to-do list|todo list', ['Checklist'], True),
        ('centre|center|centred|centered', ['Centre', 'Center'], True), ('left aligned|align left', ['Align Left'], True), ('right aligned|align right', ['Align Right'], True)]:
    for name in names.split('|'):
        STYLES[name] = (titles, whole)
STYLE = '(' + '|'.join(sorted(map(re.escape, STYLES), key=len, reverse=True)) + ')'

# Commands that are one menu item: (what people say, menu titles, what to report).
MENUS = {
    'check': (r'(?:check|tick)(?: off)? (?:this|the|that)(?: item)?|check item|mark (?:it |this )?as (?:checked|done)', ['Mark as Checked', 'Mark as Unchecked'], 'Changed the tick.'),
    'check_all': (r'(?:check|tick) (?:all|everything)(?: items)?', ['Check All'], 'Ticked everything.'),
    'uncheck_all': (r'un(?:check|tick) (?:all|everything)(?: items)?', ['Uncheck All'], 'Unticked everything.'),
    'delete_checked': (r'(?:delete|remove|clear) (?:all )?(?:the )?(?:checked|ticked|completed|done) items', ['Delete Checked'], 'Deleted the ticked items.'),
    'table': (r'(?:insert|add|make|create) (?:a )?table', ['Table'], 'Added a table.'),
    'divider': (r'(?:insert|add) (?:a )?(?:divider|dividing line|divider line|separator)', ['Insert Divider Line'], 'Added a divider.'),
    'stop_reading': (r'stop (?:reading|speaking)', ['Stop Speaking'], 'Stopped reading.'),
    'pin': (r'pin (?:(?:this|the|my) )?note', ['Pin Note'], 'Pinned the note.'),
    'unpin': (r'unpin (?:(?:this|the|my) )?note', ['Unpin Note'], 'Unpinned the note.'),
    'duplicate': (r'(?:duplicate|make a copy of) (?:(?:this|the|my) )?note', ['Duplicate Note'], 'Duplicated the note.'),
    'sidebar': (r'(?:show|hide) (?:the )?(?:sidebar|side bar|folders)', ['Hide Sidebar', 'Show Sidebar'], 'Done.'),
    'gallery': (r'(?:show (?:as )?|switch to )?gallery(?: view)?', ['as Gallery'], 'Showing notes as a gallery.'),
    'list': (r'(?:show as list|(?:switch to )?list view)', ['as List'], 'Showing notes as a list.'),
}
TEXT_MENUS = {'check', 'check_all', 'uncheck_all', 'delete_checked', 'table', 'divider'}
REMOVE = r'(?:delete|remove|erase|get rid of|take out|scratch)'


# ---- understanding -------------------------------------------------------

def number(text):
    return int(text) if text.isdigit() else COUNTS[text]


def part_of(said):
    """'the last two paragraphs' → 'paragraph|last|2'. None when it doesn't name a part of a note."""
    raw = re.sub(r'\s+(?:from|in|of|on) (?:(?:the|this|my) )?notes?$', '', said.strip(), flags=re.I)
    text = re.sub(r'^(?:the|my) ', '', raw.lower())
    if re.fullmatch(r'(?:this|that|it|selection|selected|selected (?:text|part|words)|(?:this |that )?text|this part)', text):
        return 'selection||'
    if re.fullmatch(r'(?:everything|all|all (?:of )?(?:the |this |my )?(?:text|words)|(?:whole|entire) (?:note|text|thing)|all of it)', text):
        return 'all||'
    if text in ('title', 'this title', 'heading'):
        return 'title||'
    match = re.fullmatch(rf'(last|final|first) (?:{NUMBER} )?{UNIT}', text)
    if match:
        return f'{UNITS[match[3]]}|{"first" if match[1] == "first" else "last"}|{number(match[2] or "one")}'
    match = re.fullmatch(rf'({"|".join(ORDINALS)}|\d{{1,2}}(?:st|nd|rd|th)) {UNIT}', text)
    if match:
        return f'{UNITS[match[2]]}|nth|{ORDINALS.get(match[1]) or int(re.sub("[a-z]", "", match[1]))}'
    match = re.fullmatch(rf'{UNIT} (?:number )?{NUMBER}', text)
    if match and match[1] != 'word':
        return f'{UNITS[match[1]]}|nth|{number(match[2])}'
    match = re.fullmatch(rf'(?:this |that |current )?{UNIT}', text)
    if match:
        return f'{UNITS[match[1]]}|this|1'
    match = re.fullmatch(r'(?:the |my )?(?:(every|all) )?(?:the )?(?:words?|text|phrase|sentence|line) (?:that says |saying )?(.+)', raw, re.I)
    match = match or re.fullmatch(r'(every) (.+)', raw, re.I)
    if match:
        return f'{"every" if match[1] else "text"}|{unquote(match[2])}|'
    return None


def unquote(text):
    return text.strip().strip('"“”').strip()


def parse(text):
    """(command name, value) for something to do in Notes, or None when it is about something else."""
    raw = text.strip().rstrip('.!?').strip()
    low = raw.lower()
    if '|' in raw or '\n' in raw or re.search(r'\band (?:then )?(?:write|type|draft|compose|open|search|play|close|delete|make|save|send)\b', low):
        return None
    def edit(*parts):
        return 'note_edit', '|'.join(parts)
    def match(pattern, words=raw):
        return re.fullmatch(pattern, words, re.I)
    for name, (pattern, _, _) in MENUS.items():
        if match(pattern):
            return edit('menu', name)

    # Whole notes.
    if match(r'(?:(?:create|make|start|open|add|take) )?(?:a )?new (?:blank |empty )?note|(?:create|make|add|start|take) a note'):
        return edit('new', '')
    found = match(r'(?:(?:create|make|start|open|add) )?(?:a )?(?:new )?notes? (?:called|call|named|name|titled) (.+)')
    if found and not low.startswith('open note'):
        return edit('new', unquote(found[1]))
    found = match(r'(?:go to |open |show )?(?:the )?(next|previous|last opened) note')
    if found and found[1].lower() != 'last opened':
        return edit('step', found[1].lower())
    if match(REMOVE[:-1] + r'|trash|throw away) (?:(?:this|the|my|current) )?note'):
        return 'note_remove', 'note|'
    found = match(REMOVE[:-1] + r'|trash|throw away) (?:(?:the|my) )?note (?:called |named |titled |about )?(.+)') \
        or match(REMOVE[:-1] + r'|trash|throw away) (?:(?:the|my) )?(?!last |first )(.+) note')
    if found and not part_of(raw.split(' ', 1)[1]) and not re.match(r'(?:the )?(?:last|first|next|previous)$', found[1], re.I):
        return 'note_remove', 'note|' + unquote(found[1])
    if match(r'(?:clear|empty|wipe) (?:(?:this|the|my|whole|entire) )*(?:note|page|text|everything|all)') or match(REMOVE + r' (.+)') and part_of(match(REMOVE + r' (.+)')[1]) == 'all||':
        return 'note_remove', 'clear|'
    found = match(r'(?:open|go to|switch to|show|find|show me) (?:(?:the|my) )?note (?!pad\b)(?:called |named |titled |about )?(.+)') \
        or match(r'open (?:(?:the|my) )?(?!a new|new|sticky)(.+) note')
    if found:
        return edit('open', unquote(found[1]))
    found = match(r'search (?:in |through )?(?:(?:the|my) )?notes (?:for|about) (.+)') or match(r'(?:search|look|find)(?: for)? (.+) in (?:(?:the|my|all) )*notes')
    if found:
        return edit('search', unquote(found[1]))
    if match(r'(?:clear|stop|end|close|cancel) (?:(?:the|my) )?(?:note )?search(?:ing)?'):
        return edit('search', '')
    if match(r'(?:close|quit|exit|shut) (?:down )?(?:(?:the|my) )?notes(?: app)?'):
        return edit('quit')
    found = match(r'(close|minimi[sz]e|maximi[sz]e|hide) (?:(?:the|this|my) )?notes?(?: app| window)?')
    if found:
        return edit('window', found[1].lower().replace('ise', 'ize'))

    # The text.
    found = match(r'(?:rename|retitle) (?:(?:this|the|my) )?note (?:to|as) (.+)') or match(r'(?:set|change|rename) (?:the )?(?:note(?:’|\')?s? )?title (?:to|as) (.+)')
    if found:
        return edit('title', unquote(found[1]))
    found = match(r'(?:add|insert|put) (?:a |the )?title (?:called |saying )?(.+)')
    if found:
        return edit('add_title', unquote(found[1]))
    found = match(r'replace (?:all )?(?:the )?(?:words? |phrase |text )?(.+?) (?:with|by) (?:the )?(?:words? |phrase |text )?(.+)') or match(r'change (?:the )?(?:words?|phrase|text) (.+?) to (.+)')
    if found:
        return edit('replace', unquote(found[1]), unquote(found[2]))
    found = match(REMOVE + r' (.+)')
    if found:
        part = part_of(found[1])
        return edit('delete', part) if part else None
    found = match(r'(undo|redo|copy|cut|paste) (?:this|that|it|(?:the )?selected text|(?:the )?selection)(?: here)?')
    if found:
        return found[1].lower(), ''
    found = match(r'(select|copy|cut) (.+)')
    if found and part_of(found[2]) not in (None, 'selection||', 'all||'):
        return edit(found[1].lower(), part_of(found[2]))
    found = match(r'(?:find|highlight and find|look for) (?:the )?(?:words? |phrase |text )?(.+) in (?:(?:the|this|my) )?note')
    if found:
        return edit('select', f'text|{unquote(found[1])}|')
    if match(r'(?:deselect|unselect)(?: (?:all|it|text|everything))?|select nothing'):
        return edit('cursor', 'here')
    found = match(r'(?:go|move|jump|scroll)(?: (?:the )?cursor)? to (?:the )?(?:very )?(top|start|beginning|end|bottom)(?: of (?:the |this |my )?(?:note|page|text))?')
    if found:
        return edit('cursor', 'end' if found[1].lower() in ('end', 'bottom') else 'start')
    if match(r'(?:(?:add|insert|start|go to) )?(?:a |the )?(?:new|next|blank|empty) line'):
        return edit('insert', 'line')
    if match(r'(?:(?:add|insert|start) )?(?:a )?(?:new|next) para(?:graph)?'):
        return edit('insert', 'paragraph')
    if match(r'(?:read|speak|say)(?: (?:me|out|loud|aloud|this|the|my|that|your|whole|entire))* ?(?:notes?|essay|poem|story|letter|text|article|it|everything|what (?:you|i) (?:wrote|have written)|what(?:’|\'| i)?s (?:written|there))?(?: (?:from|in|on|of) (?:(?:the|my) )?notes?)?(?: to me| for me| aloud| out loud| out| loudly| please)*') and not match(r'(?:say|speak).*(?<!it)(?<!note)(?<!essay)'):
        return edit('read', 'all||')
    found = match(r'read (?:me |out )?(.+?)(?: to me| aloud| out loud)*')
    if found and part_of(found[1]):
        return edit('read', part_of(found[1]))
    found = match(rf'(?:make|turn|change|format|set|put) (.+?) (?:(?:into|to|as|in|a|an) )*{STYLE}')
    if found and part_of(found[1]):
        return edit('style', found[2].lower(), part_of(found[1]))
    found = match(rf'{STYLE} (.+)')
    if found and part_of(found[2]):
        return edit('style', found[1].lower(), part_of(found[2]))
    found = match(rf'(?:(?:make|start|add|insert|create|use) )?(?:a |an )?{STYLE}')
    if found and found[1].lower() not in ('numbers', 'code', 'normal'):
        return edit('style', found[1].lower(), 'selection||')
    return None


# ---- finding a part of the text ------------------------------------------

def spans(text, unit):
    """(start, end) of each word, sentence, line or paragraph."""
    pattern = {'word': r'\S+', 'sentence': r'[^\s.!?][^.!?\n]*(?:[.!?]+(?!\s|$)[^.!?\n]*)*[.!?]*', 'line': r'[^\n]*\S[^\n]*', 'paragraph': r'[^\n]*\S[^\n]*'}[unit]
    found = [m.span() for m in re.finditer(pattern, text)]
    if unit in ('paragraph', 'sentence') and len(found) > 1:
        # The first line of a note is its title, so "the first paragraph" means the one after it.
        title = re.search(r'[^\n]*\S[^\n]*', text)
        if title and len(title[0]) < 80 and not re.search(r'[.!?:,]\s*$', title[0]):
            found = [span for span in found if span[0] >= title.end()] or found
    return found


def phrase(words):
    """Finds whole words in any capitals, with straight or curly apostrophes."""
    pattern = r'\s+'.join(re.sub(r"['’]", "['’]", re.escape(word)) for word in words.split())
    return re.compile((r'(?<!\w)' if words[:1].isalnum() else '') + pattern + (r'(?!\w)' if words[-1:].isalnum() else ''), re.I)


def locate(text, selection, part):
    """(start, end) of a part of the text. The selection is (start, end) too."""
    kind, which, count = part.split('|')
    if kind == 'selection':
        if selection[0] == selection[1]:
            raise ValueError('Nothing is selected. Select some text, or say which part, such as “the last paragraph”.')
        return selection
    if not text.strip():
        raise ValueError('This note is empty.')
    if kind == 'all':
        return 0, len(text)
    if kind == 'title':
        return re.search(r'[^\n]*\S[^\n]*', text).span()
    if kind in ('text', 'every'):
        found = [m.span() for m in phrase(which).finditer(text)]
        if not found:
            raise ValueError(f'I couldn’t find “{which}” in this note.')
        return found[-1]
    found, count = spans(text, kind), int(count)
    if which == 'this':
        # At the end of a line or on an empty one, it is the part just before the cursor.
        before = [span for span in found if span[0] <= selection[0]]
        return (before or found)[-1 if before else 0]
    if which == 'nth':
        if count > len(found) or count < 1:
            raise ValueError(f'This note has only {len(found)} {kind}{"" if len(found) == 1 else "s"}.')
        return found[count-1]
    chosen = found[:count] if which == 'first' else found[-count:]
    return chosen[0][0], chosen[-1][1]


def with_gap(text, start, end, kind):
    """Widen a part that will be deleted, so no double space or empty lines are left behind."""
    gap = r'\n' if kind in ('line', 'paragraph', 'title') else r'[ \t]'
    after = re.match(gap + '+', text[end:])
    if after and (kind not in ('word', 'sentence', 'text', 'every') or not start or text[start-1].isspace()):
        return start, end + after.end()
    before = re.search(gap + '+$', text[:start])
    return (before.start() if before and not after else start), end


# ---- Notes itself --------------------------------------------------------

class Reading(str):
    """What was done, with the words that should be read aloud."""
    words = ''


@dataclass(frozen=True)
class NoteChange:
    """Clearing or deleting one exact note, waiting for a yes."""
    action: str    # note or clear
    note: str      # Notes' own id, so it can't be mistaken for another one with the same title.
    title: str
    name: str = 'note_remove'
    value: str = ''

    @property
    def question(self):
        return f'Delete the note “{self.title}”?' if self.action == 'note' else f'Clear all the text in “{self.title}”?'

    @property
    def detail(self):
        return 'It moves to Recently Deleted in Notes, where you can still get it back.' if self.action == 'note' else 'Say “undo” straight afterwards to get it back.'


def descend(element, wanted, depth=9):
    if wanted(element):
        return element
    for child in (ms.attribute(element, 'AXChildren') or []) if depth else []:
        found = descend(child, wanted, depth - 1)
        if found is not None:
            return found
    return None


def identifier(element):
    return str(ms.attribute(element, 'AXIdentifier') or '')


class Notes:
    def __init__(self, desktop, stop=None):
        self.desktop, self.stop, self.pid = desktop, stop, 0

    # -- getting there --

    def pause(self, seconds=0.05):
        time.sleep(seconds)
        if self.stop and self.stop.is_set():
            raise ValueError('Command cancelled.')

    def until(self, check, seconds=2.0):
        deadline = time.monotonic() + seconds
        while True:
            found = check()
            if found or time.monotonic() > deadline:
                return found
            self.pause()

    def come_forward(self, target=None, must_run=False):
        """Bring Notes to the front. For changes to the text, it must be the app the owner was in."""
        mac.require_accessibility()
        from AppKit import NSRunningApplication
        running = NSRunningApplication.runningApplicationsWithBundleIdentifier_(NOTES)
        self.pid = int(running[0].processIdentifier()) if running else 0
        if target is not None and (not self.pid or target != self.pid):
            raise ValueError('Click in your note first, so I change the right one.')
        if must_run and not self.pid:
            raise ValueError('Notes isn’t open.')
        if not self.pid or self.desktop.foreground() != self.pid:
            mac.open_app('notes', {})
            if not self.until(lambda: ms.bundle(self.desktop.foreground()) == NOTES, 8):
                raise ValueError('I couldn’t bring Notes to the front.')
            self.pid = self.desktop.foreground()

    @property
    def app(self):
        from ApplicationServices import AXUIElementCreateApplication
        return AXUIElementCreateApplication(self.pid)

    def window(self):
        window = self.until(lambda: ms.attribute(self.app, 'AXFocusedWindow') or next(iter(ms.attribute(self.app, 'AXWindows') or []), None))
        if not window:
            raise ValueError('Open a Notes window first.')
        return window

    def set(self, element, name, value):
        from ApplicationServices import AXUIElementSetAttributeValue
        return not AXUIElementSetAttributeValue(element, name, value)

    def menu(self, titles, letter=None):
        """Choose a menu item by its title, or by its ⌘ letter when the title changes ("Undo Typing")."""
        from ApplicationServices import AXUIElementPerformAction
        def find(element, depth=6):
            for child in ms.attribute(element, 'AXChildren') or []:
                if ms.attribute(child, 'AXRole') == 'AXMenuItem' and ms.attribute(child, 'AXTitle') in titles:
                    return child
                found = find(child, depth - 1) if depth else None
                if found is not None:
                    return found
            return None
        item = ms.menu_command(self.pid, letter) if letter else find(ms.attribute(self.app, 'AXMenuBar'))
        if item is None:
            raise ValueError(f'I couldn’t find “{titles[0]}” in the Notes menus.')
        if not self.until(lambda: ms.attribute(item, 'AXEnabled'), 1.5) or AXUIElementPerformAction(item, 'AXPress'):
            raise ValueError(f'Notes can’t do “{titles[0]}” here.')
        self.pause(0.15)

    # -- the text --

    def body(self):
        def is_note(e):
            return ms.attribute(e, 'AXRole') == 'AXTextArea' and identifier(e).startswith('Note[')
        focused = ms.attribute(self.app, 'AXFocusedUIElement')  # Much quicker than searching the window.
        return focused if focused is not None and is_note(focused) else descend(self.window(), is_note)

    def into_text(self):
        """Put the cursor at the end of the open note, if it isn't in the text yet."""
        body = self.body()
        if body is None:
            raise ValueError('Open a note first. Say “new note”.')
        self.set(body, 'AXFocused', True)
        self.until(lambda: ms.writing_box(self.pid), 1.5)
        box = ms.TextBox(element=body)
        box.choose(box.length() or 0, 0)

    def open_text(self):
        """Read the note that is open."""
        element = self.until(self.body, 1.5)
        if element is None:
            raise ValueError('Open a note first. I can’t read a locked one.')
        self.box = ms.TextBox(element=element)
        self.text = str(ms.attribute(element, 'AXValue') or '')
        if self.box.length() != ms.size(self.text):
            raise ValueError('I couldn’t read this note properly, so I left it alone.')
        start, length = self.box.selection() or (0, 0)
        self.selection = self.index(start), self.index(start + length)

    def index(self, units):
        """Notes counts an emoji as two letters; Python counts one."""
        return len(self.text.encode('utf-16-le')[:units*2].decode('utf-16-le', 'ignore'))

    def change(self, start, end, new):
        before, old = ms.size(self.text[:start]), ms.size(self.text[start:end])
        if self.box.length() != ms.size(self.text) or not self.box.replace(before, old, new):
            raise ValueError('The note changed meanwhile, so I stopped.')
        self.text = self.text[:start] + new + self.text[end:]
        if not self.until(lambda: self.box.length() == ms.size(self.text), 1.5):
            raise ValueError('Notes didn’t accept all of that change. Say “undo” if it looks wrong.')

    def select(self, start, end):
        self.set(self.box.element, 'AXFocused', True)
        self.box.choose(ms.size(self.text[:start]), ms.size(self.text[start:end]))
        self.pause(0.1)

    # -- the list of notes --

    def rows(self):
        """(row, note id, title) for every note in the list that is showing."""
        table = descend(self.window(), lambda e: identifier(e).startswith('ICMNoteList') and ms.attribute(e, 'AXRole') == 'AXTable', 6)
        if table is None:
            raise ValueError('I can’t see the list of notes. Say “list view” first.')
        found = []
        for row in ms.attribute(table, 'AXRows') or []:
            cell = descend(row, lambda e: 'Note[id=' in identifier(e), 3)
            if cell is not None:
                title = next((ms.attribute(c, 'AXValue') for c in ms.attribute(cell, 'AXChildren') or [] if ms.attribute(c, 'AXRole') == 'AXStaticText'), '')
                found.append((row, re.search(r'Note\[id=[^\]]+\]', identifier(cell))[0], str(title or 'New Note')))
        return found

    def named(self, asked):
        scored = [(computer.closeness(asked, title), -place, row, note, title) for place, (row, note, title) in enumerate(self.rows())]
        best = max(scored, key=lambda s: s[:2], default=(0,))
        if not best[0]:
            raise ValueError(f'I couldn’t find a note called “{asked}” in this folder.')
        return best[2:]

    def show(self, row, note):
        self.set(row, 'AXSelected', True)
        if not self.until(lambda: (body := self.body()) is not None and identifier(body) == note, 2):
            raise ValueError('That note didn’t open. It may be locked.')


def in_text(value):
    """Whether this changes or uses the text, so the owner must be in Notes already."""
    action, *rest = value.split('|')
    return action in ('title', 'add_title', 'replace', 'delete', 'select', 'copy', 'cut', 'cursor', 'insert', 'style') or action == 'menu' and rest[0] in TEXT_MENUS


def run(desktop, value, target, stop=None):
    """Carry out one 'note_edit' command and return what was done."""
    action, *rest = value.split('|')
    notes = Notes(desktop, stop)
    if action == 'new':
        pid = ms.new_page(desktop, 'notes', stop or ms.threading.Event())
        if rest[0]:
            ms.TextBox(pid).replace(0, 0, rest[0] + '\n')
        return f'Started a new note called “{rest[0]}”.' if rest[0] else 'Started a new note.'
    notes.come_forward(target if in_text(value) else None, must_run=action in ('quit', 'window'))
    if action == 'quit':
        notes.menu(['Quit Notes'], 'Q')
        return 'Closed Notes.'
    if action == 'window':
        if rest[0] == 'hide':
            notes.menu(['Hide Notes'], 'H')
        else:
            mac.window_action({'close': 'close_window'}.get(rest[0], rest[0]), notes.pid)
        return {'close': 'Closed the Notes window.', 'hide': 'Hid Notes.', 'minimize': 'Minimized Notes.'}.get(rest[0], 'Made Notes bigger.')
    if action == 'open':
        row, note, title = notes.named(rest[0])
        notes.show(row, note)
        return f'Opened “{title}”.'
    if action == 'step':
        rows, body = notes.rows(), notes.body()
        here = next((n for n, (_, note, _) in enumerate(rows) if body is not None and note == identifier(body)), -1)
        there = here + (1 if rest[0] == 'next' else -1)
        if not 0 <= there < len(rows):
            raise ValueError(f'There is no {rest[0]} note.')
        notes.show(*rows[there][:2])
        return f'Opened “{rows[there][2]}”.'
    if action == 'search':
        field = descend(notes.window(), lambda e: ms.attribute(e, 'AXSubrole') == 'AXSearchField')
        if field is None or not notes.set(field, 'AXFocused', True) or not notes.set(field, 'AXValue', rest[0]):
            raise ValueError('I couldn’t use the search box in Notes.')
        return f'Searching your notes for “{rest[0]}”.' if rest[0] else 'Cleared the search.'
    if action == 'menu':
        _, titles, done = MENUS[rest[0]]
        if rest[0] in TEXT_MENUS:
            notes.open_text()
            notes.set(notes.box.element, 'AXFocused', True)
        notes.menu(titles)
        return done

    notes.open_text()
    text = notes.text
    if action == 'cursor':
        at = {'start': 0, 'end': len(text), 'here': notes.selection[1]}[rest[0]]
        notes.select(at, at)
        return 'Moved to the ' + rest[0] + ' of the note.' if rest[0] != 'here' else 'Nothing is selected now.'
    if action == 'insert':
        new = '\n' if rest[0] == 'line' else '\n\n'
        notes.change(*notes.selection, new)
        return f'Started a new {rest[0]}.'
    if action == 'title':
        start, end = locate(text, notes.selection, 'title||') if text.strip() else (0, 0)
        notes.change(start, end, rest[0])
        return f'The title is now “{rest[0]}”.'
    if action == 'add_title':
        notes.change(0, 0, rest[0] + '\n')
        notes.select(0, len(rest[0]))
        notes.menu(['Title'])
        notes.select(len(notes.text), len(notes.text))
        return f'Added the title “{rest[0]}”.'
    if action == 'replace':
        found = [m.span() for m in phrase(rest[0]).finditer(text)]
        if not found:
            raise ValueError(f'I couldn’t find “{rest[0]}” in this note.')
        for start, end in reversed(found[-200:]):  # From the end, so earlier places stay where they are.
            notes.change(start, end, rest[1])
        return f'Replaced “{rest[0]}” with “{rest[1]}”' + (f' in {len(found)} places.' if len(found) > 1 else '.')
    style = rest.pop(0) if action == 'style' else ''
    part = '|'.join(rest)
    kind, words = rest[0], rest[1]
    if style and kind == 'selection' and STYLES[style][1] and notes.selection[0] == notes.selection[1]:
        start, end = notes.selection  # A heading or list applies to the line with the cursor.
    else:
        start, end = locate(text, notes.selection, part)
    what = {'text': f'“{words}”', 'every': f'every “{words}”', 'selection': 'the selected text', 'all': 'the whole note', 'title': 'the title'}.get(kind) or {
        'this': f'this {kind}', 'nth': f'{kind} {rest[2]}'}.get(words) or f'the {words} {kind if rest[2] == "1" else rest[2] + " " + kind + "s"}'
    if action == 'delete':
        places = [m.span() for m in phrase(words).finditer(text)] if kind in ('text', 'every') else []
        for start, end in reversed(places[-200:]) if kind == 'every' else [(start, end)]:
            notes.change(*with_gap(notes.text, start, end, kind), '')
        more = f' It is still there {len(places)-1} more time{"s" if len(places) > 2 else ""}; say “remove every {words}” to delete them all.' if kind == 'text' and len(places) > 1 else ''
        return f'Deleted {what}.{more}'
    if action == 'read':
        result = Reading(f'Reading {what}. Say “stop” to stop.')
        result.words = text[start:end]
        return result
    notes.select(start, end)
    if action == 'style':
        notes.menu(STYLES[style][0])
        if kind != 'selection':
            notes.select(end, end)
        return f'Changed {what if start != end else "this line"}: {style}.'
    if action in ('copy', 'cut'):
        notes.menu([action.capitalize()], action == 'copy' and 'C' or 'X')
        return f'{"Copied" if action == "copy" else "Cut"} {what}.'
    return f'Selected {what}.'


def prepare(desktop, value, target, stop=None):
    """Work out exactly which note is meant. Nothing changes yet."""
    action, asked = value.split('|')
    notes = Notes(desktop, stop)
    notes.come_forward(None if asked else target)
    if asked:
        _, note, title = notes.named(asked)
        return NoteChange(action, note, title)
    notes.open_text()
    if action == 'clear' and not notes.text.strip():
        raise ValueError('This note is already empty.')
    first = re.search(r'\S[^\n]*', notes.text)
    return NoteChange(action, identifier(notes.box.element), first[0].strip()[:60] if first else 'New Note')


def apply(desktop, change, stop=None):
    """Runs only after a yes, and only on the note that was named in the question."""
    from ApplicationServices import AXUIElementCopyActionNames, AXUIElementPerformAction
    notes = Notes(desktop, stop)
    notes.come_forward()
    if change.action == 'clear':
        notes.open_text()
        if identifier(notes.box.element) != change.note:
            raise ValueError('Another note is open now, so nothing was cleared.')
        notes.change(0, len(notes.text), '')
        return f'Cleared “{change.title}”. Say “undo” to get it back.'
    row = next((row for row, note, _ in notes.rows() if note == change.note), None)
    if row is None:
        raise ValueError('I couldn’t find that note in the list any more, so nothing was deleted.')
    notes.set(row, 'AXSelected', True)
    notes.pause(0.3)
    trash = next((name for name in AXUIElementCopyActionNames(row, None)[1] or [] if name.startswith('Name:trash')), None)
    if not trash or AXUIElementPerformAction(row, trash):
        raise ValueError('Notes didn’t let me delete that note.')
    def asking():
        return any(ms.attribute(child, 'AXRole') == 'AXSheet' for child in ms.attribute(notes.window(), 'AXChildren') or [])
    gone = notes.until(lambda: asking() or all(note != change.note for _, note, _ in notes.rows()), 3)
    if asking():
        return 'Notes is asking you something about this note. Please answer it in the Notes window.'
    if not gone:
        raise ValueError('That note is still there. Try deleting it in Notes.')
    return f'Deleted “{change.title}”. It is in Recently Deleted.'
