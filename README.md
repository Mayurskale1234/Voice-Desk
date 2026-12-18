# Voice Desk

A voice assistant for Windows 10/11 and macOS. You say "Assistant, …" and your laptop does it: open apps and folders, type what you say, press keys, scroll, click, control windows and music, search Google/YouTube/Spotify, and set spoken reminders.

Speech recognition (Whisper) and command understanding (Ollama) both run on your own computer, and no audio is saved or uploaded. Only the Google, YouTube and Spotify commands use the internet, and you can switch those off.

**Teaching this?** The `learn/` folder has a 12-step course in which students rebuild Voice Desk from scratch with a coding agent, learning each part first. See the [course map](#course-map) below, or start with [learn/README.md](learn/README.md).

## Run it

You need **Windows 10/11** or **macOS** (see [On a Mac](#on-a-mac)), **Python 3.12** with tkinter (included in the python.org installer), and **[Ollama](https://ollama.com/download)**.

**1. Clone and install**

```cmd
git clone https://github.com/eshalmin-basit/Voice-Desk.git
cd Voice-Desk
python -m pip install -r requirements.txt
```

Optional, for playing YouTube videos and Spotify songs directly:

```cmd
python -m pip install -r requirements-online.txt
```

**2. Get the AI models (once, with internet)**

```cmd
ollama pull llama3.2
python download_voice_model.py
```

**3. Check your setup.** This reads your setup and changes nothing.

```cmd
python check_setup.py
```

**4. Start it**

```cmd
python app.py
```

You can also double-click **`Start_Assistant.pyw`** to open it without a command window.

**5. Try it.** Click **Test speaking voice** (Settings page), then **Start hands-free** and say:

> Assistant, open Notepad
> Assistant, type Hello, this is my voice project.
> Assistant, stop listening

The [UI_GUIDE.md](UI_GUIDE.md) file walks through the dashboard on first run. To play Spotify songs directly, see [SPOTIFY_SETUP.md](SPOTIFY_SETUP.md) (needs Spotify Premium).

### On a Mac

The steps are the same, with `python3` in place of `python`. Python from python.org includes tkinter; with Homebrew, also run `brew install python-tk@3.12`. To start it by double-click, use **`Start_Assistant.command`**.

macOS asks for two permissions, for the app you start Voice Desk from (Terminal, VS Code, …):

- **Microphone:** asked the first time you record. Allow it.
- **Accessibility:** needed to type, click, press keys and move windows. Add the app in **System Settings → Privacy & Security → Accessibility**, then quit and reopen it. `python3 check_setup.py` tells you if this is still missing.

Commands work the same, with Mac equivalents: "open Notepad" opens TextEdit, "open File Explorer" opens Finder, and "open Paint" opens Preview. You can also say "open Safari", "open Finder" or "open TextEdit". Shortcuts use ⌘ (copy is ⌘C, back is ⌘[). Minimize, maximize, snap left/right and close window act on the front window directly. "Show desktop" hides other apps, and "lock computer" uses Control-⌘-Q. "Cancel shutdown" only exists on Windows. Shut down and restart go through the normal macOS request, so apps can still ask you to save.

## What you can say

Start every command with **"Assistant,"** in hands-free mode. Say one command at a time, then pause.

| Area | Example phrases |
|---|---|
| Apps | open Notepad · open Chrome · open Word · open Visual Studio Code · open Spotify app |
| Folders | open Documents · open Downloads · open Desktop |
| Dictation | type Hello, this is my project. |
| Editing | copy · paste · cut · select all · undo · redo · save · find |
| Keys | press enter · press tab · press escape · page down · home · end |
| Browser | new tab · next tab · close tab · go back · refresh · zoom in |
| Windows | switch window · minimize window · maximize window · snap left · show desktop |
| Mouse | scroll down · mouse right 100 · click · double click · right click |
| Precise clicking | show grid → grid five → grid two → click |
| Audio | volume up · mute · pause music · next track |
| Google / YouTube | search Google for solar systems · play study music on YouTube |
| Spotify | search Spotify for Ocean · play Ocean by Artist on Spotify · pause Spotify |
| Reminders | remind me to stretch in 2 minutes · save reminder · show my tasks |
| Confirm | confirm action · cancel action |
| Power | lock computer · restart computer · shut down computer *(asks for confirmation first)* |

Closing windows, lock, restart and shut down only run after you say **"Assistant, confirm action"** within 45 seconds. Moving the mouse to the top-left corner of the screen stops any further mouse/keyboard actions (the PyAutoGUI fail-safe).

## How the code is organised

```
Voice-Desk/
├── Start_Assistant.pyw        double-click launcher on Windows (no command window)
├── Start_Assistant.command    double-click launcher on macOS
├── app.py                     entry point: voice session, command flow, confirmations, grid overlay
├── dashboard.py               the window: Assistant, Reminders, Commands, Activity, Settings pages
├── voice.py                   microphone recording, silence detection, offline Whisper transcription
├── desktop.py                 exact phrases → commands, and the Windows keyboard/mouse/window actions
├── mac_desktop.py             the macOS versions: front app, open -a, ⌘ shortcuts, media keys, window moves
├── core.py                    local Ollama for free-form wording, reminder dates, task database
├── online.py                  Google, YouTube and Spotify search commands
├── spotify_control.py         optional Spotify playback through the official API
├── setup_spotify.py           one-time Spotify sign-in and player selection
├── check_setup.py             read-only check of packages and Ollama
├── download_voice_model.py    downloads the Whisper model into models/
├── config.json                every setting (model names, mic, wake phrase, app paths, online switches)
├── requirements.txt           core packages
├── requirements-online.txt    optional yt-dlp + spotipy
├── UI_GUIDE.md                dashboard walkthrough
├── SPOTIFY_SETUP.md           Spotify setup
├── learn/                     12-step course: teacher guide, tutor rules, one lesson per step
└── test_*.py                  automated tests (no real keyboard/mouse input)
```

### One command, start to finish

```
record()           microphone → audio until you pause                       (voice.py)
transcribe()       audio → text with offline Whisper                        (voice.py)
wake_command()     keep it only if it starts with "Assistant"               (desktop.py)
fast_command()     exact phrase? → command straight away, no AI needed      (desktop.py, online.py)
parse_command()    otherwise → local Ollama turns the wording into a command (core.py)
handle_control()   confirm if risky, then run it on the window you were in  (app.py → desktop.py)
```

Typed commands and the **Record voice** button enter at `process_text()` in `app.py` and follow the same path from `wake_command()` onwards.

### Where each concept lives

| Concept | File |
|---|---|
| Wake phrase "Assistant" | `desktop.py` → `wake_command` |
| Recording until you stop talking | `voice.py` → `Voice.record` |
| Offline speech-to-text | `voice.py` → `Voice.transcribe` |
| Fast exact-phrase commands | `desktop.py` → `fast_command`, `validate` |
| AI understanding of free wording | `core.py` → `parse_command` (Ollama on 127.0.0.1 only) |
| Typing, keys, mouse, windows | `desktop.py` → `Desktop.execute` |
| Acting on the right window | `desktop.py` → `Desktop.focus`, `app.py` → `target` |
| Numbered click grid | `app.py` → `show_grid`, `draw_grid`; `desktop.py` → `grid_cell` |
| Confirm before risky actions | `app.py` → `handle_control`, `execute_control` |
| Reminders and their times | `core.py` → `resolve_due`, `TaskStore` (saved in `tasks.sqlite3`) |
| Google / YouTube | `online.py` → `parse_online`, `run_online`, `youtube_play` |
| Spotify playback | `spotify_control.py` → `SpotifyControl.run` |
| Dashboard pages and settings | `dashboard.py` → `Dashboard` |

## Course map

Students rebuild the app from an empty folder in 12 steps. Each step has a lesson in [`learn/steps/`](learn/steps/) with the idea, an offline activity, design questions, explain-back questions, tinkering and a checklist. The teacher guide is [learn/README.md](learn/README.md).

| Step | Students build | Big idea |
|---|---|---|
| [01 Talk back](learn/steps/01-talk-back/LESSON.md) | Type a sentence, the laptop says it | The GUI event loop; text-to-speech |
| [02 Listen](learn/steps/02-listen/LESSON.md) | Record until you stop talking | Sound is numbers; loudness, thresholds |
| [03 Speech to text](learn/steps/03-speech-to-text/LESSON.md) | Your words appear on screen | How a speech model works; offline AI |
| [04 Wake word](learn/steps/04-wake-word/LESSON.md) | Hands-free, only reacts to "Assistant, …" | Threads; anchored pattern matching |
| [05 Exact commands](learn/steps/05-exact-commands/LESSON.md) | Copy, new tab, volume up, type … | Allow-lists and validation |
| [06 The right window](learn/steps/06-right-window/LESSON.md) | Commands land in the app you meant | Focus; refuse rather than guess |
| [07 Local AI](learn/steps/07-local-ai/LESSON.md) | Free wording understood by Ollama | An LLM as a classifier; never trust its output |
| [08 Reminders](learn/steps/08-reminders/LESSON.md) | Spoken reminders that survive restarts | Dates and times; databases |
| [09 Confirm and grid](learn/steps/09-confirm-and-grid/LESSON.md) | "Confirm action" and a 3×3 click grid | Human in the loop; divide and conquer |
| [10 Online services](learn/steps/10-online-services/LESSON.md) | Google, YouTube, Spotify search | URL encoding; privacy switches |
| [11 Dashboard](learn/steps/11-dashboard/LESSON.md) | Pages, settings, a double-click launcher | Separating UI from logic |
| [12 Spotify (bonus)](learn/steps/12-spotify/LESSON.md) | Play an exact song by voice | OAuth sign-in, tokens and scopes |

## Settings

Change settings on the dashboard's **Settings** page, or close the app and edit `config.json`:

| Key | What it does |
|---|---|
| `ollama_model` | local Ollama model (default `llama3.2:latest`) |
| `whisper_model` | speech model: `base.en` (fast) or `small.en` (more accurate, rerun `download_voice_model.py`) |
| `microphone_device` | input device number from `python -m sounddevice`, or `null` for default |
| `voice_threshold` | lower (e.g. `0.006`) if a quiet voice isn't picked up; raise it in a noisy room |
| `wake_phrase` | the word that starts every command (default `assistant`) |
| `allow_web`, `allow_youtube`, `allow_spotify` | set to `false` to keep it fully offline |
| `applications` | extra apps by name, e.g. `"obs": "C:/Program Files/obs-studio/bin/64bit/obs64.exe"` |
| `folders`, `chrome_path` | override folder and Chrome locations |

To stop Ollama itself from using cloud models, quit Ollama, run this once, then reopen it:

```cmd
powershell -NoProfile -Command "[Environment]::SetEnvironmentVariable('OLLAMA_NO_CLOUD', '1', 'User')"
```

## Tests

```cmd
python -m unittest -v
```

The tests cover command checks, reminders, confirmations and the app flow, with the keyboard and mouse faked.

## Troubleshooting

- **Missing voice model:** run `python download_voice_model.py` once with internet.
- **No microphone:** allow desktop apps to use the microphone in Windows Settings → Privacy (on a Mac: System Settings → Privacy & Security → Microphone). Run `python -m sounddevice` and put your device number in `microphone_device`.
- **Wrong words heard:** use a headset or a quieter room, or switch `whisper_model` to `small.en`.
- **Hands-free misses commands:** start with "Assistant", pause after the command, and wait for the reply before the next one.
- **Input goes to the wrong window:** click the app you want first, then speak.
- **Mac: nothing gets typed or clicked:** give Accessibility permission (see [On a Mac](#on-a-mac)) and restart the Terminal or editor you started it from.
- **Phrase not understood:** use the exact phrases from the table above. The transcript appears on the Activity page.
- **Slow:** keep `llama3.2`, close heavy apps, and prefer exact phrases (they skip the AI step).

## Limits

- Reminders only fire while the app is open (minimizing it is fine) and the laptop is awake.
- Admin windows and the Windows sign-in/UAC screens ignore its input. On a Mac, password fields and the login screen ignore it.
- The grid clicks where you point it. The app can't see or find buttons on its own.
- Mouse and grid control use the primary monitor only.
