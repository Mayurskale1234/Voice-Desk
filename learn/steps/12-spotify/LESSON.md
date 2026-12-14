# Step 12 · Spotify (bonus)

> **You'll build:** "Assistant, play Ocean by Artist on Spotify", "pause Spotify", "next song on Spotify", using Spotify's official API and a safe one-time sign-in. No password ever touches your code.
> **Time:** about 90 minutes
> **Needs:** a Spotify **Premium** account (Spotify only allows playback control for Premium), and a free Spotify developer app (see `SPOTIFY_SETUP.md` in the repository root)
> **Starts from:** your step 11
> **Reference:** the finished `spotify_control.py` → `auth_manager`, `choose_device`, `search_query`, `SpotifyControl`; `setup_spotify.py` → `authorize`; `SPOTIFY_SETUP.md`

## 1. Learn the idea

To control *your* Spotify, the app needs permission to act on your account. The bad way: type your Spotify password into the app. Then the app could do *anything* with your account, forever, and if it leaked, so would your password.

The good way is **OAuth**, the "Sign in with…" system used all over the web:

```
1. App opens Spotify's own sign-in page in your browser
2. You sign in on spotify.com (the app never sees your password)
3. Spotify asks: "Voice Desk wants to: see and control your playback. Allow?"
4. You click Agree → Spotify sends your browser back to http://127.0.0.1:8888/callback?code=…&state=…
5. A tiny web server inside setup_spotify.py receives that code
6. The app swaps the code for an access token (a time-limited key) and a refresh token
```

Important details:

- **Scopes** limit what the token can do. Voice Desk asks only for `user-read-playback-state` and `user-modify-playback-state`: see and control playback, nothing else. It can't read your messages or change your password.
- **State** is a random secret created for each sign-in. The callback must return the same value, otherwise someone could trick your app with their own code. It's compared with `secrets.compare_digest`.
- **PKCE** ("pixie") lets an app on your laptop use OAuth *without a client secret*, because a secret in a downloaded app isn't really secret. Voice Desk only needs the public **client id**.
- **Tokens stay outside the project** (in `%LOCALAPPDATA%\LaptopVoiceAssistant\spotify`), so you can't accidentally share them when you share or push your code.

**Playing an exact song.** "Ocean by Artist" becomes a precise Spotify search: `track:"Ocean" artist:"Artist"`. The app takes the first match and asks Spotify to play it on **your chosen player** (your laptop's Spotify app, chosen once during setup).

**Honesty again.** If Spotify isn't set up, "play … on Spotify" opens search results and says no playback command was sent. When Spotify accepts the command, the reply names the track and the player, but it doesn't claim to hear the sound.

**Never sign in during a voice command.** `SpotifyControl` uses only the saved token. If it's missing or expired, it tells you to run setup again instead of popping up a browser while you're speaking.

### Try it without a computer

**The valet key (10 minutes).** Some cars come with a "valet key": it can start the car and drive it, but can't open the boot or glovebox. Discuss: why give a parking attendant a valet key instead of your house keys? How is a Spotify **scope** like a valet key? What's the "password" in this story, and who should ever hold it?

Then act out steps 1–6 above with four roles: **you**, **the app**, **Spotify**, and **the browser**. Pass paper "codes" and a paper "token". Which role never sees the password?

## 2. Design it in your own words

1. Why is asking for the user's password a bad idea?
2. What are scopes, and which ones does a playback controller need?
3. What is the `state` value for, and what should happen if it doesn't match?
4. Where should tokens be stored, and why not in the project folder?
5. What should happen if a voice command needs Spotify but no token is saved?
6. How do you turn "Ocean by Artist" into a precise search?

**Turning it into a prompt.** Your prompt should mention:

- `spotify_control.py` with `auth_manager(config)` using `spotipy`'s `SpotifyPKCE` (client id only, redirect `http://127.0.0.1:8888/callback`, the two playback scopes, a token cache in `%LOCALAPPDATA%`),
- `setup_spotify.py` with a tiny local HTTP server on 127.0.0.1:8888 that checks the `state` with `secrets.compare_digest`, a 3-minute timeout, and never logs the callback URL,
- choosing and saving a player (device) during setup, `choose_device` refusing missing or ambiguous players,
- `search_query("<title> by <artist>")` → `track:"…" artist:"…"`,
- `SpotifyControl(config).run(name, query)` for play, pause, resume, next, previous and devices, using only a cached token,
- `run_online` falling back to search results with an honest message when Spotify isn't set up,
- `spotipy` in `requirements-online.txt`, `spotify_client_id` in `config.json`,
- tests with a fake Spotify client (no real account needed).

## 3. Build it with your coding agent

| File | New or changed | What it does |
|---|---|---|
| `spotify_control.py` | New | PKCE sign-in manager, player choice, exact-song search, playback commands |
| `setup_spotify.py` | New | One-time browser sign-in with a local callback server, and player selection |
| `online.py` | Changed | Spotify play/pause/next go to `SpotifyControl`, with an honest fallback |
| `dashboard.py` | Changed | A "Spotify connection" section on the Settings page |
| `config.json` | Changed | `spotify_client_id`, `spotify_device_name` |
| `test_online.py` | Changed | Spotify tests with a fake client |

**Run it:** follow `SPOTIFY_SETUP.md` to create a Spotify developer app and get a client id. Open Spotify on your laptop and play any song once. Then `python setup_spotify.py` (or Settings → Spotify connection) and choose your laptop as the player.

**What you should see:** "Assistant, play Ocean by Artist on Spotify" → "Spotify accepted playback of Ocean by Artist on <your laptop>." "Assistant, pause Spotify", "resume Spotify", "next song on Spotify" all work. Delete the token folder and try again: it opens search results and explains that setup is needed.

> **Stuck?** "Player unavailable" usually means Spotify isn't open on the laptop, or no song has played since it opened. Compare with `SpotifyControl` in the finished `spotify_control.py`.

## 4. Read and explain

1. In `auth_manager`, which arguments show that no password and no client secret are used?
2. Find where the token cache file is stored. Why use a hash of the client id in its name?
3. In `setup_spotify.py`, find `secrets.compare_digest(...)`. What attack does the `state` check stop?
4. Why does the callback handler override `log_message` to do nothing?
5. Trace `search_query("Ocean by Artist")`. What does the `"` replacement protect against?
6. In `SpotifyControl.__init__`, what happens if there's no cached token? Why not open the sign-in page right there?

## 5. Tinker

Predict, test, then change it back.

1. Say "Assistant, play Ocean on Spotify" (without the artist), then with the artist. Which is more reliable?
2. Close the Spotify app completely and say "Assistant, resume Spotify".
3. Look at the Spotify consent page during setup. Find the scopes listed there. Then imagine adding `user-library-modify`. What extra power would that give?
4. Set `allow_spotify` to `false`. Which Spotify commands still work?

## 6. Checkpoint ✓

- [ ] One-time setup signs in through Spotify's own page, never through your code
- [ ] Only the two playback scopes are requested
- [ ] Tokens are stored outside the project folder
- [ ] Play, pause, resume, next and previous work by voice
- [ ] Without setup, play opens search results and says no playback was sent
- [ ] Tests pass with a fake Spotify client
- [ ] You can explain OAuth, scopes and why the password never reaches the app

**You did it!** You've rebuilt Voice Desk: a talking, listening, safe, private voice assistant. For your final mini-project, design one new command of your own, write the design first, then build and explain it.

## Words to know

- **API**: a set of functions a service offers to other programs.
- **OAuth**: a standard way to let an app act on your account without giving it your password.
- **Access token**: a time-limited key that proves the app has permission.
- **Refresh token**: a longer-lived key used to get new access tokens.
- **Scope**: a limit on what a token is allowed to do.
- **PKCE**: an OAuth method for apps that can't keep a secret, like desktop apps.
- **Callback / redirect URI**: the address the browser is sent back to after sign-in.

<details>
<summary>Answer key (for teachers)</summary>

**Section 4**

1. `SpotifyPKCE(client_id=…, redirect_uri=…, scope=…)`: only a public client id. There's no `client_secret` and no username or password parameter.
2. `%LOCALAPPDATA%\LaptopVoiceAssistant\spotify\<hash>.json`, outside the project. The hash of the client id gives each Spotify developer app its own cache file without putting the id itself in the file name.
3. A forged callback: someone sending your browser to `127.0.0.1:8888/callback?code=THEIRS` so your app links to *their* account (login CSRF). Without the right random `state`, the callback is rejected. `compare_digest` compares in constant time so the secret can't be guessed character by character from timing.
4. The callback URL contains the authorization code. Logging it would print a secret into the console or log files.
5. `title = "Ocean"`, `artist = "Artist"` → `track:"Ocean" artist:"Artist"`. Replacing `"` stops a song name containing quotes from breaking out of the quoted field and changing the search.
6. It raises `SpotifySetupRequired`. A voice command shouldn't suddenly open a browser sign-in (unexpected, and it would steal focus from the app you're controlling). Setup is a separate, deliberate step.

**Section 5**

1. With the artist, the search is precise (`track:` + `artist:`); without it, the first match may be a different song with the same name.
2. Spotify reports the configured player as unavailable; the app explains how to fix it (open Spotify, play once, rerun setup).
3. It would let the app add and remove songs in the user's library. That's not needed for playback, so it isn't requested: ask only for what you need.
4. None. They're refused with a message naming `allow_spotify`. Everything offline still works.
</details>
