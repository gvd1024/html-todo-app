# Round 3 — build report (2026-12-26)

**Branch:** `claude/affectionate-meitner-9hays4` (the one this environment gave). Build **2026-12-26c**, `DATA_FORMAT` 6. Nothing is merged or released, and there is no pull request. The real task folder wasn't touched.

## Fixed after your first phone test: Done didn't save (build 2026-12-26c)
- **What you saw:** "Not marked done: the task file can't be edited safely", on a plain task.
- **Cause:** before every write, HTA Alarms reads the format number in `_todo.json`. The search it used works on a PC but never matches on Android, so every write was refused: Done, Dismiss and Snooze, on any phone. Your folder and your tasks were fine, and nothing was written to them.
- **Why my tests missed it:** they only ran on a PC. All shared tests now also run on an emulated Android phone in GitHub Actions. They fail there with the old code ([run](https://github.com/gvd1024/html-todo-app/actions/runs/51992807731)) and pass with the fix.
- **Dismiss and Snooze you tapped in 2026-12-26b** counted on the phone only. The tasks still have those reminders.

## What's built

| Item | State |
|---|---|
| R3-1 Reminder kinds, data format 6 | Built in HTA and the Kotlin `core`; both give the same bytes on the shared fixtures |
| R3-2 Repeats and Done | Built; subtask due dates move with the parent (option A) |
| R3-3 Reminder picker | Built |
| R3-4 Dates in the list | Built; every row of the table is a test, phone and PC |
| R3-5 Status button, one Done | Built; list, button and popup leave the same file |
| R3-6 HTA Alarms for Android | Built; works in format 5 and format 6 folders |
| R3-7 HTA Alarms for Windows | Built |
| R3-8 Renamed task folder | Built in HTA (OneDrive only, since only OneDrive has folder ids) and HTA Alarms for Android |
| R3-9 Folded editor fields | Built |
| R3-10 Small editor fixes | Built |
| R3-11 Stuck gestures | Built. **Reproduced first** in a failing test; the suspected cause was right |
| Samsung line text | Built |

## Test results

| Suite | This session | GitHub Actions |
|---|---|---|
| HTA (`tests/run_tests.py`) | 1456 passed, 0 failed (1021 before round 3) | 1456 passed, 0 failed, [web run](https://github.com/gvd1024/html-todo-app/actions/runs/51993338047) |
| Shared rules (`core`) | all pass | all pass on the PC and on an emulated Android 15 phone, [Android run](https://github.com/gvd1024/html-todo-app/actions/runs/51993338070) |
| Windows folder reader, writer and engine | all pass | all pass, [Windows run](https://github.com/gvd1024/html-todo-app/actions/runs/51993338068) |
| Android app | can't be built here | builds; signed with the usual key |
| Windows app | windows drawn and looked at | on a real Windows machine: a reminder popped up, closed when the task was finished elsewhere, and "Start with Windows" was set and removed |

**Bugs found and fixed on the way:**
- HTA's Done and Save rewrote a task's whole header: keys moved, comments and quotes were lost, and the result differed from HTA Alarms' Done. Now only the changed lines change, and Undo gives the exact old file back. The new four-day routine test found it.
- On the PC, unfolded fields could push the editor's ⋯ and Delete under the status bar, out of reach.

## Not built, or not verified
- **Only the shared rules ran on Android** (an emulator), against a stand-in for OneDrive. Not tried by me: a real write to OneDrive from the app, lock screen, volume buttons, the voice rounds, the permanent notification, and touch gestures in HTA.
- **To check, as the spec says: opening HTA on a task.** Android is asked for the installed app first, then the browser. On Windows the address goes to the default browser or the installed app. Neither could be tried on a real device.
- **Real OneDrive and Microsoft sign-in,** including a really renamed folder.
- **Windows:** hearing the voice (the test machine has no sound device), clicking the tray icon, sleep and wake, a real sign-in start, a synced OneDrive folder.
- `README.md` in the real task folder still needs the new text (your OK first).

## Choices the spec left open
The full list is marked **(choices)** in each section of `docs/specs/round-3-spec.md`. The ones you'll notice:
- **HTA Alarms never moves a folder to format 6; only HTA does.** In a format 5 folder it keeps today's rules: Dismiss takes the reminder out, and a repeating task's Dismiss and Snooze stay on that device. That's why it can go on your phone before the new HTA.
- **Voice rounds:** 3 minutes at 0, 10, 20, 30, 40 and 50 minutes.
- **The bell next to the title is gone;** the date carries it.
- **An undated row's date and quick-add's date** set a remind date.
- **Offline:** Dismiss and Snooze count on that device only, and it says so. Done says "Not marked done".
- **The Windows popup never takes the keyboard.** Its ✕ only hides it until the next round.
- **HTA's address is a setting** in both alarm apps, for the "finish it in HTA" case.

## Existing tests that changed
None was skipped or removed to get green. Where an old test contradicted round 3, it now checks the new rule:
- **Format:** this build's format is 6, and "newer format" is tested with 7 (was 5 and 6).
- **Dismiss** leaves the date (it removed the entry), also on repeating tasks (it left the file alone).
- **Repeating:** the tests of reminders moving with the due date became tests of relative reminders. A repeat without a due date now just checks off.
- **The 🔔 next to the title** became the 🔔 on the date, with its colors.
- **Quick-add in the Today view and an undated row** set a remind date, not a due date.
- **Status in the editor** is set with the button, not a dropdown.
- **Undo and "no date" messages** have the new wording.
- **Test pages unfold the editor's fields first** (R3-9).
- **"Delete all" color:** the mouse is moved away first, so the test doesn't read the hover color.

## Your test steps

### 1. Before anything else: the step 13 test
Your five steps with "Repeat test", on today's version. Do them before installing the new HTA Alarms.

### 2. Set up a copy
1. Copy `OneDrive\HTA-Data` to `OneDrive\HTA-Test` in File Explorer. Wait until it has synced.
2. **Never open `HTA-Data` with the new HTA yet.** It moves a folder to format 6, and the live HTA then opens it read-only.
3. On the phone, HTA Alarms → Settings → folder `HTA-Test`. Your real reminders don't ring on the phone while it's set to that.

### 3. HTA Alarms on the phone
1. [Android run](https://github.com/gvd1024/html-todo-app/actions/runs/51993338070) → Artifacts → `hta-alarms-2026-12-26c.apk`. Unzip it and install over the old app.
2. Let a reminder ring with the phone locked. A volume button mutes it; the popup stays.
3. Leave the popup. The notification brings it back.
4. **Done** on a simple task. Then once in airplane mode: "Not marked done", and the popup stays.
5. Leave one unanswered for over an hour: the voice returns every 10 minutes, then stops. The popup is still there.

### 4. The new HTA on the PC
1. In the repo folder:
   ```
   git fetch origin claude/affectionate-meitner-9hays4
   git switch claude/affectionate-meitner-9hays4
   python -m http.server 8000
   ```
2. Open `http://localhost:8000/app/`. Settings → OneDrive folder → `HTA-Test`. The header says 2026-12-26c.
3. On one task: a remind date without a time, one with a time, a silent one, and one 2 days before the due date. Change the due date: only the last one moves.
4. Click the status button: done, saved, closed. Undo. Hold it: Active.
5. **Daily routine:** a daily task with a subtask, both with a reminder "on the due date". Snooze, dismiss, Done, Undo, Done. Both are on tomorrow, with their times. Check that they ring tomorrow.
6. `HTA-Test` is at format 6 now. Dismiss something on the phone: the date stays on the task, and a silent reminder pops up without the voice.
7. Rename `HTA-Test` on onedrive.com. HTA and the phone app keep working. Rename it back.

### 5. HTA Alarms on the PC
1. [Windows run](https://github.com/gvd1024/html-todo-app/actions/runs/51993338068) → Artifacts → `hta-alarms-windows-2026-12-26c`. Unzip it to a folder that stays, and run `HTA Alarms.exe`. It's unsigned: *More info* → *Run anyway*.
2. Settings → folder `HTA-Test`, HTA's address `http://localhost:8000/app/`. Then **Test alarm in 1 min**.
3. Close HTA and let a reminder ring. Answer it on the phone: the PC popup closes after OneDrive has synced.
4. Done on a repeating task opens it in HTA and changes nothing by itself.
5. Tray icon → *Start with Windows*; sign out and in. Then let the PC sleep over a reminder: it rings on waking, marked "late".
6. In HTA: Settings → *Reminder popups in HTA* off, or you get two popups.

### 6. The new HTA on the phone (optional)
GitHub Pages only serves `main`. Connect the phone by USB with USB debugging on. On the PC open `chrome://inspect/#devices` → Port forwarding → `8000` → `localhost:8000`. On the phone open `http://localhost:8000/app/`. Hold checkboxes, drag rows and dates, and check that nothing freezes.

### Afterwards
- Phone: set HTA Alarms back to `HTA-Data`. The new version is safe with today's HTA.
- PC: `git switch main`.
- The release order is in `HANDOFF.md`. **Convert your repeating reminder right after the release:** under the new rules a fixed reminder goes at Done, so only "on the due date" reminders come back every time.

## Ideas, not built
- Port the repeat rules to Kotlin, so Done on a repeating task needs no trip to HTA (option B in R3-6).
- Sign the Windows app, so Windows doesn't warn.
