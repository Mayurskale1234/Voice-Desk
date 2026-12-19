# Step 11 · Dashboard

> **You'll build:** a real app. A sidebar with **Assistant, Reminders, Commands, Activity and Settings** pages, a live status ("Hands-free is on", "Speaking"…), a settings page with checks, setup buttons, and a `Start_Assistant.pyw` you can double-click.
> **Time:** about 90 minutes
> **Starts from:** your step 10
> **Reference:** the finished `dashboard.py` → `Dashboard`, `build_shell`, `show_page`, `validated_settings`, `save_settings`, `start_job`, `run_script`, `sync_state`; `theme.py` (colours and widget styles; optional extra); `Start_Assistant.pyw`; `check_setup.py`

## 1. Learn the idea

So far, `app.py` does everything: listening, commands, reminders *and* drawing the window. As programs grow, that becomes hard to change. Good programs **separate the UI (what you see) from the logic (what it does)**:

```
app.py (Assistant)                         dashboard.py (Dashboard)
  the brain: voice, commands,      ◄──►      the face: pages, buttons, settings,
  reminders, confirmations                   status, colours
  knows nothing about colours                 asks the brain to do things
```

`Dashboard` gets a reference to the `Assistant` (`self.app`) and calls its methods (`app.stop_handsfree()`, `app.submit()`). The Assistant calls back only a few hooks (`dashboard.on_report`, `dashboard.update_tasks`, `dashboard.sync_state`). You could redesign the whole look without touching how commands work.

**Pages without reloading.** All five pages are built once, stacked on top of each other in the same grid cell. Switching pages just raises one to the top with `tkraise()`, like cards in a pile.

**Status that's always right.** Instead of every piece of code updating the status label, `sync_state()` runs inside `poll()` (every 200 ms) and *works out* the status from the app's state, in priority order:

```
setup running?        → "Setup in progress"
speaking?             → "Speaking"
busy?                 → "Working on your request"
hands-free on?        → "Hands-free is on"
otherwise             → "Ready when you are"
```

The state can never get "stuck" showing the wrong thing.

**Never trust a settings form.** Users type anything. `validated_settings()` checks every value *before* it's saved to `config.json`: the wake phrase must be 1–3 English words, sensitivity between 0.001 and 0.2, recording length 3–30 s, voice speed 80–300, and the speech model `base.en` or `small.en`. If anything is wrong, nothing is saved and the user sees why.

**Long jobs in the background.** Downloading the speech model or checking setup can take minutes. `start_job()` runs them on a thread and `run_script()` runs the script as a separate process, so the window stays responsive (step 1's golden rule again).

**No command window.** On Windows, `.py` files open with `python.exe` (with a black console), but `.pyw` files open with `pythonw.exe` (no console). `Start_Assistant.pyw` runs `app.py` and, if starting fails, shows the error in a message box, since there's no console to print to.

### Try it without a computer

**Paper prototype (15 minutes).** In pairs, draw the five pages on separate sheets of paper. One student is the "user" and tries to do tasks: "set a reminder", "change the wake word to Jarvis", "find out why the last command failed". The other student is "the computer" and swaps sheets as the user "clicks".

Which task needed the most clicks? Which page was confusing? Change the drawings, then try again with another pair. This is how real designers test apps before writing code.

## 2. Design it in your own words

1. What belongs in `app.py` (the brain) and what in `dashboard.py` (the face)?
2. Draw the five pages. What goes on each one?
3. Write the rules for the status label, in priority order.
4. List every setting the Settings page offers, and the allowed values for each.
5. Which jobs are slow, and how do you keep the window responsive while they run?
6. What should a user see if the app can't start when they double-click it?

**Turning it into a prompt.** Your prompt should mention:

- a new `dashboard.py` with a `Dashboard(app)` class: a sidebar with five page buttons, pages stacked in one grid cell and raised with `tkraise`, a header and a status footer,
- an Assistant page (big mic status, last heard, last result, input box, Start hands-free, confirm button), Reminders, Commands (example phrases you can click), Activity (the log), Settings,
- `validated_settings(current, values, microphone)` with the rules from question 4, tested in `test_settings.py`,
- `save_settings`, `start_job`, `run_script` (for `check_setup.py` and `download_voice_model.py`), microphone list, online switches,
- `sync_state()` called from `poll()`,
- `check_setup.py`: a read-only check of packages and Ollama,
- `Start_Assistant.pyw` with an error message box,
- a dark colour theme defined once at the top of `dashboard.py`.

## 3. Build it with your coding agent

| File | New or changed | What it does |
|---|---|---|
| `dashboard.py` | New | Pages, sidebar, settings with validation, setup jobs, `sync_state` |
| `app.py` | Changed | Creates `Dashboard(self)`; calls its hooks from `report`, `refresh`, `poll` |
| `check_setup.py` | New | Read-only check: Python, packages, Ollama models |
| `Start_Assistant.pyw` | New | Double-click launcher without a console window |
| `test_settings.py` | New | Tests that bad settings are refused before saving |

**Run it:** double-click `Start_Assistant.pyw`.

**What you should see:** a dark window with a sidebar. Status changes as you use it. On Settings, type `0.9` as sensitivity and save: a message explains the allowed range, and `config.json` is unchanged. Click **Check installed requirements**: the window stays responsive and the results appear on Activity.

> **Stuck?** If double-clicking does nothing, right-click `Start_Assistant.pyw` → Open with → Python. Compare with `build_shell` and `validated_settings` in the finished `dashboard.py`.

## 4. Read and explain

1. In `build_shell`, find where the five pages are created. Why do they all use `row=0, column=0`?
2. In `show_page`, which single line makes a page visible?
3. In `sync_state`, why is "Setup in progress" checked *before* "Speaking"?
4. In `validated_settings`, find `result = dict(current)`. Why copy the current settings instead of building new ones from the form?
5. In `save_settings`, find `self.app.voice.model = None`. When does it run, and why?
6. `start_job` puts `'ui_job_done'` into `app.events`, not into the dashboard directly. Why?

## 5. Tinker

Predict, test, then change it back.

1. Change the `ACCENT` colour at the top of `dashboard.py` to your favourite colour.
2. Change the wake phrase to `jarvis` on the Settings page and save. Say "Jarvis, open notepad".
3. Type `hey there buddy friend` (4 words) as the wake phrase and save.
4. Swap the order of the `speaking` and `busy` checks in `sync_state`. Say a command that gets a spoken reply and watch the status.

## 6. Checkpoint ✓

- [ ] Five pages switch instantly from the sidebar
- [ ] The status always matches what the app is doing
- [ ] Invalid settings are refused with a clear message and not saved
- [ ] Setup jobs run without freezing the window
- [ ] Double-clicking `Start_Assistant.pyw` opens the app with no console
- [ ] `test_settings.py` passes
- [ ] You can explain why UI and logic live in separate files

**Next step:** the bonus. Play an exact song on Spotify by voice, with a proper, safe sign-in.

## Words to know

- **UI (user interface)**: everything the user sees and clicks.
- **Separation of concerns**: keeping different jobs in different parts of the code.
- **Derived state**: a value worked out from other values each time, instead of stored.
- **Validation**: checking input before using or saving it.
- **Paper prototype**: a sketch of an app on paper, used to test ideas before coding.
- **`.pyw`**: a Python file Windows runs without opening a console window.

<details>
<summary>Answer key (for teachers)</summary>

**Section 4**

1. All pages sit in the same grid cell, stacked on top of each other. Only the top one is visible, so switching is just changing which is on top.
2. `self.pages[name].tkraise()`.
3. While a setup job runs, other states are less relevant and the user must wait for setup to finish. Order sets priority: the first true condition wins.
4. `config.json` contains settings the form doesn't show (`applications`, `folders`, `chrome_path`, the saved Spotify player…). Starting from a copy keeps them; only the form's fields are replaced. (`test_preserves_advanced_paths_and_saved_player` checks this.)
5. When the Whisper model name changed. Clearing the loaded model makes `Voice.load()` load the new one next time instead of continuing with the old model.
6. Only the UI thread may touch widgets (step 1). `start_job` runs on a background thread, so it sends a message; `poll` → `handle_event` → `dashboard.handle_event` updates the window safely.

**Section 5**

1. Every highlighted element (title, active page, mic ring) changes, because the colour is defined once.
2. Works after saving: `wake_command` reads `wake_phrase` from the config.
3. Refused: "Use a wake phrase of one to three English words." Nothing is saved.
4. While the reply is spoken the app may still be `busy`, so the status shows "Working on your request" instead of "Speaking". Order matters.
</details>
