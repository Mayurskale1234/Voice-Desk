# Step 3 · Speech to Text

> **You'll build:** after you speak, your words appear in the text box, written by an AI model running on your own laptop.
> **Time:** about 60–90 minutes (plus a one-time download of about 150 MB)
> **Starts from:** your step 2
> **Reference:** the finished `voice.py` → `Voice.load`, `Voice.transcribe`; `download_voice_model.py`

## 1. Learn the idea

**Whisper** is a speech recognition model. It was trained on hundreds of thousands of hours of speech, each with the correct words written next to it. From all those examples it learned which sound patterns go with which words.

Inside, it works roughly like this:

```
16,000 numbers/second ──► a picture of the sound (spectrogram) ──► encoder ──► decoder ──► "open notepad"
                           which pitches are loud, over time     "understands"  writes one word piece at a time
```

A **spectrogram** is like sheet music for sound: time goes left to right, pitch goes bottom to top, and brightness shows loudness. The **decoder** guesses one piece of a word at a time, using the sound *and* the words it already wrote. That's why it can tell "write" from "right" by the rest of the sentence.

**Why offline?** Many voice assistants send your voice to a company's servers. Voice Desk runs Whisper on your laptop with `faster-whisper`, so your voice never leaves the computer. The price: your laptop has to do the work, so we use a small model (`base.en`, English only) and a trick called **int8**, which stores the model's numbers with less precision, making it smaller and faster on a normal CPU.

**Downloading vs. running.** The model files must be downloaded once, with internet. Voice Desk keeps those two jobs apart on purpose:

- `download_voice_model.py` is the *only* thing that downloads, and only when you run it.
- `Voice.load()` uses `local_files_only=True`: it never downloads, it only looks in the `models/` folder (and the default Hugging Face cache).

Loading takes a few seconds, so it happens **once** and is kept in `self.model`.

### Try it without a computer

**Guess the word (10 minutes).** One student mouths or mumbles words very unclearly. The class writes what they think they heard. Then the same mumbled word, but inside a sentence: "I'd like a glass of [mumble]". Guessing gets much easier.

That's what the decoder does: it uses the words around a sound. Discuss: which is fairer, a model that only hears sound or one that also guesses from context? When could guessing from context go wrong?

## 2. Design it in your own words

1. Which file should download the model, and which file should only use it? Why keep them apart?
2. Loading the model is slow. How often should it happen?
3. What should the user see if the model hasn't been downloaded yet?
4. After recording, where should the words appear?
5. What should happen if the recording was silent and Whisper returns nothing?

**Turning it into a prompt.** Your prompt should mention:

- `download_voice_model.py` that downloads `whisper_model` (from `config.json`, default `base.en`) into `models/`, CPU, `int8`,
- `Voice.load()` that loads once, with `local_files_only=True`, trying `models/` first and then the default cache, with a helpful error if missing,
- `Voice.transcribe(audio)` in English with `vad_filter=True`, `beam_size=1`, `condition_on_previous_text=False`,
- in `app.py`, setting `HF_HUB_OFFLINE=1` before imports so nothing downloads by accident,
- after Record: transcribe on the background thread, then put the text in the input box and the log,
- "explain what int8 means".

## 3. Build it with your coding agent

| File | New or changed | What it does |
|---|---|---|
| `download_voice_model.py` | New | One-time download of the Whisper model into `models/` |
| `voice.py` | Changed | `load()` (once, offline only) and `transcribe(audio)` |
| `config.json` | Changed | Adds `whisper_model` |
| `app.py` | Changed | Sets offline mode; after recording, shows the transcript |

**Run it:** once, with internet: `python download_voice_model.py`. Then `python app.py`.

**What you should see:** click Record, say "Open Notepad please", pause. The status says "Transcribing locally…" and then `Open Notepad please.` appears in the text box. Turn off Wi-Fi and try again: it still works.

> **Stuck?** "Cannot load cached speech model" means the download didn't run, or ran in a different folder. Compare with `Voice.load` in the finished `voice.py`.

## 4. Read and explain

1. In `load()`, find `if self.model is not None: return`. What does this line save us from?
2. Find the `for folder in [str(ROOT / 'models'), None]:` loop. What does `None` mean here? Why try two places?
3. Find `local_files_only=True`. What would happen without it if the model was missing and you were online?
4. In `transcribe()`, find `language='en'`. Why tell the model the language instead of letting it guess?
5. Whisper returns `segments`. How does the code join them into one string?
6. Why does `app.py` set `HF_HUB_OFFLINE = '1'` *before* importing `voice`?

## 5. Tinker

Predict, test, then change it back.

1. Say the same sentence quietly, normally, and with music playing. Compare the transcripts.
2. In `config.json`, change `whisper_model` to `small.en` and run the download again. Is it more accurate? Is it slower?
3. Say a name or a word the model probably never heard (a friend's nickname, a made-up word). What does it write?
4. Time it: how many seconds from the end of your sentence to the text appearing? Then time a second try. Why is the first try slower?

## 6. Checkpoint ✓

- [ ] `download_voice_model.py` downloads the model once
- [ ] After recording, your words appear in the text box
- [ ] It works with Wi-Fi turned off
- [ ] The model loads only once (the second command is faster)
- [ ] A missing model gives a clear message, not a crash
- [ ] You can explain why running the model offline matters

**Next step:** right now you must click Record. Next, the assistant listens all the time, but only reacts to its name.

## Words to know

- **Speech recognition / speech-to-text (STT)**: turning spoken audio into written words.
- **Model**: a big set of learned numbers that turns an input (sound) into an output (text).
- **Spectrogram**: a picture of sound showing pitch and loudness over time.
- **Offline / local**: running on your own computer without the internet.
- **int8**: storing the model's numbers as small whole numbers to make it smaller and faster.
- **Cache**: a saved copy kept so it doesn't need downloading again.

<details>
<summary>Answer key (for teachers)</summary>

**Section 4**

1. Loading the model again for every command, which takes seconds and lots of memory.
2. `None` means "use the default Hugging Face cache folder". The project's own `models/` folder is tried first; if the student had already downloaded the model elsewhere (another project), that copy is reused.
3. It could silently download hundreds of MB in the middle of a voice command. With `local_files_only=True` it fails fast with a message to run the download script.
4. Guessing the language costs time and can go wrong on short commands (a short English phrase misheard as another language). `base.en` is English-only anyway.
5. `' '.join(s.text.strip() for s in segments).strip()`: each segment's text is trimmed, joined with spaces, and the result is trimmed again.
6. The Hugging Face library reads that setting when it's imported. Setting it first guarantees that nothing in the app can download models; only `download_voice_model.py` can.

**Section 5**

1. Quiet speech and music cause more mistakes (wrong or missing words). This is why a headset helps.
2. `small.en` is usually more accurate but noticeably slower and larger (about 480 MB).
3. It writes the closest-sounding real words it knows. Models can only produce what they learned.
4. The first try includes loading the model (`load()`); later tries reuse `self.model`.
</details>
