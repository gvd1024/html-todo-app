# Brief: build R2-26 to R2-32 (list view: tags, filters, dates and shortcuts), cloud session

**For:** a Claude Code session in the cloud, working on a copy of `gvd1024/html-todo-app` while Geoff watches a movie.
**Written:** 2026-12-21 by the home Claude, with Geoff's decisions.
**Approved by Geoff:** yes. "once you are done with the spec, i would like you to work on this while we watch a movie. But can you do this in the cloud instead of my pc?" and "i would like you to work on implementing this".

## 0. Read first, in this order
1. `CLAUDE.md`: the working rules. Rules **10, 12, 13, 15** matter most here, plus the task-file contract and the CSS class-name rule in the code map.
2. `HANDOFF.md`: the current state. (`main` = build 2026-12-21b, data format 5, reminders live.)
3. `docs/specs/round-2-spec.md` → **"R2-26 to R2-34"** (the intro with the rules for all of them, then R2-26 … R2-32). **This is the design. Follow it.** R2-33 and R2-34 are parked: don't build them.
4. **The mockup:** `mockups/r2-26-tags/index.html` (live at https://gvd1024.github.io/html-todo-app/mockups/r2-26-tags/). Geoff approved its **look and behaviour**: sorting, the filter popup, the second line, the date popup, hold-and-slide and PC drag, the tag editor and folder picker, the number slide, and the day backgrounds. Reuse its logic where it fits (`tagCmp`, the date maths, the gesture state machine `G` with `HOLD_MS = 450`, `STEP = 26`, `DEAD = 6`, opening popups from the **click** event). It is **not** the app's layout: see section 3.
5. `app/index.html`: the app. Find the row renderer (`rowHtml` / the `.row` markup with `.pfx`, `.ttl`, `.act`; `renderToday`, `render`), the ↑ ↓ ● code (R2-14), `placeTask` / `moveFile`, `saveTask`, the drawer (`fillDrawer`, `#f-coll`, `closeDrawer`, `confirmDiscard`), `modal`, `slug` / `uniqueFile`, the demote/promote link code (`LINK_RE`, `linkedFile`, `linkTo`), `pickWhen` (R2-22's picker, for the calendar look), and the pull-to-refresh / long-press code.
6. `tests/run_tests.py`, `tests/fake_graph.py`, `tests/store_suite.js`: how testing works.

## 1. Hard rules (non-negotiable)
- **Work on a branch** (the one the environment gives you, or `r2-26-list-view`). **Never push to or merge into `main`.** `main` is the live app on Geoff's phone and PC. Geoff merges after he tests.
- **Never touch real data.** The cloud has none anyway. Tests use the demo store, OPFS and `fake_graph.py`.
- **Public repo:** no employer names or work paths; no personal data.
- **No data format change.** Tags stay in `collections:`. Don't rename the key; Geoff wants that at a later key change.
- **One code path (rule 13):** everything goes in the shared layers and works on all three stores. Test all three.
- **Geoff's rules for these items** (spec intro, quoted there):
    - **Don't change the task-title font size.**
    - **Keep the sideways swipe/scroll** that shows the rest of a long title.
    - **Only the checkbox checks a task off.** No other tap or gesture does.
    - Tap (phone) or click (PC) on the **date, tags or folder** opens that popup. **Date and tags** also do hold-and-slide on the phone and drag on the PC.
    - Popups apply with one tap. They have ✕ and Cancel (Done where several changes are made); tapping outside and Esc close them without changing anything.
- **CSS class names must be unique to the app.** Check new ones against `app/vendor/toastui-editor*.css`, e.g. `row-date`, `row-tags`, `row-folder`, `sheet-*`, not `date`, `tags`, `folder`, `sheet`, `chip`.
- **Commit only when the full suite passes:** `python tests/run_tests.py`. The sandbox's Chromium may crash in groups `localfolder`, `devicecopy`, `agentr1` and `r28p1`; that's known (CLAUDE.md, Testing). Note it, and rely on `.github/workflows/web-tests.yml` on GitHub for those groups.
- **Bump `BUILD`** (e.g. `2026-12-22a`; one letter up per new build you push).
- If something is truly blocked, **don't fake it**. Write it in the report and carry on with the rest.

## 2. What to build (details in the spec)
| Item | In short |
|---|---|
| **R2-29** (first: the row layout everything else sits in) | Every row: small coloured date (blue later / green today / red overdue / grey done; year if another year) next to a **vertical ⋮**; a calendar icon when there's no date. **Phone:** no ↑ ● ↓ in rows. **PC:** compact bold inline **↑ ● ↓**, ↑ = a day later. **Date popup** (tap/click; one tap applies; Undo toast): ↑ later · ● Today · ↓ earlier · −1 week · Tomorrow · +1 week · Next Mon · Weekend · +1 month · Pick a date… (calendar in the popup) · No date. **Hold-and-slide** on the phone (450 ms, flash, `navigator.vibrate(30)`, then 26 px per day, up = later, bubble, 8 ms buzz per step, the list doesn't scroll while holding) and **drag** on the PC (6 px dead zone, no hold). **Day backgrounds in the Today view only** (today `#0f2117`; other days alternate per date `#0a0d11` / `#171c23`). |
| **R2-28** | The second line: tag pills on the left; folder name on the right, under the date (Today view only). No `#` shown. Untagged rows in folder views have no second line; in the Today view they show a faint "＋ tag". **Details** toggle in the bar, remembered per device. |
| **R2-26** | "Collections" → **"Tags"** everywhere in the app (the key stays `collections`). Drop a typed leading `#`. **Manual / By tags** switch per view, remembered per device (Today defaults to By tags, folders to Manual). By-tags order = the mockup's `tagCmp` (sort each task's tags, compare item by item, numbers as numbers and before words, case ignored, untagged last, ties keep the current order). In By tags, dragging is off and a long-press says to switch to Manual. Subtasks sort among themselves under their parent. The editor's Tags box suggests tags in use. An ⓘ tip in the bar explains sort, filter, Details and the gestures (no permanent explanation line). |
| **R2-30** | Tap/click the tags → **tag editor popup** (chips toggle and save at once; New tag box; "Show only tasks with:"). Hold-and-slide / PC drag on the tags → **change the number tag** (first all-digits tag; up = smaller = higher in the day, minimum 1; a task without one starts just after the highest number among the tasks it sorts with; bubble says where it lands). Tap/click the folder → **folder picker** (Open \<folder\>; Move to … moves the family with the existing move code, with Undo). |
| **R2-27** | A **funnel icon** in the bar → **filter popup**: Tags (plus "untagged") and Folders (greyed in folder views), Clear all, Done. Any picked tag AND any picked folder. A parent shows if it or a subtask matches ("+N subtask hidden by the filter"). The icon shows a count, and a blue bar reads "Filter: … · N hidden ✕". Remembered per device. |
| **R2-32** | Editor ⋯ → **Rename file to match title** (shows old → new; S-11 slug rules, unique; hidden when it already matches). A real move through the shared move code (`If-Match`; OneDrive `PATCH` keeps history). **Update a demote link** (`[↗](old.md)` in another task's checklist line) after the rename, as a second write; if that fails, say so. Update the contract line in `CLAUDE.md` ("Renaming the title doesn't rename the file … unless Geoff uses Rename file to match title"), the guidance master and the R2-23 plan's §2. |
| **R2-31** | A click on the list area behind the open editor = ✕ (unsaved changes → Save / Discard / Keep editing). A drag or text selection that started inside the editor doesn't count, and nothing counts while a dialog or popup is open. Clicking another row closes the current task (asking if needed) and opens that one. |

**Also:**
- **The guidance master** `docs/task-folder-README.md` gets a short line: tags are plain words without `#`; number tags (`1`, `2`, `10`) order the day in By tags.
- `tools/check_tasks.py` warns on a tag that starts with `#`, and its copy check keeps passing against the updated master. (Geoff recopies the master into his folder after the merge. Don't touch any real folder.)
- In each built item's spec section, add an **"As built"** note: what differs from the spec and why. Add a change-history line.

## 3. Layout guidance (where the mockup and the app differ)
- The app's row is a flex row with a sticky left column (`.pfx`, the checkbox), a title cell that **scrolls sideways** (`.ttl`, `white-space: nowrap`), and a sticky right column (`.act`). Keep that structure:
    - the date and the vertical ⋮ go in the sticky right column
    - the PC arrows go just left of the date in that column
    - the second line's tags scroll with the title, and the folder sits in the sticky right column under the date (cut with "…" if long, full name in the popup)
- Title font: `calc(16px*var(--z))`, unchanged. The text-size setting (R1-4) must still scale everything.
- The row's existing long-press (move/place) must still work when the press starts anywhere except the date and tags. The date and tags controls stop that long-press from starting.
- **Phone vs PC:** use the app's existing phone/PC distinction (what it uses for the editor and the poll interval), not window width alone, so a narrow PC window still gets arrows and drag.
- **Open popups from the `click` event, not on `pointerup`.** On a phone the follow-up click otherwise lands on the new popup (the mockup hit this: it landed on the ✕). After a hold-and-slide, swallow the click that follows the lift-off.
- While holding, stop the list scrolling with a non-passive `touchmove` listener that calls `preventDefault()`. Check that pull-to-refresh doesn't fire during a slide.
- One popup component (bottom sheet on the phone, centred on the PC). Reuse `modal` if it fits; otherwise add a `sheet` helper with the same Esc / outside-click handling (`S.modalNoDismiss` etc.).

## 4. Tests (add a group `r226`, and keep every existing test green)
- **Sorting:** By tags order (`[1]` < `[1a, errands]` < `[2, bills]` < `[3, bills]` < `[10]` < `[errands]` < untagged), case-insensitive; Manual unchanged; the setting is remembered; drag disabled in By tags.
- **Filter:** tags, folders and both; the hidden count; a subtask brings its parent; Clear all and ✕; remembered after a reload; no file writes.
- **Second line and Details:** pills without `#`; the folder only in the Today view; Details hides and shows, and is remembered.
- **Dates:** colours (later, today, overdue, another year, done); every popup choice; the calendar; No date; Undo; only the `due:` line changes (byte check on a CRLF file with unknown keys).
- **Gestures:** simulate pointer events. Hold 450 ms then move up 2 × 26 px → +2 days. Down → earlier. Back to the start → no change. A tap opens the popup. The checkbox isn't affected. The list's `scrollTop` is unchanged during a slide. A PC mouse drag changes the date; a PC click opens the popup.
- **Number slide:** renumbers the first all-digits tag; adds one when missing (start value as specified); other tags untouched; only the `collections:` line changes.
- **Tag editor / folder picker:** toggle, new tag (with `#` dropped), Show only; Open folder; Move to (the family moves; on OneDrive the item id is kept); Undo.
- **R2-31:** outside click closes; unsaved → the three choices; another row switches; a selection ending outside doesn't close.
- **R2-32:** rename on all three stores (OneDrive keeps the item id); unique name on a clash; a demoted task's link updated, and Promote still works; never writes without `If-Match` (`fake_graph` violation check).
- **Long titles** still scroll sideways; title font size unchanged (compare computed `font-size` before and after).
- **Screenshots** for phone and PC: Today view with day bands, a folder view, the date popup, the tag editor, the folder picker, the filter popup, a hold-slide bubble, Details off.

## 5. Working method
Several rounds: **implement → full tests → look at the screenshots → review your own diff** (`/code-review`-style: bugs, rule 13, the CSS names, the rules in section 1) **→ fix**. Commit after each green round and push the branch, so Geoff can follow along. Keep commits readable.

## 6. Report: `docs/briefs/r2-26-report.md` (on the branch)
- A checklist of what's built, item by item, with anything that differs from the spec and why.
- Test results (counts; any sandbox crashes and whether GitHub's run passed).
- What couldn't be verified here (real phone touch and vibration, real OneDrive).
- **Geoff's test steps** for the phone and the PC, short and numbered. Test on `localhost:8000` from the branch, or a copy folder; **never his real folder until merged.** Include how to switch a phone to the branch build if needed.
- Open questions and decisions you had to make.
- Update `HANDOFF.md` (branch state) in the same commit.
