# Step 6 · The Right Window

> **You'll build:** commands always land in the app you were using when you started speaking, never in Voice Desk itself or in a window that popped up meanwhile.
> **Time:** about 60–90 minutes
> **Starts from:** your step 5
> **Reference:** the finished `desktop.py` → `Desktop.foreground`, `is_ours`, `title`, `focus`, `open_app`; `app.py` → `poll`, `target`

## 1. Learn the idea

Windows sends key presses to exactly one window: the **foreground window** (the one with **focus**, usually with a highlighted title bar). PyAutoGUI just presses keys. It doesn't know *which* window will get them.

That causes real problems:

- You click Voice Desk's Start button. Now Voice Desk has focus, and "type hello" types into Voice Desk.
- You say "Assistant, close tab" in Chrome. While Whisper is thinking, a chat window pops up. The key goes to the chat.

Voice Desk solves this with a **target**: the window that should receive the command, decided *when listening starts*.

```
every 200 ms (poll):   if the foreground window is not ours → remember it as last_target
when listening starts: target = foreground window, or last_target if Voice Desk has focus
before acting:         focus(target)
                         ├─ target is Voice Desk itself?          → refuse
                         ├─ someone switched to another app?       → refuse ("repeat the command")
                         ├─ target closed?                         → refuse
                         ├─ target minimized?                      → restore it
                         └─ bring target to front, check it worked → else refuse
```

Every window has a number called a **handle** (`hwnd`). We get it with Windows' own functions through `ctypes`, which lets Python call functions inside Windows DLLs (`user32.dll`). `GetWindowThreadProcessId` tells us which program owns a window, so `is_ours` can compare it with our own process id.

**Better to refuse than to guess.** If anything looks wrong, the command is refused with a clear message, instead of typing into the wrong place. During dictation, the foreground window is checked again before every 20-character chunk.

**Some commands don't need a window:** volume, media keys, opening apps and websites work no matter what's focused (`GLOBAL_ACTIONS`).

**Opening apps safely.** `open_app` looks up the `.exe` in three places: a path you wrote yourself in `config.json`'s `applications`, then Windows' `PATH`, then the Windows "App Paths" registry. It must end in `.exe` and exist. Nothing the user says becomes a path.

### Try it without a computer

**Passing notes (10 minutes).** The class sits in a circle. The "assistant" student must deliver a note to the student who *raised their hand when the message was written*. While the assistant walks, the teacher swaps two students' seats.

Rule A: give it to whoever sits in that seat now. Rule B: if the seat changed, come back and ask. Which rule can deliver a note to the wrong person? Which one is annoying but safe?

## 2. Design it in your own words

1. Why must the target be chosen when listening *starts*, not when the command is ready?
2. What should happen if Voice Desk itself has focus when you speak?
3. List every situation in which `focus()` should refuse.
4. Which commands don't need a target window at all?
5. Where may `open_app` find an `.exe`, and what must be true about it?

**Turning it into a prompt.** Your prompt should mention:

- `Desktop.foreground()`, `is_ours(hwnd)` and `title(hwnd)` using `ctypes.windll.user32`,
- `poll()` remembering `last_target` when the foreground window isn't ours, and `target()` in `app.py`,
- passing the target with every command from listening to execution,
- `Desktop.focus(target)` with the refusal rules from question 3, restoring minimized windows,
- `GLOBAL_ACTIONS` that skip focus,
- re-checking the foreground before every typing chunk,
- `open_app(name)` checking `config.json` → `applications`, then `shutil.which`, then the App Paths registry, `.exe` only,
- `minimize window` / `maximize window` acting on the target with `ShowWindow`.

## 3. Build it with your coding agent

| File | New or changed | What it does |
|---|---|---|
| `desktop.py` | Changed | `foreground`, `is_ours`, `title`, `focus`, safer `open_app`, `GLOBAL_ACTIONS` |
| `app.py` | Changed | `last_target`, `target()`, passes the target through to `execute` |
| `config.json` | Changed | Adds an empty `applications` object |
| `test_desktop.py` | Changed | Tests that a command refuses to run against our own window (faked) |

**Run it:** click into Notepad, then click Start hands-free in Voice Desk (Voice Desk now has focus). Say "Assistant, type Hello from the right window".

**What you should see:** the text appears in Notepad, not in Voice Desk. Now say "Assistant, type a very long sentence about my weekend plans and my favourite food" and, while it types, click on another window: it stops with "Window changed during dictation".

> **Stuck?** Windows sometimes blocks programs from stealing focus. If you see "Windows blocked focus restoration", click into the target app yourself. Compare with `Desktop.focus` in the finished `desktop.py`.

## 4. Read and explain

1. In `poll()`, find the two lines that update `self.last_target`. Why check `is_ours`?
2. In `focus()`, find the check `if current and not self.is_ours(current)`. In plain words, what situation does it catch?
3. Why does `focus()` wait (`time.sleep(0.2)`) and then check `foreground()` again?
4. In `execute`, find `if name not in GLOBAL_ACTIONS: self.focus(target)`. Give two commands that skip it, and say why that's fine.
5. In `open_app`, which check stops a `.bat` or `.ps1` file from being launched?
6. Why is it better to refuse a command than to run it in whatever window has focus?

## 5. Tinker

Predict, test, then change it back.

1. Open Notepad and Paint. Click Notepad, start hands-free, then click Paint *while* saying "Assistant, type hello".
2. Minimize Notepad right after saying "Assistant, type hello" (before it types).
3. Add your favourite program to `applications` in `config.json`, e.g. `"obs": "C:/Program Files/obs-studio/bin/64bit/obs64.exe"`, and add `obs` to the names `fast_command` accepts. Say "Assistant, open obs".
4. Change `time.sleep(0.2)` to `0`. Does focus restoring still work every time?

## 6. Checkpoint ✓

- [ ] Commands go to the app you were in, even if you clicked Voice Desk to start
- [ ] A different app grabbing focus makes the command refuse, not misfire
- [ ] Dictation stops if the window changes mid-sentence
- [ ] Volume, media and open-app commands work from anywhere
- [ ] Only real `.exe` files from fixed places can be opened
- [ ] You can explain "foreground window" and "refuse rather than guess"

**Next step:** you must say the exact phrases. Next, a local AI model understands free wording.

## Words to know

- **Focus / foreground window**: the window that receives keyboard input.
- **Window handle (hwnd)**: Windows' id number for a window.
- **Process id (pid)**: Windows' id number for a running program.
- **ctypes**: a Python module for calling functions inside system libraries (DLLs).
- **Registry**: Windows' built-in settings database.
- **Race condition**: a bug where the result depends on what happens to happen first.

<details>
<summary>Answer key (for teachers)</summary>

**Section 4**

1. `foreground = self.desktop.foreground()` then `if foreground and not self.desktop.is_ours(foreground): self.last_target = foreground`. We want to remember the last *other* app the user used, not Voice Desk itself, so clicking Voice Desk's buttons doesn't make it the target.
2. The user (or a pop-up) switched to a *different external app* since listening started. Acting would hit the wrong app, so it refuses and asks to repeat.
3. `SetForegroundWindow` can silently fail (Windows limits focus stealing) and switching takes a moment. Checking again confirms the target really has focus before any key is pressed.
4. For example `volume_up`, `mute`, `play_pause`, `open_app`, `website`, `lock`. Media and volume keys are handled by Windows globally, and opening an app or website creates its own window.
5. `Path(path).suffix.lower() != '.exe'` (plus `Path(path).is_file()`): anything that isn't an existing `.exe` raises an error.
6. A refused command costs a repeat. A misdirected one can type private text into a chat, close the wrong tab, or press keys in an app you didn't mean to touch, and can't be undone.

**Section 5**

1. The command is refused: "The active window changed while processing." (The target was Notepad; the current foreground is Paint, an external app.)
2. `focus()` sees `IsIconic` (minimized), restores it with `ShowWindow(…, 9)`, brings it to front and types.
3. Opens OBS through the configured path (if it's a real `.exe`).
4. It may sometimes fail the check because Windows hasn't finished switching yet, giving "Windows blocked focus restoration" more often.
</details>
