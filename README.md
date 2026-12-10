# Voice Desk — local desktop dashboard

A Windows 10/11 student project for local voice commands, hands-free dictation,
keyboard/mouse control, and persistent spoken reminders. Defaults are tailored to
Python 3.12 and the user's existing `llama3.2:latest` model. All AI inference is local.

This is a working implementation to test on your laptop, not a claim of universal
computer control. Fifty-one automated tests cover command validation, task persistence,
confirmation flow, and mocked desktop execution. Real Windows input, microphone,
speakers, GUI rendering, and Ollama accuracy have not been tested on your machine. The build environment also lacks a desktop display for visual rendering.

## Open the dashboard without CMD

Extract the ZIP and double-click **Start_Assistant.pyw**. This uses Windows' Python
file association to open the app without a command window. Choose the Python 3.12
installation containing your packages if Windows asks. This is Python source, not a
bundled executable; Python and dependencies must still be installed.

The dashboard has Assistant, Reminders, Commands, Activity, and Settings pages.
Microphone selection, voice testing, model download, requirement checks, online
switches, and Spotify connection are available under Settings. See **UI_GUIDE.md**
for the first-run walkthrough. No additional UI package is required.

## Start with your existing installation

You already verified that faster-whisper, sounddevice, numpy, pyttsx3, and tkinter
import successfully under Python 3.12. Do not reinstall them just to use this update.

1. Extract the updated ZIP into a new writable folder. Open Command Prompt in the
   `laptop_voice_assistant` folder containing `app.py`.
2. Run the read-only setup checker:

```cmd
python check_setup.py
```

3. The new desktop-control dependency is PyAutoGUI. Check it first:

```cmd
python -m pip show pyautogui
```

Only if missing:

```cmd
python -m pip install pyautogui
```

4. Start Ollama. Check the local model is listed:

```cmd
ollama list
```

5. Start the app:

```cmd
python app.py
```

The default model is `llama3.2:latest`. Choose another installed model in Settings
and click Save settings. Common exact control phrases do not call Ollama at all.

6. Click **Test voice**. Then try a typed reminder before turning on hands-free mode.
7. If recording reports a missing speech model, run this once with internet:

```cmd
python download_voice_model.py
```

The app tries the project `models` directory, then your existing default Hugging Face
cache. It will not download weights in normal operation. Python package installation
alone does not mean the Whisper model is already downloaded.

For a clean installation on another laptop, use `python -m pip install -r requirements.txt`
and run the model download script. YouTube automatic video selection needs yt-dlp; direct Spotify playback needs spotipy and account setup.

## Keep Ollama local

Quit Ollama from the Windows system tray. In your Command Prompt, run:

```cmd
powershell -NoProfile -Command "[Environment]::SetEnvironmentVariable('OLLAMA_NO_CLOUD', '1', 'User')"
```

Reopen Ollama from the Start menu. This user-level setting disables Ollama cloud
models and web search for other Ollama uses too. It can later be removed if desired.
The assistant calls only 127.0.0.1:11434, disables proxies/redirects for model calls,
and rejects known remote models. Choose a downloaded local text model.

## Hands-free usage

Click **Start hands-free** once. After loading, the status shows that it is listening.
Start EVERY utterance with **Assistant**, followed immediately by one command. Pause
at the end. Example: `Assistant, open Notepad`.

Select the app you want to control or open it by voice. You can minimize the assistant.
It remains open and processes commands while another window is active. No assistant
button click is needed for each command. Typed Send and Record voice are disabled
while hands-free is on to prevent two simultaneous microphone/command workflows.

This implementation records speech until a pause, then runs offline Whisper and checks
for the wake phrase at the start of the transcript. It is not a dedicated low-latency
wake-word engine. Expect a pause for recognition; wait for each action to finish before
speaking again. Speech spoken during processing or the assistant's reply may be missed.
Background speech can activate it if it contains the complete wake phrase and command.

- `Assistant, stop listening` stops hands-free mode. Click Start hands-free to resume.
- `Assistant, show assistant` brings the window back.
- **STOP listening** stops capture and cancels actions still waiting for interpretation.
  A key or click already delivered to Windows cannot be undone.
- Moving the mouse into the upper-left screen corner triggers PyAutoGUI's fail-safe
  for subsequent mouse/keyboard actions. Move it away to resume deliberate commands.
- The application never records while its own speech engine holds the audio lock.
  Using a headset can improve recognition in a noisy room.

## Commands

Prefix each phrase in this table with `Assistant,` in hands-free mode. The prefix is
optional for the Record voice button and typed commands. Use one command at a time.

| Area | Example phrases | Behavior |
| --- | --- | --- |
| Applications | Open Notepad; open Chrome; open calculator; open file explorer | Launches a known app |
| More installed apps | Open Word; open Excel; open PowerPoint; open Edge; open Spotify app; open Visual Studio Code | Uses Windows app paths/PATH; configure a path if detection fails |
| Folders | Open the Documents folder; open Downloads; open Desktop; open Music | Uses original folder handlers and local Ollama when needed |
| Dictation | Type Hello Eshal, this is my project. | Types the recognized text into the active field |
| Editing | Copy; paste; cut; select all; undo; redo; save; find | Uses standard shortcuts in the active app |
| Keyboard | Press enter; press tab; press escape; press backspace; press space | Presses the requested key |
| Navigation | Press up; press down; press left; press right; page up; page down; home; end | Keyboard navigation |
| Browser tabs | New tab; next tab; previous tab; close tab; reopen tab | Uses active-app browser shortcuts |
| Browser page | Address bar; go back; go forward; refresh; zoom in; zoom out; zoom reset | Uses standard browser shortcuts |
| Windows | Switch window; minimize window; maximize window; show desktop; snap left; snap right | Controls the active window |
| Closing | Close window; close tab | Stages a confirmation tied to the original window |
| Scrolling | Scroll down; scroll up five | Moves the wheel; actual distance depends on app/settings |
| Pointer | Mouse right 100; mouse down 50 | Relative movement in primary-screen pixels; spell out numbers one through ten or use digits |
| Clicking | Click; double click; right click | Clicks the current pointer location |
| Precise targeting | Show grid; grid five; grid two; click | Refines a numbered region and clicks its center |
| Audio | Volume up; volume down; mute; pause music; resume music; next track | Uses system/media keys |
| Google | Open Google; search Google for solar systems; Google Python tutorials | Opens the homepage or search results |
| YouTube | Open YouTube; search YouTube for physics; play study music on YouTube | Search or first-result video selection |
| Spotify search | Open Spotify; search Spotify for Ocean | Opens the web player or search results |
| Spotify playback | Play Ocean by Artist on Spotify; pause Spotify; resume Spotify; next song on Spotify | Premium plus one-time account setup and selected player |
| Music | Play local song Ocean; play study music on YouTube | Local file or optional online search |
| Reminders | Remind me to stretch in 2 minutes; add maths homework tomorrow at 5 pm | Reads/previews interpreted time |
| Save reminder | Save reminder | Saves the current reminder preview without clicking |
| Read reminders | Show my tasks | Reads count and up to five pending tasks |
| Confirm/cancel | Confirm action; cancel action | Approves/discards the current pending operation |
| Power | Lock computer; restart computer; shut down computer | Requires exact spoken confirmation |

`pause music` and `resume music` both press the media play/pause toggle; the app does
not inspect player state. Browser shortcuts require an appropriate browser window to
be active. Media keys may affect whichever player Windows currently routes them to.
Dictation is printable English text. It does not automatically press Enter. Say
`press enter` separately. Long dictation should be split into short utterances.

Recognized text after `type` is sent literally to the active field; it is not rewritten
by Ollama. This is not an email-sending or document-understanding agent. The user chooses
the field and gives individual commands. Do not dictate while another app is loading
or focus is changing. Admin windows and Windows secure sign-in/UAC screens may reject
normal-process input; this project does not bypass them or unlock your computer.

## Numbered grid

1. Open the target app and say `Assistant, show grid`.
2. The primary screen is divided into nine numbered areas.
3. Say `Assistant, grid five` to choose the center area. It divides into nine again.
4. Repeat with another number until the desired button is near the selected center.
5. Say `Assistant, click`. The grid disappears and the assistant clicks the center of
   the last selected area in the original target window.

Say `show grid` to reset or `hide grid` to dismiss. At least one grid selection is
needed to place the pointer; clicking immediately after Show grid clicks its existing
position. Grid and pointer movement support the primary monitor in this version.
This is user-guided positioning, not AI visual understanding or button-name detection.

## Confirmations and focus

Close-window/tab, lock, restart, and shutdown are staged. The assistant describes the
operation, then waits up to 45 seconds for **Assistant, confirm action**. You can say
**Assistant, cancel action** instead. Another ordinary request replaces pending work.
The confirmation is accepted only from that exact user phrase, never from model output.

For shutdown and restart, save your work first: confirmation starts the operation
immediately. The app uses Windows shutdown with `/t 0` and no `/f`. A positive Windows
shutdown timeout would imply forced closure, so it is deliberately not used. Windows
may show its own unsaved-work prompts. The optional `cancel shutdown` command calls
Windows' abort command only for an independently pending timed shutdown; it cannot
reverse this app's immediate confirmed shutdown.

Keyboard/mouse commands target the window that was active when capture began. If a
different external window is active when the command is ready, the assistant refuses
to type/click and asks you to repeat. If the assistant itself has focus, it attempts to
restore the previously selected external window. Windows can block focus restoration;
in that case, select the target app and use hands-free mode. A target window can still
change its own controls; this is not a semantic verification of the selected field.

## Google, YouTube, and Spotify

This edition enables `allow_web`, `allow_youtube`, and `allow_spotify` because online
service commands were requested. These services need internet and receive the search
terms or playback requests. All speech recognition and intent processing still run
locally. Set all three fields to false for a disconnected-only demonstration.

These phrases work directly without calling Ollama:

- Assistant, open Google.
- Assistant, search Google for solar systems.
- Assistant, open my YouTube and search for physics experiments.
- Assistant, play relaxing piano music on YouTube.
- Assistant, search Spotify for Ocean.
- Assistant, play Ocean by Artist on Spotify.
- Assistant, pause Spotify / resume Spotify / next song on Spotify.
- Assistant, show Spotify devices.

Search opens results; it does not start playback. Queries are URL-encoded and sent
to fixed service destinations. Opening Google/YouTube/Spotify uses the default browser
and its current signed-in session; the assistant does not select a browser profile.
`Open Spotify app` is the separate command for the installed Windows application.

Check optional dependencies before installing anything:

```cmd
python -m pip show yt-dlp spotipy
```

Install only missing packages, or use the separate optional requirements file:

```cmd
python -m pip install -r requirements-online.txt
```

YouTube play commands select the first search result and request autoplay. The app
cannot verify audible playback. Consent, sign-in, ads, or browser autoplay rules may
require a click. If yt-dlp is missing or the search fails, it opens the results page
and explicitly says that it did not select/play a video. No media is downloaded.

Spotify exact-song playback uses Spotify's official API, your Premium account, and
one-time setup through Settings > Spotify connection (or **SPOTIFY_SETUP.md** for CLI setup). Requests such as `Ocean by Artist` search both
title and artist; other requests use the first matching track. Include the artist to
reduce ambiguous matches. The reply names the chosen track and player after Spotify
accepts the command; it does not independently verify sound from the speakers.

Before connection is configured, Spotify play requests only open search results and
explain the missing setup. They never claim that a song started. Explicit Spotify
pause/resume are separate API operations; generic `pause music`/`resume music` remain
system media-key toggles that can affect another player.

For offline music, put a supported audio file directly in Music and say `play local
song` followed by its name. Exactly one filename must match by substring.

## Configure additional applications

Close the app and edit the `applications` object in config.json. For example, adapting
the path to your actual installation:

```json
"applications": {
  "obs": "C:/Program Files/obs-studio/bin/64bit/obs64.exe"
}
```

Then say `Assistant, open OBS`. Custom app-name requests use Ollama to map the name;
core built-in app names have an exact phrase route. Only a configured existing `.exe`
path is launched, with no model-generated arguments. For existing app detection issues,
you can also add `word`, `spotify`, or another built-in name to this mapping. Chrome
uses its separate `chrome_path` setting. Folder overrides remain available in `folders`.

## Reminders and saved data

Reminders are still one-time, saved in tasks.sqlite3 beside app.py. The laptop must be
awake and the app open (minimized is fine). Overdue pending reminders fire on reopening
or resume. Already notified reminders do not repeat. Cancel saved tasks with the task
list button; `cancel action` only discards a pending preview/confirmation, not saved tasks.

Bare times mean the next occurrence; explicit past dates are rejected. Relative delays
are calculated when the request is interpreted. Check the read-back before saying Save
reminder. Times use the laptop's local timezone and are stored as timestamps. Changing
timezones does not reinterpret existing reminders as a new local wall time.

`notified` means shown and queued for speech, not proof the user heard it. Voice output
may wait for the current utterance (up to 12 seconds by default) or earlier speech.
Run one app instance to avoid duplicate announcements. This version does not install
a Windows background service, auto-start entry, sleep wake-up timer, or recurring tasks.

Audio is processed in memory and not saved by this app. Transcripts/activity stay in
memory; saved task text persists in SQLite. Existing browsers/media apps have their
own behavior and network access independently of this app.

## First test sequence

1. Run check_setup.py, then click Test voice in the app.
2. Type `Remind me to stretch in 1 minute`, check it, and save it.
3. Click Start hands-free. Wait until the status says it is listening.
4. Say `Assistant, open Notepad` and wait for Notepad to appear.
5. Say `Assistant, type This is my offline voice project.`
6. Say `Assistant, select all`, then `Assistant, copy`.
7. Test Show grid, Grid five, Hide grid. Test clicking only on a harmless target.
8. Say `Assistant, stop listening`. Stop here if recognition or focus is unreliable.
9. After models are cached, disconnect Wi-Fi and repeat local commands/reminders.
10. Test Google/YouTube online, then configure Spotify and test one song, pause, and resume. Confirmations can be tested using
    Close window followed by Cancel action; no shutdown is needed for initial testing.

## Troubleshooting

- **Missing PyAutoGUI:** install only that additional dependency if the checker reports it.
- **Missing voice model:** run download_voice_model.py online once. The app then works offline.
- **No microphone:** enable desktop-app microphone access in Windows Settings. Run
  `python -m sounddevice` and set `microphone_device` to an input device integer if needed.
- **Quiet voice not detected:** lower `voice_threshold` from 0.012 to 0.006 in config.json.
  If background noise keeps recording open, raise it. Restart after config edits.
- **Wrong words:** use a headset/quiet room; try `small.en` instead of `base.en` and rerun
  the model download script. That model is larger and may be slower.
- **Hands-free misses commands:** say Assistant at the start of each utterance, leave a
  pause after the whole command, and wait for the last command/reply to finish.
- **No speech:** test pyttsx3 separately and check Windows installed offline voices/volume.
- **Wrong app gets input / focus refused:** select the target app before speaking.
- **Unrecognized control phrase:** try the exact phrases in the table. The transcript is
  shown in the assistant window. Ollama can map other wording but may misclassify it.
- **Slow response:** keep llama3.2:latest, close other heavy apps, and use exact control
  phrases. The 30B coding model is unnecessary for these commands on a 15.3 GB laptop.

For existing users, extract this edition separately to try it. To retain saved tasks,
close the old app and copy only tasks.sqlite3 to the new folder. You can copy your
models folder too, and manually merge custom settings into the new config.json.

## Project layout and tests

- app.py: voice session, confirmations, task flow, grid overlay.
- dashboard.py: local desktop pages, settings, and setup controls.
- Start_Assistant.pyw: double-click Windows launcher.
- UI_GUIDE.md: dashboard first-run instructions.
- core.py: local Ollama JSON classification, reminder dates/database, original actions.
- desktop.py: exact phrase parsing, command validation, fixed Windows handlers.
- voice.py: offline cached model loading, microphone silence detection, transcription.
- online.py: direct service command parsing, browser search, YouTube selection.
- spotify_control.py: optional authenticated Spotify playback with explicit player selection.
- setup_spotify.py: one-time local browser authorization and player selection.
- check_setup.py: read-only environment check.
- test_*.py: core, desktop, and interface-flow tests without real OS input.

Run tests:

```cmd
python -m unittest -v
```

Future work for broader control: Windows UI Automation to identify accessible controls
by name, app-specific workflows, a dedicated wake-word engine, and a local vision model
for interfaces with poor accessibility. None of those capabilities are implied by the
current numbered grid. Arbitrary multi-step task planning, semantic file management,
reliable named-button clicking, and all-app compatibility are not implemented.

## Primary references

- https://docs.ollama.com/api/chat
- https://docs.ollama.com/capabilities/structured-outputs
- https://docs.ollama.com/faq
- https://github.com/SYSTRAN/faster-whisper
- https://github.com/nateshmbhat/pyttsx3
- https://pyautogui.readthedocs.io/en/latest/quickstart.html
- https://pyautogui.readthedocs.io/en/latest/keyboard.html
- https://pyautogui.readthedocs.io/en/latest/mouse.html
- https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/shutdown

- https://developer.spotify.com/documentation/web-api/reference/start-a-users-playback
- https://developer.spotify.com/documentation/web-api/concepts/redirect_uri
- https://spotipy.readthedocs.io/en/latest/
