# Step 4 · Wake Word

> **You'll build:** a "Start hands-free" button. The assistant then listens all the time, but only reacts to sentences that *start* with "Assistant".
> **Time:** about 60–90 minutes
> **Starts from:** your step 3
> **Reference:** the finished `app.py` → `toggle_handsfree`, `handsfree_loop`, `stop_handsfree`; `desktop.py` → `wake_command`

## 1. Learn the idea

Hands-free mode is a loop running on a background thread:

```
while hands-free is on:
    if the assistant is busy or talking: wait a moment, try again
    record one utterance          (step 2)
    transcribe it                 (step 3)
    does it start with "Assistant"?  no → ignore it, loop again
                                     yes → send the rest to the window, wait until it's done
```

**The wake phrase must be at the start.** Imagine a TV in the background saying "…and the assistant manager said open the door". If we searched for "assistant" *anywhere*, the TV could control your laptop. So we use a **regular expression** (a pattern for matching text) that is **anchored** with `^`, meaning "the very beginning":

```
^\s*assistant\b[\s,.:;!?-]*(.*)$
│ │    │      │      │       └─ capture everything after: the command
│ │    │      │      └─ skip any commas, dots, spaces after the word
│ │    │      └─ a word boundary: "assistants" or "assistanted" don't count
│ │    └─ the wake word (from config.json)
│ └─ allow spaces before it
└─ must be the start of the text
```

"Assistant, open Notepad." → `open Notepad.`
"My assistant can open Notepad" → no match, ignored.

**Stopping safely.** Threads can't be "killed" from outside in Python. Instead, we use a `threading.Event`, a flag that one thread sets and another checks. "Stop listening" sets the flag; the loop notices it and ends by itself.

**Not hearing yourself.** When the assistant replies out loud, the microphone would hear it. The loop waits while `speaking` is set or speech is still queued, and the `audio_lock` from step 2 makes sure recording and speaking never overlap.

**One at a time.** After hearing a command, the loop waits for `cycle_done` before listening again, so two commands never run on top of each other.

### Try it without a computer

**Simon says (10 minutes).** Play Simon Says, with one twist: the command only counts if "Simon says" is the *first* thing said. The caller tries to trick the class: "I heard that Simon says touch your nose." Who moved?

Then discuss: why is "must be at the start" safer than "must be somewhere in the sentence"? What could still trick it? (Someone in the room saying "Assistant, …" on purpose.)

## 2. Design it in your own words

1. Write the hands-free loop in your own words, including when it should *not* listen.
2. Write, in plain words, the rule for "this sentence is for me". What should be removed, what kept?
3. How does the Stop button tell the background loop to stop?
4. While hands-free is on, should the Record and Send buttons still work? Why or why not?
5. What should happen if someone says only "Assistant" and nothing else?

**Turning it into a prompt.** Your prompt should mention:

- `wake_command(text, wake)` in a new `desktop.py`, using an anchored, case-insensitive regex with a word boundary, returning the command or `None`,
- `wake_phrase` in `config.json` (`"assistant"`),
- a Start hands-free button that runs `handsfree_loop(stop_event)` on a thread, and toggles to stop,
- the loop skips listening while busy or speaking, and waits for `cycle_done` after each command,
- `stop_handsfree()` sets the stop event and cancels pending work,
- Record and Send disabled while hands-free is on,
- for now, the window just shows and says back the command it heard ("You said: open Notepad"),
- a short unit test for `wake_command`.

## 3. Build it with your coding agent

| File | New or changed | What it does |
|---|---|---|
| `desktop.py` | New | `wake_command()` only, for now |
| `config.json` | Changed | Adds `wake_phrase` |
| `app.py` | Changed | Start/stop hands-free, `handsfree_loop`, `stop_handsfree`, `cycle_done` and `speaking` events |
| `test_core.py` (or `test_desktop.py`) | New | Tests that `wake_command` accepts and rejects the right sentences |

**Run it:** `python app.py`, then `python -m unittest -v` for the tests.

**What you should see:** click Start hands-free. Say "Open Notepad": nothing happens. Say "Assistant, open Notepad": the log shows `You: open Notepad` and the laptop repeats it. While it talks, it doesn't hear itself. Click the button again (or say "Assistant, stop listening" once step 5 exists) and it stops.

> **Stuck?** Test the regex alone in Python first: `wake_command("Assistant, hello")` should give `'hello'`. Compare with `wake_command` in the finished `desktop.py`.

## 4. Read and explain

1. In `wake_command`, what does `re.escape(wake)` protect against? (Hint: what if the wake phrase contained a `.`?)
2. Which part of the pattern rejects "Assistants, open Notepad"? Which part allows "assistant: open notepad"?
3. In `handsfree_loop`, find the `if self.busy or self.speaking.is_set() or not self.speech.empty():` line. Name each of the three reasons not to listen yet.
4. Find `self.cycle_done.clear()` and the `while … not self.cycle_done.wait(0.1)` loop after it. What would happen without this waiting?
5. The loop runs on a background thread, but the command must be shown in the window. How does it get there?
6. In `stop_handsfree`, why set `action_cancel` as well as `voice_stop`?

## 5. Tinker

Predict, test, then change it back.

1. Change `wake_phrase` to `computer`. Say "Assistant, hello", then "Computer, hello".
2. Remove the `^` from the pattern *and* change `re.match` to `re.search`. Say "My assistant says hello".
3. Remove the `\b`. What new word would now wake it up? Write a test for it.
4. Remove `or self.speaking.is_set()` from the loop and say "Assistant, hello" with speakers (not a headset).

## 6. Checkpoint ✓

- [ ] Hands-free mode reacts to "Assistant, …" and ignores other sentences
- [ ] "Assistant" in the middle of a sentence is ignored
- [ ] The assistant never hears its own voice as a command
- [ ] Only one command is handled at a time
- [ ] Stopping hands-free works and the app stays responsive
- [ ] `python -m unittest -v` passes your wake-word tests

**Next step:** the assistant hears "open Notepad". Next, it actually opens it, and presses keys for you.

## Words to know

- **Wake word / wake phrase**: the word that tells the assistant a command is for it.
- **Regular expression (regex)**: a small pattern language for finding and matching text.
- **Anchor (`^`)**: a regex symbol meaning "at the start".
- **Word boundary (`\b`)**: the edge of a word, so "cat" doesn't match inside "catalog".
- **Event (threading)**: a shared on/off flag threads use to signal each other.
- **Unit test**: a small automatic check that a function gives the right answer.

<details>
<summary>Answer key (for teachers)</summary>

**Section 4**

1. Characters with special meaning in regex. A `.` would match any character, `+` would mean "repeat". `re.escape` makes the wake phrase match literally.
2. `\b` (word boundary) rejects "Assistants", since there is no boundary between "t" and "s". `[\s,.:;!?-]*` skips the colon and spaces after "assistant".
3. `self.busy`: a command is still being processed. `self.speaking.is_set()`: the assistant is talking right now. `not self.speech.empty()`: more sentences are waiting to be spoken.
4. The loop would immediately record again while the last command is still running. It could hear a second command and start it before the first finished (or record the reply).
5. `self.events.put(('heard', (command_text, target, stop_event)))`. `poll` on the UI thread takes it and calls `process_text`.
6. `voice_stop` stops listening. `action_cancel` also cancels work already in progress (for example a command waiting for Ollama or mid-dictation in later steps), so "stop" really stops.

**Section 5**

1. "Assistant, hello" is ignored; "Computer, hello" works. The wake phrase is just a setting.
2. It now wakes up and treats "says hello" as the command: `re.search` looks anywhere in the text. (`re.match` alone already only matches at the start; the `^` makes that explicit and stays correct even if someone later switches to `search`.)
3. "Assistants", "assistantship", etc. would wake it.
4. Through speakers, the laptop's own reply can be recorded and treated as a new utterance (only a problem if the reply starts with the wake word, but it also wastes a listening cycle).
</details>
