# Round 3 — build report (2026-12-26)

**Branch:** `claude/affectionate-meitner-9hays4`, build **2026-12-26a**, data format 6. Nothing is merged or released. The real task folder wasn't touched.

## What's built
All 11 items. Details and the choices Claude made (marked **(choices)**) are in each section of `docs/specs/round-3-spec.md`.

| Part | Items |
|---|---|
| HTA | R3-1 to R3-5, R3-8 to R3-11 |
| HTA Alarms for Android | R3-6, R3-8 |
| HTA Alarms for Windows (new) | R3-7 |

## Test results
| Suite | Result |
|---|---|
| HTA, all groups (`tests/run_tests.py`) | 1405 passed, 0 failed (1021 before round 3) |
| Shared rules (`core`) and Windows folder reader/writer | all pass, on Linux and on Windows |
| APK | builds in GitHub Actions; never run on a phone |
| Windows app | builds in GitHub Actions; there, on a real Windows machine, it popped up a reminder, closed it when the task was finished elsewhere, and set and removed "Start with Windows" |

## What couldn't be checked
- **Phone:** the new HTA Alarms has never run on one. Lock screen, volume buttons, the voice rounds, the permanent notification, opening HTA from Done.
- **HTA on a real touch screen:** holding the status button or checkbox, and R3-11 (reproduced and fixed in a simulated touch browser).
- **Real OneDrive and Microsoft sign-in:** the renamed folder (R3-8) was only tested against the fake OneDrive.
- **Windows:** hearing the voice (the test machine has no sound device; the voice program started and reached "speak"), clicking the tray icon, sleep and wake, a real sign-in start, a synced OneDrive folder.
- **Whether Android or Windows opens the installed HTA** from a link, or a browser tab instead.

## Two warnings before you start
1. **Use a copy of the task folder.** A date-only, silent or relative reminder, or the first Dismiss that leaves a date, moves a folder to data format 6. The live HTA then opens that folder read-only.
2. **The new APK replaces the HTA Alarms on your phone and keeps its folder setting.** Change its folder to the copy *before* installing. While testing, your real reminders don't ring on the phone.

## Set up
1. In File Explorer, copy `OneDrive\HTA-Data` to `OneDrive\HTA-Test`. Wait until OneDrive has synced it.
2. On the phone, in today's HTA Alarms: Settings → OneDrive folder → `HTA-Test` → save.
3. **APK:** GitHub → Actions → *HTA Alarms (Android)* → [run 51875204062](https://github.com/gvd1024/html-todo-app/actions/runs/51875204062) → Artifacts → `hta-alarms-2026-12-26a.apk`. It downloads as a zip; the APK is inside. Open it on the phone and install over the old one.
4. **Windows app:** Actions → *HTA Alarms (Windows)* → [run 51876136423](https://github.com/gvd1024/html-todo-app/actions/runs/51876136423) → Artifacts → `hta-alarms-windows-2026-12-26a`. Unzip to a folder that stays, e.g. `C:\Apps`, and run `HTA Alarms\HTA Alarms.exe`. It's unsigned, so Windows warns: *More info* → *Run anyway*.
5. **HTA on the PC:** in `C:\dev\github.com\gvd1024\html-todo-app`:
   ```
   git fetch origin claude/affectionate-meitner-9hays4
   git switch claude/affectionate-meitner-9hays4
   python -m http.server 8000
   ```
   Open `http://localhost:8000/app/`, check that the header says 2026-12-26a, then Settings → OneDrive folder → `HTA-Test`.
6. **HTA on the phone** (optional): GitHub Pages only serves `main`, so the branch isn't online. Connect the phone by USB with USB debugging on; on the PC open `chrome://inspect/#devices` → Port forwarding → `8000` → `localhost:8000`; on the phone open `http://localhost:8000/app/` in Chrome.

## Tests on the PC (HTA)
1. **Reminders:** open a task → unfold the fields → add a remind date with no time, one with a time, a silent one, and one "2 days before" the due date. Save, reopen: all four are there.
2. **Due date moves the relative one:** change the due date. Only the "2 days before" reminder moves.
3. **List:** a task with both dates shows one main date (the PC shows both). Tap the date and change either.
4. **Done:** click the status button in the editor: done, saved, closed. Undo. Hold it: Active.
5. **Repeating task with a dated subtask:** Done moves both due dates by the same number of days.
6. **Folder renamed:** rename `HTA-Test` to `HTA-Test2` on onedrive.com. HTA keeps working and says it was renamed. Check HTA Alarms on the phone too. Then rename it back.
7. **Editor:** fields start folded with a summary; the notes text is larger; pressing the bullet button twice turns the line back into plain text.

## Tests on the PC (HTA Alarms for Windows)
1. Settings → Choose… → `HTA-Test` → Save. The window lists the upcoming reminders.
2. **Test alarm in 1 min:** the popup comes up on top and speaks. Mute stops the voice; the popup stays.
3. In HTA, set a reminder three minutes ahead, then close HTA. It rings anyway. Dismiss, then open HTA: the date is still on the task.
4. **Unanswered:** leave one alone. It speaks for 3 minutes, and again every 10 minutes for up to an hour.
5. **Answered elsewhere:** leave a popup open, answer it on the phone. It closes after OneDrive has synced.
6. **Done:** on a simple task the file is done. For a repeating task, first set HTA's address in Settings to `http://localhost:8000/app/`; Done then opens the task in HTA and changes nothing by itself.
7. Tray icon → *Start with Windows*, sign out and in: it runs, without a window. Let the PC sleep over a reminder: it rings on waking, marked "late".
8. In HTA: Settings → *Reminder popups in HTA* off, so you don't get two popups.

## Tests on the phone (HTA Alarms)
1. Open the app: folder `HTA-Test`, a fresh check, upcoming reminders listed.
2. **Locked phone:** a reminder shows over the lock screen and speaks. A volume button mutes it; the popup stays.
3. **In use:** the same while you're in another app. Leave the popup: the notification brings it back.
4. **Silent reminder:** popup, no voice.
5. **Unanswered for over an hour:** the voice comes back every 10 minutes, then stays quiet. The popup is still there.
6. **Done** on a simple task: done in HTA too. In airplane mode: "Not marked done", and the popup stays.
7. **Done on a repeating task:** set HTA's address in Settings to `http://localhost:8000/app/` with the USB setup from step 6. Without it the link opens the *live* HTA, which doesn't know these links yet.
8. **Lists on the phone's HTA:** hold a checkbox for Active; drag rows around and check that nothing freezes.

## After testing
- **Go back to normal:** set the phone's folder to `HTA-Data` only when you're ready to release, because the first Dismiss there raises the real folder to format 6. To postpone the release, reinstall the old APK (uninstall the new one first).
- **Release order** (only on your go-ahead) is in `HANDOFF.md`: step 13 test, APK, merge the same evening, convert the one repeating reminder.
- On the PC, `git switch main` returns to the live version.
