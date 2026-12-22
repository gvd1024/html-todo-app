# Report: R2-26 to R2-32 built (list view: tags, filters, dates and shortcuts), plus R2-35 to R2-38

**Branch:** `r2-26-list-view` (not merged; `main` is untouched). **Build:** `2026-12-22b` (2026-12-22a, then the follow-ups in §0). **Data format:** unchanged (5); tags stay in `collections:`.
**Brief:** `docs/briefs/r2-26-build.md`. **Spec:** `docs/specs/round-2-spec.md`, each item now has an "As built" note.
**Where it ran:** a Claude Code worktree on the home PC (not the cloud), unattended. It never opened any real task folder: every test uses the demo store, the browser's private file system (OPFS) or `tests/fake_graph.py`.

## 00. Released: build 2026-12-22c (2026-12-22)
Three last changes, then merged to `main` at Geoff's request: Details off also hides the "Add subtask…" line; the number slide's first step gives the next number (it skipped one: below a 1 it went straight to 3); the Details button shows its state by its blue background instead of a check mark. 1021 checks pass.

## 0. Update: build 2026-12-22b (after Geoff's PC test, 2026-12-21)
Geoff tested 2026-12-22a on the PC ("everything else looks perfect on the PC") and asked for the follow-ups below. All are in the spec (R2-35 to R2-38 plus the follow-up notes) and built on the same branch:
- **PC arrows** ↑ ● ↓ in folder views too.
- **Phone tap areas:** the date, the tags (and "＋ tag") and the folder name are each at least 34 × 32 px; a row with its second line is at most 64 px × text size.
- **"＋ tag" in folder views** on untagged tasks (the second line shows on every row while Details is on).
- **R2-35:** swipe the Undo bar or a message sideways to dismiss it; the change stays. The bar takes every touch, so nothing under it moves. A message that appears with the Undo bar shows above it.
- **R2-36:** dragging a task moves the task itself through the list, and the rows slide out of the way, so it always sits where and how it will land. Drag right = subtask of the task above, drag left = out a level.
- **R2-37:** folder views sort **Manual · Date · Tags** (Date: earliest first, no date last; dragging off).
- **R2-38:** drag to reorder the **Today section** (Manual). The order is saved in `_todo.json` as `"today": {"date", "order"}`: one write, every device, fresh each day; tasks that become due later go at the bottom.
- Answers recorded: sort per folder; ⋯ → Change due date… keeps the new popup; no Undo in the tag popup; ⋯ → Move to folder… stays as it is.

**Tests:** 1019 passed, 0 failed (full suite on the home PC; 979 before). New group `r235` (40 checks); the Phase 5 drag checks were rewritten for drag right / left.

**Test steps for 2026-12-22b:**
1. Reload `http://localhost:8000/app/` (PC) or `http://<PC's IP>:8000/app/` (phone), check the header (PC) or Settings (phone) says **2026-12-22b**, and use **Demo data**.
2. Folder view, Manual: drag a task down; the rows move aside and the task sits where it will land. Drag right under a task: it indents ("Subtask of …"). Let go; Undo.
3. Swipe the Undo bar left or right: it goes and the change stays. Swiping on it never moves the list.
4. Sort **Date** in a folder; then another folder still on its own choice.
5. Today view, Manual: drag a task in the Today section. Reload (demo data resets, so on the PC try a copy folder) or look on the other device.
6. Phone: tap the date, the tags and the folder name; they should be easy to hit.

## 1. What's built

| Item | Built | Differs from the spec (and why) |
|---|---|---|
| **R2-29** dates on rows | ✅ Small coloured date (`M/D`, `/YY` in another year; blue later, green today, red overdue, grey done/archived) next to a vertical ⋮; a calendar icon without a date; ⚠ for a due that isn't a real date. Date popup (↑ ● ↓, −1 week, Tomorrow, +1 week, Next Mon, Weekend, +1 month, Pick a date… with a month calendar, No date; each shows its date; Undo). Hold-and-slide on the phone (450 ms, flash, 30 ms buzz, 26 px per day, 8 ms buzz per step, bubble, no scrolling, no pull to refresh). PC drag (6 px dead zone; a plain click opens the popup). Day backgrounds in the Today view only. | **PC arrows only in the Today view**, as in the approved mockup (the spec text says every view). **⋯ → Change due date…** now opens the same popup (the old dialog is gone). On the phone the date is a 34 × 32 px target (× text size), smaller than the old 44 px buttons, as in the mockup. |
| **R2-28** second line + Details | ✅ Tag pills on the left (scroll sideways with the title), folder under the date in the Today view (cut with … when long), "＋ tag" on untagged Today rows, none on untagged rows in folder views. Details toggle, per device. | None. |
| **R2-26** tags sort | ✅ "Collections" → "Tags" in the app. Manual / By tags switch in a new bar; `tagCmpL` as specified (numbers first, case ignored, untagged last, ties keep the Manual order); subtasks sort among themselves. Today defaults to By tags, folders to Manual. In By tags, a long-press says "switch to Manual to drag". Tags box suggestions (with counts) while typing; a typed `#` is dropped. ⓘ tip. | **The sort is remembered per folder** (`todo.sort|folder:<name>`), plus one for Today. The spec said "per view"; I read each folder as a view. Easy to change to one shared setting for all folders. |
| **R2-30** tag editor, number slide, folder picker | ✅ Tag editor (chips save at once, New tag, Show only tasks with). Number slide on the tags (first all-digits tag; up = smaller; minimum 1; no number → starts after the highest among its peers; bubble says where it lands; Undo). Folder picker (Open \<folder\>; Move to moves the family, Undo; a subtask asks first). | Undo for the folder move only from the picker (⋯ → Move to folder… keeps its toast, since it wasn't named). |
| **R2-27** filter | ✅ Funnel button with a count, popup with Tags (+ untagged) and Folders (greyed in folder views), Clear all, Done; any tag AND any folder; a matching subtask brings its parent (opened) with "+N subtask hidden by the filter"; blue bar "Filter: … · N hidden ✕"; per device. | None. |
| **R2-32** rename file | ✅ Editor ⋯ (new button in the bottom row) → Rename file to match title… (old → new; hidden when it matches). A real move (`If-Match`; OneDrive keeps the item). Demote links (`[↗](old.md)`) in the same folder are rewritten line-level as a second write; a failure is reported. | Promote's fallback also finds the archived task by `demoted_into` + title (for a link that couldn't be updated). |
| **R2-31** click outside the editor | ✅ A click on the list area acts like ✕ (Save / Discard / Keep editing when unsaved). Not counted: a press that started in the editor, any dialog/popup/picker open, a row's own controls. A title switches tasks. | The header and quick-add aren't "the list area". |
| **Also** | ✅ List-view date and tag changes write **only that line** (`fmSetKey`, like R2-22's `remindPatch`: key order, quoting, comments, unknown keys, CRLF, BOM kept), queued per task. Guidance master: tags line + rename line. `check_tasks.py` warns on a `#` tag. CLAUDE.md contract (rename, tags) and code map. R2-23 plan §2. | |

## 2. Tests
- **Full suite: 979 passed, 0 failed** (`python tests/run_tests.py`, all groups, on this PC's Chromium). Before the build: 867.
- **New group `r226`: 112 checks**, on all three stores (demo, OPFS local folder, fake OneDrive): sort order and memory, filter (tags, folders, both, subtask brings parent, hidden count, Clear all, ✕, reload), second line and Details, date colours, every popup choice, calendar, No date, Undo, the CRLF/unknown-key byte check, real touch gestures through Chrome's touch input (hold + slide up/down, back to start, tap, scroll before the hold, scrollTop unchanged, no pull to refresh), number slide (renumber, start value, only `collections:`), tag editor, folder picker with Undo (OneDrive item ids kept), R2-31, R2-32 (all stores, clash, demote link, Promote, OneDrive PATCH keeps the item), title font size, sideways scroll, no write without `If-Match`.
- **Changed existing checks** (the old controls are gone by design): the Today group's phone arrow checks now use the date popup (the ↑ ↑ ↓ ↑ "taps add up" check moved to `r226` on the PC); R2-13's "No date" uses the popup; T1-10's tap-area check now measures the date and ⋮.
- **No Chromium crashes here** (the known sandbox crashes in `localfolder`, `devicecopy`, `agentr1`, `r28p1` are a cloud thing; this ran locally).
- **GitHub Actions** (`web-tests.yml`) runs on each push of the branch. Round 1 failed 2 layout checks there and round 2 one timing check (see 2b); **the final code push (commit `a2f55c8`) passed there too: 979 passed, 0 failed.**
- **Screenshots:** `tests/screenshots/60`–`74` (phone and PC: Today with day bands, a folder sorted By tags, Details off, the date popup, the hold-slide bubble, the tag editor, the folder picker, the filter popup).

## 2b. Review rounds (fixed before the final push)
- **Code review:** a tag containing `,` `[` `]` `{` `}` (typed in the tag editor, or an old block-list item like `- a, b`) could break the `collections:` line or split one tag into two when the list view rewrote it. Such items are now quoted inside the list; the tag editor's New tag box splits on commas, like the editor's Tags box. Tests added.
- **GitHub's run of round 1 failed 2 checks** that passed here: on a 360 px phone at 175 % the new bar was 6–14 px too wide (Linux fonts are wider), which made Chrome lay the whole page out wider (the editor toolbar ran off screen; a Recently-deleted button got covered). The bar is now a little tighter and scrolls sideways instead of widening the page; the ⓘ tip moved out of it. A check for the page width at 360 px / 175 % was added.
- **GitHub's run of round 2 failed 1 check** in the R2-22 group (not touched by this build): two Snooze checks computed the expected time a moment *after* the click, so a minute rolling over in between failed them. They now accept the time from just before or just after the click.

## 3. Not verified here
- **Real phone touch and vibration**: Chrome's emulated touch passes, but Android's real long-press behaviour (vibration, no text selection, no context menu, the list not scrolling while you slide) needs your thumb.
- **Real OneDrive**: tested only against the fake Graph.
- **Desktop-site mode on the phone** (R1-15 page zoom): the bubble's position math follows the existing popover code but wasn't tried on a device.

## 4. Geoff's test steps
Test the branch build, **never your real folder until it's merged**. Use the demo data, or a copy of your folder (e.g. `HTML-ToDo-App-Test`).

**PC (localhost):**
1. In a terminal: `cd C:\dev\github.com\gvd1024\html-todo-app`, `git fetch`, `git switch r2-26-list-view`, then `python -m http.server 8000`.
2. Open `http://localhost:8000/app/`. The header shows build **2026-12-22a**. ⋯ → Settings → **Demo data** (or a copy folder) → Apply.
3. Today view: dates on every row, ↑ ● ↓ next to them, folder names under the dates, green rows for today and alternating backgrounds for other days.
4. Click a date: try ↑, Tomorrow, Pick a date…, No date; use Undo. Drag a date up/down; a plain click still opens the popup.
5. Click a task's tags (or "＋ tag"): add a tag, add `#test` (saved as `test`), Show only. Clear the blue filter bar with ✕.
6. Drag a task's tags up/down: its number changes; with **By tags** on, the day reorders.
7. Click a folder name in the Today view: Open it; Move to another folder, then Undo.
8. Filter button: pick tags and folders; check the count and the blue bar; Clear all.
9. A folder view: Manual / By tags; Details off and on; long-press (mouse hold) a row in By tags → "switch to Manual".
10. Open a task, click the list beside the editor: it closes. Change something, click the list: Save / Discard / Keep editing.
11. In the editor: change a title, Save, ⋯ (bottom row) → Rename file to match title. Try it on a demoted (archived) task, then Promote it from its parent.

**Phone:**
1. The branch isn't on GitHub Pages (that serves `main`). Easiest: test on the PC first; for the phone, either merge after the PC test, or open the PC's server from the phone (`http://<PC's IP>:8000/app/`, needs that address as an Azure redirect URI for OneDrive, so use **Demo data**).
2. Tap a date → the popup; tap ↑ → saved, Undo works.
3. Hold a date until it flashes and buzzes, slide up (later) and down (earlier); the list must not scroll; let go to save. Back to the start = "No change".
4. Hold the tags and slide: the number changes; the bubble says where it lands.
5. Long titles still scroll sideways; the checkbox is the only thing that checks a task off.
6. Pull to refresh still works when you pull from a title (not while sliding a date).

## 5. Open questions and decisions I made
1. **Sort memory per folder or one for all folders?** Built per folder. One line to change.
2. **PC arrows in folder views too?** Built Today-only, as in the mockup.
3. **⋯ → Change due date…** now opens the new popup. OK?
4. **Phone tap target**: the date is 34 × 32 px (× text size) and the folder link 20 px tall, as in the mockup (the old buttons were 44 px). Fine on your phone?
5. **The tag editor has no Undo** (tap again to undo); the number slide and folder move do.
6. **Pre-existing:** the R2-26 to R2-34 section of `round-2-spec.md` has CR CR LF line endings (from the spec commit). I kept them, so the diff only shows real changes.
7. Reminder kept from the spec: rename `collections` → `tags` at the next frontmatter key change.
