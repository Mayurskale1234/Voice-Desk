# Step 5 · Exact Commands

> **You'll build:** real control. "Assistant, copy", "new tab", "press enter", "volume up", "scroll down three", "open Notepad" and "type Hello world" all work.
> **Time:** about 90 minutes
> **Starts from:** your step 4
> **Reference:** the finished `desktop.py` → `SHORTCUTS`, `KEYS`, `ALIASES`, `Command`, `validate`, `fast_command`, `Desktop.execute`

## 1. Learn the idea

A program that can press any key is powerful, and dangerous. So Voice Desk uses an **allow-list**: a fixed list of commands it knows. Anything not on the list is refused.

Every command becomes a tiny, simple object:

```python
Command(name='copy')                  # no value needed
Command(name='scroll_down', value='3')
Command(name='type', value='Hello world')
Command(name='open_app', value='notepad')
```

Turning words into commands is a chain of lookups, tried in order:

```
"type Hello world"   → starts with "type "?   → Command('type', 'Hello world')
"select all"         → in ALIASES?            → Command('select_all')
"copy"               → spaces→_ is a name?    → Command('copy')
"press enter"        → "press " + a key?      → Command('enter')
"scroll down three"  → pattern + number word  → Command('scroll_down', '3')
"open notepad"       → "open " + known app?   → Command('open_app', 'notepad')
anything else        → None  (later: ask the AI, step 7)
```

Then **every** command goes through `validate()` before anything happens: is the name on the list? Is the value the right shape? (Dictation must be printable text; a scroll amount must be 1–500; an app name must be short lowercase letters.)

Finally `Desktop.execute()` does it, using **PyAutoGUI**, a library that presses keys and moves the mouse as if a person did. Each name maps to something fixed:

```python
SHORTCUTS = {'copy': ('ctrl', 'c'), 'new_tab': ('ctrl', 't'), ...}
KEYS      = {'enter': 'enter', 'volume_up': 'volumeup', ...}
```

Apps open from a fixed table (`notepad` → `notepad.exe`), never from a path someone said.

**Dictation is literal.** Whatever follows "type" is typed exactly as heard. Nothing rewrites it.

**The fail-safe.** PyAutoGUI stops if you push the mouse into the top-left corner of the screen. Never turn this off.

### Try it without a computer

**The vending machine (10 minutes).** Make a "menu" card with 8 buttons (A1 = water, A2 = juice…). One student is the machine and may only respond to exact button codes. Others try ordering in different ways: "A1", "a one", "water please", "give me everything for free".

Which orders should the machine accept? How could it accept "a one" safely? (Add it to the alias list.) Why should it refuse "give me everything"? That's an allow-list.

## 2. Design it in your own words

1. What two pieces of information does every command need?
2. List the steps, in order, that turn a sentence into a command. What happens if nothing matches?
3. What should `validate()` check for dictation? For scrolling? For opening an app?
4. Why should app names map to fixed `.exe` names instead of accepting any path?
5. Which commands should be checked by a unit test?

**Turning it into a prompt.** Your prompt should mention:

- a frozen `Command(name, value='')` dataclass and a `NAMES` allow-list in `desktop.py`,
- `SHORTCUTS`, `KEYS`, `ALIASES` and `APP_EXES` tables (start with about 10 of each, you can add more later),
- `fast_command(text)` trying: `type …`, aliases, plain names, `press …`, movement with a number (digits or one–ten), `open <app>`,
- `validate(command)` with the rules from question 3,
- `Desktop.execute(command)` using PyAutoGUI with `FAILSAFE = True`, typing in chunks of 20 characters,
- in `app.py`: after the wake word, run `fast_command` and execute the result on a background thread; unknown phrases say "I don't know that command yet",
- "stop listening" and "show assistant" as commands,
- unit tests for `fast_command` and `validate`, with PyAutoGUI faked so tests never press real keys.

## 3. Build it with your coding agent

| File | New or changed | What it does |
|---|---|---|
| `desktop.py` | Changed | Tables, `Command`, `validate`, `fast_command`, `Desktop.execute`, simple `open_app` |
| `requirements.txt` | New | Lists `faster-whisper`, `sounddevice`, `numpy`, `pyttsx3`, `PyAutoGUI` |
| `app.py` | Changed | Runs `fast_command` after the wake word and executes on a thread |
| `test_desktop.py` | New | Tests for phrases → commands and for rejected inputs |

**Run it:** open Notepad, click into it, then start hands-free in Voice Desk. Say "Assistant, type Hello world", "Assistant, select all", "Assistant, copy", "Assistant, press enter", "Assistant, paste".

**What you should see:** the text appears in Notepad, gets selected, copied and pasted. "Assistant, volume up" changes the volume. "Assistant, open calculator" opens the calculator. "Assistant, make me a sandwich" politely fails.

> **Stuck?** Keys might go to the Voice Desk window instead of Notepad. That's exactly the problem step 6 fixes. For now, click into Notepad after starting hands-free. Compare with `fast_command` in the finished `desktop.py`.

## 4. Read and explain

1. In `fast_command`, why is the `type ` check *first*, before everything else?
2. Notice `raw` and `lower`. Dictation uses `raw[5:]`, commands use `lower`. Why the difference?
3. Find the `re.fullmatch(r'(grid|scroll up|…) (\d+|one|two|…)', lower)` line and the `WORDS` table. Trace "scroll down three" all the way to a `Command`.
4. In `validate`, find the check for `type`. Which characters are refused, and why might that be a good idea?
5. In `Desktop.execute`, why does typing happen in chunks of 20 characters instead of all at once?
6. What happens if the AI or a typo produces `Command('format_disk')`? Point to the line that stops it.

## 5. Tinker

Predict, test, then change it back.

1. Add a new alias: `'copy that': 'copy'`. Say "Assistant, copy that".
2. Add `'paint': 'mspaint.exe'` to `APP_EXES` (if it's not there) and say "Assistant, open paint".
3. In `execute`, change the `20` chunk size to `1` and dictate a sentence. Then try `500`.
4. Start a long dictation and push the mouse into the top-left corner while it types.

## 6. Checkpoint ✓

- [ ] Editing, keys, browser tabs, window keys, volume and scrolling work by voice
- [ ] "Type …" types exactly what you said into the active app
- [ ] "Open notepad / calculator / chrome" opens the app
- [ ] Unknown commands are refused with a helpful reply
- [ ] The corner fail-safe stops typing
- [ ] `python -m unittest -v` passes, and the tests never press real keys
- [ ] You can explain what an allow-list is and why it's safer

**Next step:** sometimes the keys land in the wrong window. Next, the assistant makes sure it acts on the app you meant.

## Words to know

- **Allow-list**: a list of the only things that are permitted; everything else is refused.
- **Validation**: checking that input has the right type, length and shape before using it.
- **Dataclass**: a short way to write a Python class that just holds values.
- **Hotkey / shortcut**: a key combination like Ctrl+C.
- **Fail-safe**: a built-in emergency stop.
- **Mock / fake**: a pretend version of something (like PyAutoGUI) used in tests.

<details>
<summary>Answer key (for teachers)</summary>

**Section 4**

1. Dictation can contain any words, including ones that look like commands ("type copy that file"). Checking `type ` first guarantees the rest of the sentence is typed, never executed.
2. `lower` is for matching (case shouldn't matter, trailing punctuation removed). Dictation must keep the user's capitals and punctuation, so it uses the original `raw`.
3. `lower` = `"scroll down three"`. The regex captures `match[1] = "scroll down"`, `match[2] = "three"`. `WORDS.get("three")` = 3 → `"3"`. `Command("scroll_down", "3")`, then `validate` checks 1 ≤ 3 ≤ 500.
4. Any character with code below 32 or above 126: control characters (like newline, tab, escape) and non-ASCII. Control characters could trigger key actions (a newline = Enter) that the user didn't intend; the user says "press enter" separately.
5. Between chunks it checks `cancel_event` and that the foreground window hasn't changed, and PyAutoGUI checks the corner fail-safe. Long text can be stopped part-way.
6. `validate`: `if command.name not in NAMES … raise ValueError('Unsupported desktop command.')`. It's called at the start of `execute`.

**Section 5**

1. Works: aliases are just a dictionary lookup.
2. Opens Paint: the name maps to a fixed executable.
3. Size 1 is slower (a check between every character). 500 means one big chunk: stop/fail-safe/focus checks only happen before it starts.
4. PyAutoGUI raises `FailSafeException` and typing stops; the error appears in the log.
</details>
