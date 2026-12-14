# Voice Desk: teacher guide

Students rebuild Voice Desk, a voice assistant that controls a Windows laptop, from an empty folder in **12 steps**. For each step, they learn the idea first. Then they describe what to build in their own words, build it with a coding agent (such as Claude Code), and explain the code it wrote.

- **Age:** about 13–17, some basic Python helps (variables, `if`, functions)
- **Length:** 12 sessions of 60–90 minutes
- **Needs:** a Windows 10/11 laptop with a microphone (a headset is best), Python 3.12, [Ollama](https://ollama.com/download), a coding agent, and a quiet-ish room

## What's in this folder

```
learn/
├── README.md              this guide
├── student-CLAUDE.md      tutor rules for the student's coding agent (copy into their project)
└── steps/
    ├── 01-talk-back/
    │   └── LESSON.md      the lesson: concept, activity, design questions, explain-back, tinkering, checklist
    ├── 02-listen/
    └── … up to 12-spotify/
```

**Answer key and rescue point.** The finished app in the repository root is the reference for every step. Each lesson says which files and functions to compare against. The finished files do more than any single step needs, so a student who falls behind should ask their agent to bring their project up to the checkpoint described in the lesson. Copying whole files from the root skips ahead.

## Course map

| Step | Students build | Big idea | New files |
|---|---|---|---|
| 01 Talk back | A window where you type a sentence and the laptop says it aloud | **The GUI event loop**; text-to-speech | `app.py`, `config.json` |
| 02 Listen | Record your voice until you stop talking | **Sound is numbers**; loudness (RMS), thresholds, silence detection | `voice.py` → `Voice.record` |
| 03 Speech to text | Your words appear on screen, typed by the computer | **How a speech model works**; running AI offline | `voice.py` → `load`, `transcribe`; `download_voice_model.py` |
| 04 Wake word | Hands-free mode that only reacts to "Assistant, …" | **Threads**; anchored pattern matching; not hearing yourself | `desktop.py` → `wake_command` |
| 05 Exact commands | "Assistant, copy / new tab / volume up" really work | **Allow-lists and validation**; mapping words → actions | `desktop.py` → `Command`, `validate`, `fast_command`, `Desktop.execute` |
| 06 The right window | Dictation and clicks go to the app you were using | **Focus**; safety checks; fail-safes | `desktop.py` → `foreground`, `focus`, `open_app` |
| 07 Local AI | Free wording like "could you open my documents?" | **An LLM as a classifier**; structured output; never trust model output | `core.py` → `parse_command`, `validate_intent` |
| 08 Reminders | "Remind me to stretch in 2 minutes" fires on time, even after a restart | **Time and dates**; databases; persistence | `core.py` → `resolve_due`, `TaskStore` |
| 09 Confirm and grid | Risky actions wait for "confirm action"; a 3×3 grid for precise clicks | **Human in the loop**; divide and conquer | (changes `app.py`; `desktop.py` → `grid_cell`) |
| 10 Online services | Search Google, play on YouTube, search Spotify | **URLs and encoding**; privacy switches | `online.py`, `requirements-online.txt` |
| 11 Dashboard | A proper app with pages, settings and a double-click launcher | **Separating UI from logic**; validating settings | `dashboard.py`, `Start_Assistant.pyw`, `check_setup.py` |
| 12 Spotify (bonus) | Play an exact song on Spotify by voice | **OAuth sign-in and tokens** | `spotify_control.py`, `setup_spotify.py` |

Steps 1–4 make a program that hears you. Steps 5–9 make it control the laptop safely. Steps 10–12 connect it to the internet and polish it.

## How every lesson runs

Every `LESSON.md` follows the same six parts. Each part keeps the learning ahead of the coding agent.

1. **Learn the idea** (15–20 min). Read and discuss the concept, then do the activity away from the computer.
2. **Design it in your own words.** Students write answers to the design questions *before* touching the agent. Their answers become their prompt. The lesson gives prompt *hints*, never a finished prompt.
3. **Build it with your coding agent.** The agent builds only this step. The table of files shows what should appear.
4. **Read and explain.** Students answer explain-back questions that point at real functions and lines. **Don't move on until they can.** This is where the learning is checked.
5. **Tinker.** Change one number, predict what happens, then test it.
6. **Checkpoint ✓.** Tick the checklist. If something is missing, compare with the finished file in the repository root.

Answer keys sit at the bottom of each lesson in a collapsed "Answer key (for teachers)" section. They refer to the finished code in the repository root.

## Setting up a student's project

1. Make an empty folder for the student, e.g. `my-voice-desk/`.
2. Copy `learn/student-CLAUDE.md` into it **as `CLAUDE.md`**. Claude Code reads this file automatically. It makes the agent:
   - build only the current step
   - ask the student to explain the idea first
   - comment its code and explain it
   - leave a small `TODO(student)` for the student to write themselves
3. Optional: in Claude Code, switch the output style to **Learning**. The agent then asks the student to write some pieces of code.
4. Install the packages once, from the repository root:

   ```cmd
   python -m pip install -r requirements.txt
   ```

5. Give students the `LESSON.md` for the current step. Keep the finished repository available for comparison, but discourage copying from it by default.

## Running the student's project (or the finished app)

From the folder that contains `app.py`:

```cmd
python app.py
```

From step 3 onwards, the speech model must be downloaded once with internet (`python download_voice_model.py`). From step 7 onwards, Ollama must be running with a local model (`ollama pull llama3.2`).

## Practical tips

- **Microphone permission:** Windows Settings → Privacy & security → Microphone → turn on "Let desktop apps access your microphone".
- **Which microphone?** `python -m sounddevice` lists devices. Put the input number in `microphone_device` in `config.json`.
- **Noise:** a classroom is loud. Headsets help a lot. If recording never stops, raise `voice_threshold`. If it never starts, lower it.
- **Safety:** from step 5 the program presses real keys and clicks real buttons. Test in Notepad, not in a document that matters. Moving the mouse into the top-left corner stops PyAutoGUI. Don't let students test shut down or restart during class.
- **Privacy:** speech recognition (Whisper) and understanding (Ollama) run on the laptop. No audio is saved or uploaded. Only step 10 and 12 commands use the internet, and each has an on/off switch in `config.json`. This is a good conversation about responsible AI in steps 3 and 7.
- **Internet:** needed once for packages, the Whisper model (about 150 MB for `base.en`) and the Ollama model (about 2 GB for `llama3.2`). After that, steps 1–9 work offline.

## Assessment ideas

- The explain-back answers (section 4) are written evidence of understanding, one set per step.
- After step 4: "Draw the path of one spoken sentence, from the microphone to the screen, from memory."
- After step 7: "Give one example of a command the AI could misunderstand, and explain which line of code stops it from doing harm."
- After step 9: "Why must *you* say 'confirm action', and not the AI?"
- Final mini-project: add one new voice command, such as "open Paint", "take a screenshot" or "what time is it". Students write the design first, then build and explain it.

## For maintainers

The finished app lives in the repository root. Lessons quote function names, numbers and settings from it (for example `voice_threshold = 0.012`, the 0.8 s silence rule and the 45 s confirmation window). If you change those in the finished app, update the lessons and answer keys to match.
