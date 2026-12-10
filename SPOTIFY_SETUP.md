# Connect Spotify Premium for voice playback

The project now supports Google searches, YouTube searches/play requests, Spotify
searches, and optional direct Spotify playback. The desktop-control commands and
reminders remain available. Spotify playback is not connected until you complete
these steps on your own Windows laptop.

You can now perform account connection from **Settings > Spotify connection** in the
desktop dashboard; see UI_GUIDE.md. The command-line method below remains available.

## 1. Check the additional packages

Inside the extracted project folder, run:

```cmd
python -m pip show yt-dlp spotipy
```

You already have the original voice packages. Install only missing additions:

```cmd
python -m pip install yt-dlp spotipy
```

yt-dlp is for selecting a YouTube video. Spotipy is for authenticated Spotify control.
Simple Google, YouTube, and Spotify searches do not need either package.

## 2. Create your Spotify developer app

Open https://developer.spotify.com/dashboard and sign in with your Spotify account.
Create an app for your personal laptop assistant, selecting Web API access if prompted.
Add this exact Redirect URI in its settings:

```text
http://127.0.0.1:8888/callback
```

Use `127.0.0.1`, not `localhost`. Keep the port and path exactly as shown. Copy the
app's **Client ID**. You do not need a client secret for this project. If the dashboard
requires adding test users, authorize the account you will sign in with there.

Spotify Premium is required for this API's playback controls. The app must also have
Spotify API access; account/app restrictions are enforced by Spotify independently
of this code. A Google/YouTube-only demo does not require Spotify setup.

## 3. Open Spotify on the laptop

Open the Spotify desktop app or web player, sign into your Premium account, and start
a song once so the player appears as an available device. Pause it if you prefer.
Use the same Spotify account for the next authorization step.

## 4. Connect locally

Close the voice assistant while updating its settings. In Command Prompt, from the
folder containing app.py, run:

```cmd
python setup_spotify.py
```

Paste the Client ID into this command window. Your browser opens Spotify's sign-in
and consent page. Approve access to playback state and playback control, then return
to the command window. Select the player corresponding to this laptop by number.
The setup script does not start playback itself.

The callback listener binds only to 127.0.0.1:8888 and checks the authorization state.
It waits up to three minutes. If port 8888 is in use, close the conflicting local app
and retry; do not change the callback in only one place. If sign-in is declined or
times out, setup stops.

Client ID and selected player details are saved to config.json. Authorization tokens
are stored under your Windows user profile's LocalAppData/LaptopVoiceAssistant/spotify
directory, separate from the project. These local cache files contain credentials;
do not include them in a project ZIP or share them. No password or client secret is
requested. Tokens are not sent to Ollama. The assistant can refresh them locally by
contacting Spotify; it does not silently open a sign-in window during voice commands.

## 5. Test

Restart:

```cmd
python app.py
```

Try typing a request first, then enable hands-free mode and say:

```text
Assistant, play SONG TITLE by ARTIST NAME on Spotify.
Assistant, pause Spotify.
Assistant, resume Spotify.
Assistant, next song on Spotify.
```

Replace SONG TITLE and ARTIST NAME with a real song and artist. The assistant selects
the first matching track and tells you its name after Spotify accepts playback. This
is a catalog search, not a guarantee it will choose your preferred remix or recording.
Use specific titles/artists and inspect what Spotify plays.

`Assistant, show Spotify devices` lists available player names. Playback goes only to
the configured player, never automatically to a different active phone or speaker.
If the configured player is missing, open it and sign in. Run setup again to select
a different player. If multiple players share a name, setup stores the chosen ID too.

## Other commands ready to use

```text
Assistant, search Google for Python tutorials.
Assistant, open my YouTube and search for science experiments.
Assistant, play relaxing piano music on YouTube.
Assistant, search Spotify for my favourite artist.
```

Google and YouTube use your current default-browser session. Spotify search opens
the web player; direct Spotify playback uses the player selected during setup.
YouTube autoplay may need a click. The voice grid remains available for that click.

All these online service operations require internet. Speech recognition and Ollama
stay local. Set `allow_web`, `allow_youtube`, and `allow_spotify` to false for a fully
disconnected-only demo. Changing configuration requires restarting the assistant.

## Troubleshooting

- **No players shown:** open Spotify, sign in, start one song, then rerun setup.
- **403 / access denied:** verify Premium, app access/test-user authorization, and that
  the same account is used for login and playback.
- **Invalid redirect:** check the exact URI registered in the dashboard.
- **Song not found:** use both the song title and artist; availability differs by account/region.
- **Authorization expired:** rerun setup. Your password should only be entered on Spotify's site.
- **Rate limit / connection failure:** the assistant reports failure instead of claiming playback.

Automated tests use mocked Spotify/browser responses. Live authorization, playback,
and your Windows microphone still need testing on your machine.

References:
- https://developer.spotify.com/documentation/web-api/reference/start-a-users-playback
- https://developer.spotify.com/documentation/web-api/concepts/redirect_uri
- https://developer.spotify.com/documentation/web-api/reference/get-a-users-available-devices
- https://spotipy.readthedocs.io/en/latest/
