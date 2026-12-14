# Step 8 · Reminders

> **You'll build:** "Assistant, remind me to stretch in 2 minutes" or "add maths homework tomorrow at 5 pm". The assistant reads it back, you say "save reminder", and it speaks the reminder at the right time, even if you closed and reopened the app.
> **Time:** about 90 minutes
> **Starts from:** your step 7
> **Reference:** the finished `core.py` → `resolve_due`, `TaskStore`; `app.py` → `handle_intent`, `save_task`, `poll`, `refresh`, `cancel`

## 1. Learn the idea

**Time is tricky.** "At 5 pm" could mean today or tomorrow. "In 2 minutes" depends on *when* you said it. So we split the job:

- The **AI** only fills in boxes: `title`, `date` (YYYY-MM-DD or empty), `time` (24-hour HH:MM or empty), `delay_minutes`.
- **Python** (`resolve_due`) turns those boxes into an exact moment, with clear rules:

```
delay_minutes > 0          → now + delay                      ("in 2 minutes")
   …and a date/time too?   → refuse: the AI mixed them up
time missing or not HH:MM  → refuse: "Please include a clear time"
date given                 → that date at that time; in the past? refuse
no date                    → today at that time; already passed? → tomorrow
```

The AI is never trusted to do maths with dates. We give it today's date so it can turn "tomorrow" or "Friday" into a real date, but Python checks the result.

**Read it back before saving.** The assistant says "stretch, on Tuesday 14 December at 3:47 PM. Say save reminder". Only "save reminder" (the user's exact words, step 5) or the Save button actually saves it. Mistakes get caught *before* they're saved.

**Remembering after closing.** Variables disappear when a program ends. To keep reminders, we use a **database**, SQLite, which stores everything in one file (`tasks.sqlite3`). It's built into Python. One table:

| id | title | due (seconds since 1970) | state |
|---|---|---|---|
| 1 | stretch | 1765723620.0 | pending |
| 2 | maths homework | 1765818000.0 | notified |

**Checking on time.** `poll()` already runs every 200 ms. Now it also asks the database: "any `pending` reminders with `due` ≤ now?" Each one is shown, spoken, and marked `notified` so it never fires twice. If the laptop was off at that time, it fires as soon as the app opens again.

**SQL safely.** We never glue user text into SQL. We use `?` placeholders: `INSERT INTO tasks(title,due) VALUES (?,?)`. The database treats the title as plain data, even if it contains SQL-looking text.

### Try it without a computer

**Human alarm clock (10 minutes).** Write reminders on cards: "stretch in 3 minutes", "drink water at [a time 5 minutes from now]", "call grandma at 9" (am or pm?). One student is Python: for each card, write the exact clock time on the back, or write "REFUSE" with a reason. Put the cards in order of time in a box (the database). Every minute, the "poll" student checks the box and reads out any card that's due, then turns it face down.

Which card was ambiguous? What happens to a card if the poll student leaves the room for 10 minutes and comes back?

## 2. Design it in your own words

1. Which parts of a reminder does the AI fill in, and which part does Python calculate?
2. Write the rules for "in N minutes", "at a time today", "at a time that already passed today", and "on a past date".
3. Why read the reminder back before saving?
4. What columns does the database table need? Why store `due` as a number?
5. How does a reminder fire? How do you make sure it fires only once?
6. How can a user cancel a saved reminder?

**Turning it into a prompt.** Your prompt should mention:

- adding `add_task` and `list_tasks` to the AI's actions, with the date/time/delay rules and two examples in the system prompt,
- `resolve_due(intent, now)` with the rules from question 2, using the laptop's local time,
- `TaskStore` with SQLite (`tasks.sqlite3`): `add`, `all`, `due`, `mark` (`notified` or `cancelled` only), `?` placeholders,
- a pending reminder preview, a Save reminder button and the exact phrase "save reminder",
- `poll()` firing due reminders: show, speak, mark notified,
- a reminders table in the window with a Cancel selected button,
- "show my tasks" reading out up to five pending reminders,
- unit tests for `resolve_due` with a fixed `now`.

## 3. Build it with your coding agent

| File | New or changed | What it does |
|---|---|---|
| `core.py` | Changed | `add_task`/`list_tasks` actions and prompt rules; `resolve_due`; `TaskStore` |
| `app.py` | Changed | Reminder preview and saving, `poll` firing due tasks, reminders table, cancel |
| `test_core.py` | Changed | Tests for `resolve_due`: delays, today vs. tomorrow, past dates, bad times |

**Run it:** `python app.py`. Make sure Ollama is running.

**What you should see:** "Assistant, remind me to stretch in 1 minute" → it reads back the exact time → "Assistant, save reminder" → it appears in the table. A minute later: "Reminder: stretch" is spoken and its state becomes `notified`. Add a reminder for 2 minutes, close the app, wait 3 minutes, reopen it: the reminder fires right away.

> **Stuck?** Use the tests: `resolve_due` with a fixed `now` is much easier to debug than waiting for real time. Compare with `resolve_due` and `TaskStore` in the finished `core.py`.

## 4. Read and explain

1. In `resolve_due`, why does a delay combined with a date or time raise an error instead of picking one?
2. Find `if due <= now:`. Explain the two different outcomes and why they're different.
3. In `TaskStore.__init__`, what does `CREATE TABLE IF NOT EXISTS` do on the second run of the app?
4. Find the `due()` query. Why does it check *both* `state='pending'` and `due<=?`?
5. In `mark()`, why are only `'notified'` and `'cancelled'` allowed?
6. In `save_task()`, why check `if due <= datetime.now()` again, when `resolve_due` already did?

## 5. Tinker

Predict, test, then change it back.

1. Say "Assistant, remind me to eat at 7". Morning or evening? What does the AI do?
2. Set a reminder for 1 minute, save it, and put the laptop to sleep for 3 minutes.
3. Open `tasks.sqlite3` with a free SQLite viewer (e.g. DB Browser for SQLite). Find the `due` number of your reminder and convert it with `datetime.fromtimestamp(...)` in Python.
4. Remove the `self.store.mark(task['id'], 'notified')` line in `poll()` and set a 1-minute reminder. Then put it back!

## 6. Checkpoint ✓

- [ ] "In N minutes" and "at a time" reminders get the correct exact time
- [ ] Unclear times are refused or questioned, never guessed
- [ ] Nothing is saved until "save reminder" or the Save button
- [ ] Reminders fire once, are spoken, and are marked notified
- [ ] Reminders survive closing and reopening the app
- [ ] Saved reminders can be cancelled
- [ ] `resolve_due` tests pass
- [ ] You can explain why the AI fills boxes but Python does the date maths

**Next step:** some commands are risky. Next, the assistant asks for confirmation, and you get a grid for precise clicks.

## Words to know

- **Database**: an organised store of data that survives after the program ends.
- **SQLite**: a small database that lives in a single file.
- **SQL**: the language used to ask a database for data.
- **Placeholder (`?`)**: a slot in an SQL command filled safely with a value.
- **Timestamp**: a moment stored as seconds since 1 January 1970.
- **Persistence**: keeping data between runs of a program.

<details>
<summary>Answer key (for teachers)</summary>

**Section 4**

1. The two are contradictory (when should "in 10 minutes at 5 pm" fire?). Guessing could create a reminder at the wrong time; refusing makes the user say it clearly.
2. With an explicit date, a past moment is an error ("That date and time have passed"), because the user asked for that specific day. Without a date, a time that already passed today means the next occurrence: `due += timedelta(days=1)` (e.g. "at 9" said at 10 pm → 9 tomorrow).
3. Nothing. The table already exists in the file, so existing reminders are kept.
4. `due<=?` alone would return reminders that were already notified or cancelled, firing them again every 200 ms. `state='pending'` alone would fire future reminders immediately.
5. To stop mistakes elsewhere in the code from writing nonsense states. `pending` is only set when a task is created; it can then only move to one of the two final states.
6. Time passes between the read-back and saying "save reminder". A reminder "in 1 minute" left unsaved for 2 minutes would be in the past; saving it would fire immediately, which is confusing, so the user is asked to submit it again.

**Section 5**

1. The system prompt tells the AI to return `help` and ask for clarification on ambiguous AM/PM. It may still pick one; the read-back lets the user catch it.
2. On wake, the next `poll` finds it overdue and fires it immediately.
3. The `due` value is a float like `1765723620.0`; `datetime.fromtimestamp` turns it back into the local date and time.
4. The reminder fires again every 200 ms (it stays `pending`), repeating forever.
</details>
