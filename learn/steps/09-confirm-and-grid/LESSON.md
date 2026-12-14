# Step 9 · Confirm and Grid

> **You'll build:** two things. (1) Risky commands such as "close window" or "shut down computer" wait until you say "Assistant, confirm action". (2) "Show grid" covers the screen with 9 numbered boxes. "Grid five" zooms into box 5, and "click" clicks exactly there.
> **Time:** about 90 minutes
> **Starts from:** your step 8
> **Reference:** the finished `app.py` → `handle_control`, `execute_control`, `show_grid`, `draw_grid`, `hide_grid`; `desktop.py` → `CONFIRM_ACTIONS`, `grid_cell`

## 1. Learn the idea

### Part A: a human in the loop

Speech recognition makes mistakes. "Close tab" might be what Whisper heard when you said "clothes tag". For most commands that's annoying but harmless. For **closing, locking, restarting and shutting down**, it could lose your work.

So those commands (`CONFIRM_ACTIONS`) are **staged**, not run:

```
"Assistant, close window"
    → pending_action = (command, target window, deadline = now + 45 s)
    → says: "Request: close window in Notepad. Say Assistant, confirm action, or Assistant, cancel action."

"Assistant, confirm action"     (within 45 s)  → run it, with confirmed=True
"Assistant, cancel action"                    → forget it
45 seconds pass / any other command            → it expires
```

The confirmation must be the **user's exact words**. `validate_intent` (step 7) refuses `confirm_action` from the AI, and `Desktop.execute` refuses a confirm action unless `confirmed=True`. Two locks on the same door.

Shutdown and restart use Windows' `shutdown.exe` with `/t 0` and **no `/f`** (force), so Windows still asks about unsaved documents.

### Part B: divide and conquer

Clicking a small button by voice is hard: "move mouse right 237" is no fun. Instead, Voice Desk splits the screen into a 3×3 grid:

```
┌───┬───┬───┐            "grid five"          ┌─┬─┬─┐
│ 1 │ 2 │ 3 │       ─────────────────►         │1│2│3│   ← now only the middle box,
├───┼───┼───┤                                  ├─┼─┼─┤      split into 9 again
│ 4 │ 5 │ 6 │                                  │4│5│6│
├───┼───┼───┤                                  ├─┼─┼─┤
│ 7 │ 8 │ 9 │                                  │7│8│9│
└───┴───┴───┘                                  └─┴─┴─┘
```

Each choice makes the area 3 times narrower and 3 times shorter. After 4 choices, a 1920-pixel-wide screen is down to about 24 pixels: enough to hit a button. This is **divide and conquer**: solve a big problem by repeatedly cutting it into smaller pieces (like finding a word in a dictionary).

Box number → row and column is a neat bit of maths: `row, col = divmod(number - 1, 3)`. For 5: `divmod(4, 3) = (1, 1)`, the middle.

The grid is a see-through (`alpha 0.35`), always-on-top, borderless tkinter window. After each choice the mouse moves to the centre of the chosen box. "Click" hides the grid and clicks there, in the window that was active when you said "show grid".

### Try it without a computer

**Find the dot (10 minutes).** Draw a tiny dot somewhere on a big sheet of paper and hide it from one student. That student may only ask "which of the 9 boxes?" (fold or draw a 3×3 grid each time). Count how many questions it takes to land within 1 cm of the dot. Try with a 2×2 grid. Which is faster? Why not 10×10?

## 2. Design it in your own words

1. Which commands should need confirmation? Which shouldn't, and why?
2. What three things must a pending action remember?
3. Who may say "confirm"? Write down every place in the code that should check it.
4. Write the maths to turn a grid number (1–9) into the corners of the smaller box.
5. When should the grid stop shrinking?
6. Which window should get the click: the grid, Voice Desk, or something else?

**Turning it into a prompt.** Your prompt should mention:

- `CONFIRM_ACTIONS` in `desktop.py` (`close_window`, `close_tab`, `lock`, `shutdown`, `restart`), and `execute` refusing them unless `confirmed=True`,
- `pending_action = (command, target, deadline)` with a 45 s deadline, `confirm action` / `cancel action` from exact phrases only,
- a spoken warning to save work for shutdown/restart, and `shutdown.exe /s /t 0` without `/f`,
- `grid_cell(bounds, number)` in `desktop.py` and a unit test for it,
- `show grid`, `grid 1–9`, `hide grid` in `app.py`: a borderless, topmost, 35% transparent overlay with numbered boxes, the mouse moving to the centre, stopping below 9 pixels,
- `click` while the grid is shown clicks in the window that was active at "show grid".

## 3. Build it with your coding agent

| File | New or changed | What it does |
|---|---|---|
| `desktop.py` | Changed | `CONFIRM_ACTIONS`, `grid_cell`, lock/shutdown/restart, `confirmed` check |
| `app.py` | Changed | Staging and confirming in `handle_control`; `show_grid`, `draw_grid`, `hide_grid` |
| `test_desktop.py` | Changed | Tests for `grid_cell` and that confirm actions refuse without `confirmed=True` |
| `test_app_flow.py` | New | Tests that a pending action expires and that only the exact phrase confirms |

**Run it:** open Notepad. Say "Assistant, close window", then "Assistant, cancel action": Notepad stays. Say it again, then "Assistant, confirm action": Notepad closes (or asks to save). Then: "Assistant, show grid", "grid five", "grid two", "click".

**What you should see:** risky commands are only described until you confirm. The grid appears over everything, shrinks with each number, the pointer follows, and "click" clicks in the right spot.

> **Stuck?** Don't test shutdown or restart. Close window and cancel action test the same code. Compare with `handle_control` in the finished `app.py` and `grid_cell` in `desktop.py`.

## 4. Read and explain

1. In `handle_control`, find where `pending_action` is created. What does `time.monotonic() + 45` store, and where is it checked?
2. In the `confirm_action` branch, why is `self.pending_action = None` set *before* executing?
3. Name the two separate places that stop the AI from confirming a risky action.
4. In `grid_cell`, trace `number = 9` on a screen of `(0, 0, 1920, 1080)`. What box comes out?
5. Find the check `< 9` before shrinking the grid. What would happen without it?
6. Why does `click` use `self.grid_target` instead of the current target?

## 5. Tinker

Predict, test, then change it back.

1. Change the 45 seconds to 5. Say "close window", wait 10 seconds, then "confirm action".
2. Add `'minimize'` to `CONFIRM_ACTIONS`. Is that a good idea? Why or why not?
3. Change the grid's `alpha` from `0.35` to `0.9`. Then to `0.05`.
4. Count how many "grid N" steps it takes to reach the "<9 pixels" limit on your screen. Check with maths: width ÷ 3ⁿ.

## 6. Checkpoint ✓

- [ ] Close window/tab, lock, restart and shut down are only described until confirmed
- [ ] "Cancel action" and the 45 s deadline both drop the pending action
- [ ] The AI can never confirm anything
- [ ] The grid appears, shrinks with each number and the pointer follows
- [ ] "Click" clicks in the original app and hides the grid
- [ ] Tests for confirmation and `grid_cell` pass
- [ ] You can explain "human in the loop" and "divide and conquer"

**Next step:** time to go online: Google, YouTube and Spotify search, with privacy switches.

## Words to know

- **Human in the loop**: a person must approve before an automatic system acts.
- **Staging**: preparing an action without running it yet.
- **Deadline / timeout**: a time after which something expires.
- **Divide and conquer**: solving a problem by repeatedly splitting it into smaller parts.
- **Overlay**: a window drawn on top of everything else.
- **divmod**: Python's function that gives both the whole-number result and the remainder of a division.

<details>
<summary>Answer key (for teachers)</summary>

**Section 4**

1. The deadline: the current monotonic clock time plus 45 seconds. In the `confirm_action` branch: `if not pending or time.monotonic() > pending[2]` → "No valid pending action".
2. So the same pending action can't be confirmed twice (a repeated "confirm action" finds nothing), and it's cleared even if executing fails.
3. `validate_intent` in `core.py` refuses `confirm_action` (and `cancel_action`, `save_reminder`, `type`) as an AI answer. `Desktop.execute` raises "This action needs a pending confirmation" for `CONFIRM_ACTIONS` unless `confirmed=True`, which only `handle_control`'s confirm branch passes. (Also, `process_text` handles `confirm_action` only from `fast_command`.)
4. `divmod(8, 3) = (2, 2)` → row 2, col 2. x0 = 0 + 1920 × 2/3 = 1280, y0 = 1080 × 2/3 = 720, x1 = 1920, y1 = 1080 → `(1280, 720, 1920, 1080)`, the bottom-right box.
5. The boxes would keep shrinking to fractions of a pixel, with no visible change and numbers too small to draw. At that point more precision is pointless.
6. "Show grid" may be said while another app is active. By the time you say "click", focus or `last_target` may have changed (the grid overlay itself is a window). `grid_target` is the app that was active when the grid was opened.

**Section 5**

1. "No valid pending action. Repeat the original request." The deadline passed.
2. Mostly not: minimizing is easy to undo, so confirming it every time is just annoying. Confirmation is for actions that lose work or are hard to undo.
3. 0.9 hides the screen (you can't see what to choose); 0.05 makes the grid nearly invisible. 0.35 balances both.
4. On 1920 px: 640, 213, 71, 24, 8 → about 4–5 steps (the height of 1080 reaches < 9 after 5 steps: 360, 120, 40, 13, 4.4).
</details>
