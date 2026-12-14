# Step 1 · Talk Back

> **You'll build:** a window with a text box. Type a sentence, press Send, and your laptop says it out loud.
> **Time:** about 60 minutes
> **Starts from:** an empty folder with `CLAUDE.md` (copied from `learn/student-CLAUDE.md`)
> **Reference:** the finished `app.py` in the repository root → `speak_process`, `say`, `speaker_loop`, `poll`

## 1. Learn the idea

Every app with a window works the same way underneath. It runs an **event loop**: a loop that waits for something to happen (a click, a key press, a timer), deals with it quickly, and goes back to waiting. In Python's built-in window toolkit, **tkinter**, that loop is `root.mainloop()`.

The golden rule of event loops: **never make the loop wait**. If a button's code takes 3 seconds, the whole window freezes for 3 seconds. You can't move it, click it or close it.

Talking takes seconds. So Voice Desk never speaks inside the event loop:

```
Send button ──► say(text) ──► speech queue ──► speaker_loop (background) ──► laptop speaks
   (instant)      (instant)     a waiting line     takes its time
```

A **queue** is a waiting line, like at a shop counter. `say()` puts the sentence in the line and returns immediately. A separate **thread** (a second worker running at the same time) takes sentences out one by one and speaks them.

**Text-to-speech** uses `pyttsx3`, which talks to the voices built into Windows. Voice Desk even runs each sentence in a separate little Python process (`python app.py --speak "Hello"`), because Windows' speech engine and tkinter don't always get along in the same program.

The window also needs to hear back from background workers ("I finished speaking", "an error happened"). Workers must **never touch the window directly**, only the event loop may. So they put messages in another queue, `events`, and the window checks that queue every 200 ms with `root.after(200, poll)`.

### Try it without a computer

**The restaurant (10 minutes).** One student is the **waiter** (the event loop). Others are **customers** and one is the **cook** (the speaker thread).

1. Round 1: the waiter takes an order, then *goes and cooks it themselves* (counting slowly to 20) before taking the next order. Customers time how long they wait.
2. Round 2: the waiter writes each order on a sticky note and puts it on the kitchen pass (the queue). The cook works through the notes. The waiter keeps taking orders.

Which round felt like a frozen app? Who is allowed to talk to customers? (Only the waiter. The cook puts a "ready" note back on the pass.)

## 2. Design it in your own words

1. What should the window show? List every box, button and label.
2. What should happen, step by step, between clicking Send and hearing the voice?
3. Why can't the Send button's code just speak the text itself?
4. How does a background worker tell the window that something went wrong, without touching the window?
5. Which settings belong in `config.json`? (Hint: how fast should it talk?)

**Turning it into a prompt.** Describe the window first, then the flow. Your prompt should mention:

- `app.py` with a tkinter window: a text entry, a Send button, a status label and an activity log,
- `config.json` with `speech_rate` (170 words per minute),
- a `say(text)` function that only puts text in a speech queue,
- a background `speaker_loop` thread that speaks each sentence with `pyttsx3`, in a separate process (`app.py --speak "text"`),
- an `events` queue and a `poll()` function that runs every 200 ms with `root.after`,
- "only change what this step needs" and "explain why the window doesn't freeze".

## 3. Build it with your coding agent

| File | New or changed | What it does |
|---|---|---|
| `config.json` | New | Settings; for now just `speech_rate` |
| `app.py` | New | The window, `say()`, `speaker_loop()`, `speak_process()` for `--speak`, and `poll()` |

**Run it:** `python app.py`

**What you should see:** a window. Type `Hello, I am your assistant` and press Send. The sentence appears in the log, and a moment later the laptop says it. While it's talking, you can still drag the window around and type the next sentence.

> **Stuck?** Compare with `speak_process`, `say`, `speaker_loop` and `poll` in the finished `app.py`. Read the last line of any error in the terminal first.

## 4. Read and explain

1. Find `say()`. How many lines is it? Why is it allowed to be that short?
2. In `speaker_loop`, find `self.speech.get(timeout=0.3)`. What happens when the queue is empty? Why a timeout instead of waiting forever?
3. Find where `app.py` checks for `--speak` at the very top. Who runs `app.py --speak`, and why a separate process?
4. Find `self.root.after(200, self.poll)` at the end of `poll()`. What would happen if you deleted that line?
5. A background thread hits an error. Trace how the message reaches the screen. Which function finally writes it into the log?

## 5. Tinker

Predict, test, then change it back.

1. In `config.json`, change `speech_rate` from `170` to `300`. Then try `80`.
2. In `poll()`, change `200` to `3000`. Press Send a few times quickly. What feels different?
3. Temporarily replace `say()` so it calls `speak_process(text)` directly instead of using the queue. Press Send and try to drag the window while it speaks.

## 6. Checkpoint ✓

- [ ] Typing a sentence and pressing Send makes the laptop say it
- [ ] The window never freezes while the laptop talks
- [ ] Several sentences sent quickly are spoken one after another, in order
- [ ] Errors appear in the activity log instead of crashing the app
- [ ] You can explain "the event loop must never wait"

**Next step:** the laptop can talk. Now it needs to listen.

## Words to know

- **Event loop**: the loop at the heart of every window that waits for events and handles them.
- **Thread**: a second worker inside the same program, running at the same time.
- **Process**: a whole separate running program.
- **Queue**: a first-in, first-out waiting line that threads can safely share.
- **Text-to-speech (TTS)**: turning written words into spoken audio.

<details>
<summary>Answer key (for teachers)</summary>

**Section 4**

1. One line: `self.speech.put(text)`. It only adds the sentence to the queue and returns, so the event loop is never blocked. `speaker_loop` does the slow part.
2. `get` waits up to 0.3 s, then raises `queue.Empty`, and the loop `continue`s. The timeout lets the loop check `self.stop` regularly, so the thread can end when the app closes.
3. `speaker_loop` runs it with `subprocess.run([console_python(), 'app.py', '--speak', text])`. The Windows speech driver used by `pyttsx3` can conflict with tkinter and threads in one process. A fresh process for each sentence keeps them apart, and a crash there can't take the window down.
4. `poll` would run only once. Events from background threads would never be handled again and due reminders would never fire (later steps). The window would still open, but look dead.
5. The thread does `self.events.put(('speech_error', str(exc)))`. `poll` takes it from the queue and calls `handle_event`, which calls `self.report(...)`, which inserts it into the log widget on the UI thread.

**Section 5**

1. 300 is very fast, 80 very slow. The value is roughly words per minute.
2. The app now reacts to background events only every 3 s: replies and errors appear late. Nothing freezes, it's just slow to notice.
3. The window freezes (can't be dragged, shows "Not responding") until the sentence is finished. That's why the queue exists.
</details>
