# Step 2 · Listen

> **You'll build:** a Record button that listens through the microphone, starts when you speak, and stops by itself when you pause.
> **Time:** about 60–90 minutes
> **Starts from:** your step 1
> **Reference:** the finished `voice.py` → `Voice.record`

## 1. Learn the idea

A microphone measures air pressure thousands of times a second. Each measurement is one number, called a **sample**, usually between −1 and +1. At 48,000 samples a second, one second of sound is a list of 48,000 numbers. **Sound is just numbers.**

To find out whether someone is speaking, we cut the sound into small **blocks** of 30 milliseconds and ask: how loud is this block? Loudness is measured with **RMS** (root mean square):

```
square every sample   →  makes them all positive
take the mean         →  the average
take the square root  →  back to the original scale
```

Quiet room ≈ 0.003. Normal speech ≈ 0.03 or more. Voice Desk uses a **threshold**: a block with RMS ≥ `voice_threshold` (0.012) counts as "voice".

Then a simple plan decides when a sentence starts and ends:

```
waiting ──(a loud block)──► recording ──(0.8 s of quiet)──► done
   │                             │
   └── 8 s with no voice: give up └── too long (max_utterance_seconds): stop
```

Two clever details:

- **Lead-in buffer.** The very first sound of a word ("s" in "stop") is quiet and might fall below the threshold. So while waiting, we keep the last 10 blocks (0.3 s), and add them to the recording when speech starts. No cut-off first letters.
- **Resampling.** Microphones record at 44,100 or 48,000 samples a second, but speech models want exactly **16,000**. We stretch or squeeze the list with `numpy.interp` (linear interpolation: drawing straight lines between known points to guess the values in between).

### Try it without a computer

**Human loudness meter (10 minutes).** One student reads a sentence with pauses. Another holds a phone sound meter app (or just listens) and raises a hand for "loud" and lowers it for "quiet", every second. A third student is the **recorder**: start writing when the hand first goes up; stop after the hand has stayed down for "one breath".

Did the recorder miss the first word? How would remembering "the last second before the hand went up" fix that? What happens if the threshold hand is set too low in a noisy room?

## 2. Design it in your own words

1. What numbers does the recorder need to know? (How big is a block? How loud is "voice"? How long is a pause?)
2. Write the waiting → recording → done rules in your own words.
3. What should happen if nobody says anything at all?
4. Why keep a little sound from *before* the voice started?
5. The model wants 16,000 samples per second. What has to happen if the microphone gives 48,000?
6. Recording takes seconds. Which lesson from step 1 tells you where it must run?

**Turning it into a prompt.** Your prompt should mention:

- a `Voice` class in `voice.py` with a `record(stop_event, status)` method,
- `sounddevice.InputStream`, mono, `float32`, blocks of 30 ms,
- RMS per block compared with `voice_threshold` (from `config.json`, default 0.012),
- a lead-in buffer of the last 10 blocks, end after 0.8 s of silence, give up after 8 s, and a maximum length `max_utterance_seconds` (12),
- resampling to 16,000 Hz with `numpy.interp`,
- a `microphone_device` setting (`null` = default),
- a Record button in `app.py` that records on a background thread and reports how many seconds were heard,
- an `audio_lock` so recording and speaking never happen at the same time,
- "never save audio to a file".

## 3. Build it with your coding agent

| File | New or changed | What it does |
|---|---|---|
| `voice.py` | New | `Voice.record()`: blocks, RMS, threshold, lead-in, silence end, resample |
| `config.json` | Changed | Adds `voice_threshold`, `max_utterance_seconds`, `microphone_device` |
| `app.py` | Changed | A Record button; recording runs on a thread; the result goes through the `events` queue |

**Run it:** `python app.py`

**What you should see:** click Record and the status says "Listening now". Say "Hello there" and pause. After about a second it stops and the log says something like "Heard 1.6 seconds of speech". Click Record and stay silent: after 8 seconds it gives up politely.

> **Stuck?** If nothing is ever heard, run `python -m sounddevice` to see your microphones, check Windows microphone permission, and try `voice_threshold: 0.006`. Compare with `Voice.record` in the finished `voice.py`.

## 4. Read and explain

1. Find the line that computes `active`. Read it from the inside out. Which part is "square", which is "mean", which is "root"?
2. Find `lead = lead[-10:]`. What does `[-10:]` keep? How many seconds is that?
3. Find `silent = 0 if active else silent + size/rate`. What does `size/rate` measure? Why reset to 0 on an active block?
4. Which condition ends the recording? Name both reasons.
5. Find `with self.audio_lock:`. In step 1, who else uses `audio_lock`? What would go wrong without it?
6. In the resampling lines, if the microphone rate is 48,000, how many samples does 1 second become?

## 5. Tinker

Predict, test, then change it back.

1. Change `voice_threshold` to `0.05`. Speak normally. Then try `0.002`.
2. Change the silence rule from `0.8` to `2.0`. Say a sentence with a short pause in the middle.
3. Change `lead[-10:]` to `lead[-1:]`. Record a word starting with "s" or "f" (it won't be checked until step 3, but listen for it later).
4. Set `max_utterance_seconds` to `3` and talk for a long time.

## 6. Checkpoint ✓

- [ ] Record starts listening, and stops by itself about 0.8 s after you stop talking
- [ ] Saying nothing gives up after about 8 seconds
- [ ] Talking for a long time stops at the maximum length
- [ ] The window never freezes while recording
- [ ] No audio file is ever saved
- [ ] You can explain RMS and the threshold in your own words

**Next step:** you have the sound as numbers. Next, an AI model turns them into words.

## Words to know

- **Sample**: one measurement of the microphone, a number between −1 and +1.
- **Sample rate**: samples per second (44,100, 48,000, or 16,000 for speech models).
- **RMS (root mean square)**: a way to measure how loud a block of samples is.
- **Threshold**: a cut-off value. Above it counts as "voice", below as "quiet".
- **Resampling**: changing the sample rate of a recording.
- **Lock**: a token that only one thread can hold at a time.

<details>
<summary>Answer key (for teachers)</summary>

**Section 4**

1. `float(np.sqrt(np.mean(block * block))) >= threshold`. `block * block` squares, `np.mean` averages, `np.sqrt` is the root. Then it's compared with the threshold.
2. The last 10 blocks. Each block is 30 ms (`size = rate * 0.03`), so 0.3 s of sound before the voice started.
3. The length of one block in seconds (samples ÷ samples per second = 0.03 s). Silence must be *continuous*: any voiced block means the speaker is still talking, so the counter starts again.
4. `if silent >= 0.8 or time.monotonic() - speech_start >= maximum: break`: 0.8 s of continuous quiet, or the utterance reached the maximum length. (Before speech starts, 8 s with no voice returns `None`.)
5. `speaker_loop` holds `audio_lock` while speaking. Without it, the microphone would record the laptop's own voice and treat it as a command.
6. `length = round(len(audio) * 16000 / rate)` → 48,000 × 16,000 ÷ 48,000 = 16,000 samples.

**Section 5**

1. At 0.05 normal speech may never count as voice (gives up after 8 s, or stops mid-sentence). At 0.002 background noise counts as voice, so it starts instantly and may never see 0.8 s of quiet, running until the maximum length.
2. Pauses shorter than 2 s no longer end the recording. It waits longer before finishing, so responses feel slower.
3. Only 30 ms of lead-in: soft starting sounds may be cut, so Whisper later hears "top" instead of "stop".
4. Recording stops at 3 s even mid-word. (The code clamps the value between 3 and 30.)
</details>
