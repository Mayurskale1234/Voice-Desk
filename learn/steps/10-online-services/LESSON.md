# Step 10 · Online Services

> **You'll build:** "Assistant, search Google for solar systems", "open YouTube and search for physics experiments", "play relaxing piano music on YouTube", "search Spotify for Ocean", each with an on/off switch in `config.json`.
> **Time:** about 60–90 minutes
> **Starts from:** your step 9
> **Reference:** the finished `online.py` → `parse_online`, `run_online`, `youtube_play`, `open_page`; `desktop.py` → `fast_command` (calls `parse_online`)

## 1. Learn the idea

Until now, everything ran on your laptop. Searching the web means **sending your words to a company**. That's fine if the user knows and chooses it. So each service has a switch:

```json
"allow_web": true,       Google searches and websites
"allow_youtube": true,   YouTube
"allow_spotify": true    Spotify
```

Set them to `false` and the assistant is fully offline again. The speech itself (Whisper) and understanding (Ollama) still never go online, only the search words.

**URLs are just text with rules.** A Google search is a web address:

```
https://www.google.com/search?q=solar+systems
                              └┬┘ └─────┬────┘
                          parameter   the search, encoded
```

Some characters have special meanings in URLs: a space, `&`, `?`, `#`, `/`. If you searched for `cats & dogs` without encoding, the `&` would start a new parameter and Google would only see `cats `. **URL encoding** replaces them: space → `+`, `&` → `%26`. Python does it with `quote_plus` (or `quote` for path parts like Spotify's `/search/…`).

**Fixed destinations.** The assistant only opens a small set of fixed addresses (google.com, youtube.com, open.spotify.com) with the encoded words added. The words can change *what* is searched, never *where* the browser goes.

**Understanding the phrases.** `parse_online` uses regular expressions (step 4) to recognise patterns like:

```
search (google|youtube|spotify) for <query>
search for <query> on (google|youtube|spotify)
play <query> on (youtube|spotify)
open (my)? (youtube|spotify) and play <query>
google <query>
```

It returns an operation and a query, e.g. `('youtube_play', 'relaxing piano music')`. `fast_command` calls it, so these phrases skip the AI.

**Search vs. play.** Searching opens a results page. "Play … on YouTube" goes further: the optional package `yt-dlp` looks up the first result's video id (without downloading anything) and opens that video with autoplay. If `yt-dlp` is missing or fails, it opens the results page instead and **says so honestly**. The assistant never claims something is playing when it can't know.

### Try it without a computer

**Postcards (10 minutes).** Each student writes a search on a "postcard" to a pretend search engine, using the format `SEARCH?q=...&lang=en`. One postcard says `SEARCH?q=fish & chips&lang=en`. The "post office" student reads parameters by splitting at `&`. What does the search engine think was searched? Invent a rule to fix it (that's URL encoding).

Then discuss: which postcards would you *not* want a company to read? Why is an on/off switch useful?

## 2. Design it in your own words

1. Which services need the internet, and what exactly does each one receive?
2. Where are the switches, and what should happen when a switch is off?
3. Write three sentence patterns for searching and two for playing.
4. Why must search words be encoded before they go into a URL?
5. What should "play … on YouTube" do if it can't find a video? What must it *not* say?
6. Should these phrases go to the AI or be matched exactly? Why?

**Turning it into a prompt.** Your prompt should mention:

- a new `online.py` with `ONLINE_ACTIONS`, `QUERY_ACTIONS` and `parse_online(text)` using regex patterns,
- `run_online(name, query, config)`: check the switch, check the query (non-empty, ≤ 500 characters, no control characters), open fixed URLs with `quote_plus`/`quote`,
- `youtube_play` with optional `yt-dlp` (`extract_flat`, `ytsearch1:`, no download), checking the video id is 11 safe characters, falling back to the results page with an honest message,
- `fast_command` calling `parse_online` first; `Desktop.execute` sending online actions to `run_online`,
- `requirements-online.txt` with `yt-dlp`,
- the AI's action list extended with these operations (step 7),
- unit tests for `parse_online` and for switches being off.

## 3. Build it with your coding agent

| File | New or changed | What it does |
|---|---|---|
| `online.py` | New | `parse_online`, `run_online`, `youtube_play`, `open_page` |
| `requirements-online.txt` | New | Optional `yt-dlp` (and `spotipy` in step 12) |
| `desktop.py` | Changed | `fast_command` calls `parse_online`; `execute` routes online actions |
| `core.py` | Changed | The AI may choose online operations; `play_youtube` action |
| `config.json` | Changed | `allow_web`, `allow_youtube`, `allow_spotify` |
| `test_online.py` | New | Tests for phrases → operations and for switches |

**Run it:** optional: `python -m pip install -r requirements-online.txt`. Then `python app.py`.

**What you should see:** "Assistant, search Google for solar systems" opens Google results. "Assistant, play relaxing piano music on YouTube" opens a video (or results, with an honest message). Set `allow_youtube` to `false`, restart, and try again: it refuses and tells you which switch to turn on.

> **Stuck?** Test `parse_online("search youtube for cats")` alone in Python first. Compare with `parse_online` in the finished `online.py`.

## 4. Read and explain

1. In `parse_online`, why are there several different regex patterns for "search"? Give a sentence each one catches.
2. In `run_online`, find `flag = 'allow_spotify' if 'spotify' in name else …`. Trace it for `web_search`.
3. Find the `urls` dictionary. Which part of each URL can the user's words change, and which part can't they?
4. In `youtube_play`, why check the video id with `re.fullmatch(r'[A-Za-z0-9_-]{11}', video_id)`?
5. Find the two fallback messages in `youtube_play`. What do they have in common?
6. Why does `run_online` refuse a query for operations like `open_google`?

## 5. Tinker

Predict, test, then change it back.

1. Search for `cats & dogs` on Google. Then temporarily replace `quote_plus(query)` with just `query` and search again. Compare the results pages.
2. Uninstall yt-dlp (`python -m pip uninstall yt-dlp`) and say "play lo-fi music on YouTube". Reinstall it after.
3. Add a new pattern so "look up <query>" searches Google. Write a test first.
4. Turn all three switches off. Which commands still work?

## 6. Checkpoint ✓

- [ ] Google, YouTube and Spotify searches open the right results
- [ ] "Play … on YouTube" opens a video or explains honestly that it couldn't
- [ ] Each switch turns its service off with a clear message
- [ ] Special characters in searches work correctly
- [ ] These phrases work without the AI
- [ ] `test_online.py` passes
- [ ] You can explain URL encoding and why the switches matter for privacy

**Next step:** the app works, but it looks like a science project. Next: a real dashboard with pages and settings.

## Words to know

- **URL**: a web address.
- **Query parameter**: the `?q=…` part of a URL that passes information to a website.
- **URL encoding**: replacing special characters (like spaces and `&`) so they're safe inside a URL.
- **Fallback**: a simpler backup plan when the main plan fails.
- **Optional dependency**: a package the app can use if installed but doesn't need.
- **Privacy switch**: a setting that lets the user decide what may go online.

<details>
<summary>Answer key (for teachers)</summary>

**Section 4**

1. People say it in different orders. `(?:open (?:my )?)?(google|youtube|spotify) and search (?:for )?(.+)`: "open YouTube and search for physics". `search (?:on )?(google|youtube|spotify)(?: for)? (.+)`: "search Google for solar systems". `search (?:for )?(.+?) (?:on|using) (google|youtube|spotify)`: "search for Ocean on Spotify". `(?:google|search web for) (.+)`: "google python tutorials".
2. `'spotify' in 'web_search'` is false, `'youtube' in 'web_search'` is false, so `flag = 'allow_web'`.
3. Only the encoded query at the end. The scheme, domain and path (`https://www.google.com/search?q=`) are fixed strings in the code.
4. The id comes from the internet. Checking it's exactly 11 safe characters means nothing strange (like `&` or a different domain) can be inserted into the URL that's opened.
5. Both open the results page and say clearly that a video was *not* automatically selected. Neither claims playback.
6. Those operations take no input. A non-empty query means something went wrong in parsing; refusing keeps the rules strict.

**Section 5**

1. With encoding, Google searches "cats & dogs". Without it, the `&` splits the URL and Google only receives "cats ".
2. It opens YouTube search results and explains that automatic selection needs yt-dlp.
3. e.g. `match = re.fullmatch(r'look up (.+)', raw, re.I)` → `('web_search', match[1].strip())`.
4. All offline commands (apps, keys, typing, folders, reminders, grid). The search phrases are refused with a message naming the switch.
</details>
