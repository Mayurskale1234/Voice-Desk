# Voice Desk — using the desktop dashboard

The project has a local desktop interface. You do not need a terminal open for
everyday use. Existing Python packages, Ollama, downloaded speech weights, and any
optional service dependencies are still required; this is not a standalone .exe.

## Open it

Extract the ZIP completely. Double-click **Start_Assistant.pyw** in the extracted
folder. Windows should open the dashboard without a Command Prompt window.

If Windows opens an editor or asks which application to use, choose your Python 3.12
`pythonw.exe`, from the same installation where the voice packages were installed.
On the laptop described in this conversation, that executable is:

```text
C:\Users\Eshalminbasit\AppData\Local\Programs\Python\Python312\pythonw.exe
```

You can create a Windows shortcut to Start_Assistant.pyw and put it on your desktop.
The fallback launch command remains `python app.py` for troubleshooting.

## Five sections

| Section | What you see and do |
| --- | --- |
| Assistant | Start hands-free or record one command, type requests, inspect the last command/result, save a reminder preview, and confirm/cancel a pending action |
| Reminders | See every stored task with its due date/time and status; cancel selected tasks |
| Commands | Browse examples; double-click one to place it in the input field without executing it |
| Activity | Read commands, results, setup output, and error messages from this session |
| Settings | Choose models and microphone, adjust wake phrase/voice, toggle online services, download speech weights, and connect Spotify |

The microphone drawing is a status indicator, not a measured audio-level meter.
"Hands-free is on" means the voice session is enabled; capture may briefly pause
while transcription, a command, or a spoken reply is being processed.

## First run

1. Start Ollama on Windows, then open Voice Desk.
2. Open Settings. Click Refresh beside the Ollama model; select llama3.2:latest.
3. Click Find inputs and choose your microphone, or leave the system default.
4. Click Test speaking voice. You should hear a sentence.
5. Click Check installed requirements. Results appear in Activity; this check makes
   no installations or downloads. Missing Python packages still require the install
   commands in README.md.
6. Click Save settings. If speech weights are missing, click Download speech model.
   That button explicitly uses internet and may take several minutes. It downloads
   the selected model, not Python packages.
7. Return to Assistant. Type "Open Notepad" and send it, or use Record once.
8. Start hands-free and say "Assistant, open Notepad". Wait for the action, then try
   "Assistant, type This is my project."

Keep the dashboard open (minimized is fine) and the laptop awake. The navigation
sidebar always has a Stop listening button. Esc stops listening while the dashboard
has keyboard focus; it is not a global Windows hotkey. Voice stop and the existing
PyAutoGUI corner fail-safe remain available.

## Settings

Stop listening and let the current command finish before applying settings. Settings
are saved locally and apply immediately; changing the speech model causes it to load
on the next recording. Advanced custom application/folder paths are preserved.

- **Microphone:** Find inputs lists input-capable devices by index and name.
- **Sensitivity threshold:** lower values pick up quieter audio but may detect noise.
- **Maximum recording:** the longest individual utterance, 3–30 seconds.
- **Speaking speed:** system speech rate, 80–300.
- **Online switches:** enable/disable web, YouTube, and Spotify commands individually.
  All AI inference remains on the laptop; enabled services use internet.

Changing values in the form does not save them until you click Save settings, except
the Spotify Connect/Download buttons, which first save the form before starting.
The original CLI setup scripts remain included for troubleshooting.

## Connect Spotify in the interface

Your Spotify Premium account needs a Spotify developer app for direct playback.

1. Open Settings > Spotify connection > Setup instructions.
2. Create the developer app in your browser and register:
   `http://127.0.0.1:8888/callback`.
3. Paste its Client ID into Settings and click Connect Spotify.
4. Complete Spotify's consent page in your browser, then return to Voice Desk.
5. Open Spotify on the laptop and start a song once if no player is listed.
6. Select the laptop in the player dropdown and click Use selected player.

No password or client secret is entered in the dashboard. Tokens are cached locally
outside the project, as described in SPOTIFY_SETUP.md. On later runs, the initial
label says setup is saved but not verified; Connect Spotify checks the connection
and refreshes the player list. It reuses valid cached authorization when available.

## Confirmation and reminders

Reminder previews still show the interpreted full date/time. Click Save reminder
or say "Assistant, save reminder". For an action such as closing a window, the
Confirm action button is enabled only when a request is pending; spoken confirmation
still works. Another normal request replaces the pending request. Expired confirmations
are rejected by the action handler.

The dashboard's pending-reminder count and next-due summary come from the task database.
It does not use sample tasks. Activity is session-only; saved reminders survive restarts.

## Validation limits

The code and settings validations are tested automatically. Visual layout, Windows
file associations, microphone capture, native desktop control, and Spotify login still
need acceptance testing on the Windows laptop. The UI was not visually rendered in
the build environment, which has no desktop display.
