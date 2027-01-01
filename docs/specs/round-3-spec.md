# HTML-ToDo-App — Round 3 Spec

| Field | Value |
|---|---|
| **App** | HTML-ToDo-App (`app/index.html`), HTA Alarms (`android/`), HTA Alarms for Windows (new) |
| **Baseline** | v0.2.0-dev, build 2026-12-22c, data format 5 |
| **Theme** | Due date = deadline, remind date = when to start; finishing a task in one tap, everywhere; reminders on the PC |
| **Spec status** | **Released 2026-12-27:** R3-1 to R3-11 are on `main` (build 2026-12-26c, data format 6). Further work on R3-7, HTA Alarms for Windows, is parked at low priority |
| **Last updated** | 2027-01-01 |

## Ground rules
Same as rounds 1 and 2:
- No code until Geoff approves; only named items get built.
- Statuses: `Open → Discussing → Decided → Approved for build → Built → Verified`.
- Decisions are logged at the bottom.
- Lines marked **(default)** are details Claude filled in. Geoff hasn't discussed them; they stand unless he objects.

## Summary

| # | Item | Status | In short |
|---|---|---|---|
| R3-1 | Reminder model and data format 6 | **Built** (released) | Date-only, spoken, silent; fixed or relative to the due date; any number |
| R3-2 | Repeats, Done and reminders | **Built** (released) | Repeat needs a due date; Done clears reminders; relative ones are rebuilt |
| R3-3 | Setting reminders in the editor | **Built** (released) | One picker: date, optional time, spoken/silent, or days before/after due |
| R3-4 | Dates in the list and Today view | **Built** (released) | One main date per task; old remind dates tidied up; one row per task |
| R3-5 | Status button, and one Done everywhere | **Built** (released) | Tap = done, save, close; hold = Active; same in the list |
| R3-6 | HTA Alarms (Android) | **Built** (released) | Done, Mute, silent popups, popup waits until answered |
| R3-7 | HTA Alarms for Windows | **Built** (released) | New app on the same Kotlin `core`; starts at sign-in |
| R3-8 | Survive a renamed task folder (R2-39, option A) | **Built** (released) | Remember the folder by its id, in HTA and HTA Alarms |
| R3-9 | Collapsible fields in the editor | **Built** (released) | Collapsed by default, with a one-line summary |
| R3-10 | Small editor fixes | **Built** (released) | Larger notes font, checkbox alignment, toolbar toggles off |
| R3-11 | Bug: gestures stop working until a restart | **Built** (released) | Reproduce, self-reset, log |

---

## R3-1 — Reminder model and data format 6
**Asked (Geoff, 2026-12-25):** "The Due date should now be a real date the task is due (not when I should start on it). The reminder date should now be used for reminders to start a task (remind date completely independent of the due date, and allow either without the other). I want a silent reminder option for reminders that have a time." And: "I should be able to choose no time (just a date)." And: "there should be a remind option of due date minus (x) where x is the number of days before or after the due date."

**Problem:** format 5 knows one kind of reminder, a date and time that is spoken. Dismiss deletes it, so a remind date can't also be the date a task shows in the list.

### The model
- **Due date:** a real deadline only. **Remind date:** when to start. Independent; a task can have either, both or neither. The word in the app is "remind date" (Geoff: "don't call this a planned date").
- **Any number of reminders, in any mix** of these kinds:

| | Date only | Date + time, spoken (default) | Date + time, silent |
|---|---|---|---|
| Shows in the list and editor | yes | yes | yes |
| Popup (HTA, HTA Alarms on phone and PC) | never | yes | yes |
| Voice (HTA Alarms on phone and PC) | no | yes | no |

- **Silent** behaves exactly like spoken, screen wake included, without the voice.
- Each reminder is either **fixed** (a set date) or **relative** ("x days before/after the due date"). Relative ones exist only on a task with a real due date.
- **A relative reminder remembers its rule** (days, time). Dismiss and Snooze change only this occurrence. Whenever the due date changes, it is rebuilt from the rule, time included.
- **Fixed reminders never move by themselves.**
- **A rebuilt reminder that lands in the past** becomes date-only for this occurrence, so there's no surprise "late" alarm.
- **Removing the due date** turns relative reminders into fixed ones at their current dates.

### Answers to a popup
| Answer | Fixed reminder | Relative reminder |
|---|---|---|
| **Dismiss** | Becomes date-only. If the task has another reminder that same day, it's simply removed | Becomes date-only for this occurrence; the rule stays |
| **Snooze / Reschedule** | Moves to the new time; same kind | Moves for this occurrence only; the rule stays |
| **Done** | See R3-2 | See R3-2 |

"Snooze 10 min" and "1 hour" count from now, as today. Two reminders of one task at the same minute give one popup line, and the answer applies to both **(default)**.

These answers are now written to the file for repeating tasks too. The format-5 exception ("Dismiss/Snooze stay on the device") goes away, because the rule keeps the schedule alive.

### In the file
```yaml
due: 2026-12-31
remind: [2026-12-27, 2026-12-28 17:00 silent, 2026-12-29 12:00 due-2@12:00]
```
Grammar of one entry: `YYYY-MM-DD[ HH:MM][ silent][ due(+|-)N[@HH:MM]]`

- The first part is always the **actual** date and time of this occurrence. The alarm apps read only that and never calculate anything.
- `due-2@12:00` is the rule: 2 days before the due date, at 12:00. `due+0` = on the due date. No `@` = a date-only rule.
- After Dismiss: `2026-12-29 due-2@12:00`. After Snooze: `2026-12-29 12:10 due-2@12:00`.
- `silent` stays on a dismissed relative entry (it belongs to the rule too) and is dropped when a fixed entry becomes date-only.
- One entry is a plain string, several are a sorted flow list, none = no key, as in format 5. `remind_text` is unchanged and shared by all of a task's reminders.
- An entry that doesn't match the grammar is flagged ⚠, kept untouched and never rings.

**Options considered for silent + relative:**
- **A. Words inside each entry (chosen).** *Pros:* everything about a reminder is in one place, readable, still one key, plain Graph edits. *Cons:* a small grammar in JavaScript, Kotlin and Python.
- **B. Store only the rule and compute the date when reading.** *Pros:* can't go stale. *Cons:* every reader needs due-date math, and there's nowhere to record a Dismiss or Snooze.
- **C. Separate keys (`remind_silent`, `remind_due`).** *Pros:* simple values. *Cons:* three lists to keep in step; a line-level edit becomes a multi-line one.

### Data format 6
- **Why a bump:** a format-5 build that changes a due date wouldn't rebuild relative reminders, and its Dismiss deletes entries.
- `_todo.json` moves to 6 when the first entry that isn't a plain `YYYY-MM-DD HH:MM` is written (so also at the first Dismiss that leaves a date-only entry), before the task itself is written. Format-5 builds then open the folder read-only.
- **HTA Alarms must be updated first.** Today's version ignores every entry that isn't a plain date and time, so silent and relative reminders **would not ring at all** on the phone until the new APK is installed. See "Build order".

**Acceptance:**
- The shared fixtures (`tests/fixtures/frontmatter/`) cover every kind, Dismiss, Snooze, rebuild, CRLF/BOM, comments and invalid entries. JavaScript and Kotlin produce byte-identical files.
- Changing the due date by every route (editor, date popup, swipe, PC arrows, repeat roll, Undo) rebuilds relative reminders in the same single write.
- A format-5 folder isn't bumped by saving a task with only plain reminders.

**Built (2026-12-26, branch).** Pure functions `rmParse`, `rmFormat`, `remindAnswer`, `remindMoveDate`, `remindDue`, `remindDone`, `remindCount`, `remindTidy`, `donePatch` in HTA; `Remind` and `Frontmatter` in Kotlin `core`. Eight new fixture files (24 in all) with answers, rebuilds and Done; both sides give the same bytes.

Details filled in while building **(choices)**:
- N in a rule is 1 to 3 digits (0 to 999 days). `due-0` is read as `due+0`.
- `silent` on a date without a time and without a rule fits the grammar and means nothing.
- "Lands in the past" includes this very minute.
- If a folder at format 5 holds an unreadable entry (⚠), saving that task doesn't move the folder to 6; only a readable new kind does.
- In the editor, the Remind list follows the Due field while you type. Setting the old date back brings the old values back untouched.
- **Only HTA raises `_todo.json` to 6.** HTA Alarms never does; in a format 5 folder it follows the format 5 rules (R3-6), since Geoff installs it before the new HTA is released (his brief, 2026-12-26).
- **Every save in HTA now changes only the lines whose value changed** (`taskText`). Before, Done and Save rewrote the whole header: keys were reordered, comments and quotes lost, and the file differed from the one HTA Alarms' Done leaves. The result is read back and compared; if it doesn't match, the file is written the old way. Undo gives the exact previous file back.

---

## R3-2 — Repeats, Done and reminders
**Asked (Geoff, 2026-12-25):** "i think the repeating tasks should be only applicable to tasks with due dates. I think there should be no correlation between task reminders and tasks repeating status." And: "Done removes all reminders and marks the task as done."

**Rules:**
- **Repeat needs a due date.** Without one, the repeat options are greyed out with "needs a due date". Removing the due date from a repeating task keeps the `repeat:` text, inactive, until a due date is back. (Today the app fills in today's date in one case, R2-13; that goes away.)
- **The link is reminder ↔ due date, never reminder ↔ repeat.**
- **What Done does to reminders:**

| Task | Fixed | Relative |
|---|---|---|
| One-off | removed | removed |
| Repeating, Recycle | removed | rebuilt for the new due date |
| Repeating, Copy ("keep copies") | removed, not copied | the copy gets them, rebuilt; the completed original keeps none |

- **Undo** brings everything back. Unchecking a done task later doesn't.
- `remind_text` stays in the file when the reminders go **(default)**.
- On a repeating task, new reminders **default to relative** ("on the due date"), since a fixed one rings only once.

**Existing data:** format-5 reminders on repeating tasks are fixed under the new rules, so the next check-off would remove them. Geoff has one such task (checked 2026-12-25). Claude converts it by hand to a relative reminder, separately from the build, **right after release and before its next check-off**, showing the change first. Re-scan the folder for others at that moment.

**Subtasks of a repeating task — decided: A (Geoff, 2026-12-25).** When the parent rolls forward, each subtask's own due date moves by the same number of days as the parent's. Its relative reminders are rebuilt from that new date; its fixed ones are removed. This holds for Recycle and for the subtask copies in Copy mode; Undo restores it all.

Background: today, when the parent rolls forward, subtasks' reminders move with it, but subtasks' own due dates don't. Under the new rules their reminders would just be removed or left behind.
- **A.** Subtasks' own due dates move by the same number of days as the parent, their relative reminders follow, and fixed ones are removed. *Pros:* a weekly routine with dated steps works. *Cons:* changes how subtask due dates behave today.
- **B.** Leave subtask due dates alone; remove their fixed reminders. *Pros:* smallest change. *Cons:* dated subtasks go stale after one round, as they do today.

**Acceptance:** each table cell tested, with Undo; subtasks with and without their own due date, in Recycle and Copy; the daily-routine test: a relative reminder dismissed on day 1 rings again on day 2.

**Built (2026-12-26, branch).** `toggleDone`, `recycleTask`, `copyTask`, `rollDates`. Unreadable entries (⚠) survive Done; only a person removes them.

---

## R3-3 — Setting reminders in the editor
**Asked (Geoff, 2026-12-25):** "i want some way to choose silent reminder or spoken reminder (toggle). default to spoken. I should be able to choose no time (just a date)."

**Design:** one "+ Reminder" button opens the existing picker (12-hour, R2-22), extended:
- **On:** "a date" or "relative to the due date" with days before/after. Relative is greyed out without a due date.
- **Time:** optional, with a clear "No time".
- **Sound:** a Spoken / Silent toggle, shown only with a time.
- Each reminder in the list shows its kind in words, e.g. "Tue, Dec 29, 12:00 PM · 2 days before due · silent". Tap to change, ✕ to remove.
- Quick picks stay.

**Acceptance:** every combination can be set, changed and removed by touch, mouse and keyboard; Cancel changes nothing; an untouched value is written back byte for byte.

**Built (2026-12-26, branch).** `pickReminder` (the editor) and `pickWhen` (the popup's Reschedule) share one picker, `rpkOpen`.

Details filled in while building **(choices)**:
- The date step has "On a date / Relative to due" on top and three ways on: Cancel, **No time**, **Set a time**. "No time" is also on the time step.
- Relative: a number with − and +, and Before / On the due date / After. Typing a number means "before" unless After is on.
- The quick pick "On the due date 9:00 AM" makes a relative reminder on every task; the other quick picks make fixed ones.
- OK without changing anything keeps the value as it is, also for a snoozed one.
- A relative reminder whose time differs from its rule (dismissed, snoozed) says both: "Tue, Dec 29, 12:10 PM · 2 days before due at 12:00 PM".

---

## R3-4 — Dates in the list and Today view
**Asked (List view feedback, 2026-12-23):** "One date per row." **(Geoff, 2026-12-25):** "if there are multiple remind dates in the past and/or today, the app should automatically delete all but the most recent remind date (today or earlier). Leave any remind dates for the current day or the future." And: "you need to make absolutely sure a task only ever shows once in any list."

### Which remind date counts
- If any remind date is today or earlier: the latest of those. Otherwise: the earliest future one. Today counts all day, even after its time has passed.

### The main date
Each task has **one main date**, computed by one pure function:
1. If the due date is **today or past** → the due date.
2. Otherwise → whichever comes first, remind or due. On a tie → the due date **(default)**.

The main date decides what the phone shows, the Date sort, the Today view section and the day background, **on both phone and PC**.

### What a row shows
- **Phone:** the main date. **PC:** both dates, when there are two.
- **Icons:** 🔔 bell = remind, 📅 calendar = due. Drawn as small SVGs like today's calendar icon **(default)**.
- **Colors:** as now. Green = today, red = past, blue = future.
- **Due today:** a **red !** in front of the calendar icon; the date stays green. Phone and PC.

| Remind | Due | Phone shows (today = Dec 25) | Today view section |
|---|---|---|---|
| Dec 20, Dec 23 | – | 🔔 Dec 23 red | Overdue |
| Dec 23, Dec 28 | – | 🔔 Dec 23 red | Overdue |
| Dec 23, today, Dec 28 | – | 🔔 Dec 25 green | Today |
| Dec 28, Jan 2 | – | 🔔 Dec 28 blue | Upcoming |
| Dec 28 | Jan 5 | 🔔 Dec 28 blue | Upcoming |
| Dec 28 | Dec 26 | 📅 Dec 26 blue | Upcoming |
| Dec 23 or Dec 28 | today | ! 📅 Dec 25 green | Today |
| today | Dec 23 | 📅 Dec 23 red | Overdue |
| Dec 20 | Dec 23 | 📅 Dec 23 red | Overdue |

### Tidying up old remind dates
- **On screen:** older ones are ignored immediately. Nothing is written in the background, so two devices can't conflict at midnight.
- **In the file:** the next time HTA saves that task, for any reason, it first rebuilds relative reminders (if the due date changed) and then deletes the remind dates older than the one that counts.
- **Never deleted:** relative reminders on a **repeating** task (needed for the next occurrence), and unreadable entries (⚠).
- **Accepted side effect:** on a one-off task, an older relative reminder is gone after a save, so moving the due date later doesn't bring it back.

### Today view
- Lists every task with a remind or due date, as if both date filters were on. The date filters themselves come in round 4.
- Overdue's count and red badge count all tasks in that section **(default)**.
- Dragging within Today works as now (R2-38).

### Moving and adding dates
- **Swipe or drag a date:** moves the date you touch. A relative reminder moves for this occurrence only, like Snooze.
- **PC ↑ ● ↓:** move the main date.
- **The Undo message names the date it moved** ("Due date → Dec 26"), because on the due day the phone's date switches from 🔔 to 📅.
- **Tapping a date** opens a popup listing all of the task's dates.
- **Quick-add's date and the date on an undated row** set a remind date without a time, instead of a due date.

### Once, and only once
- One main date → one Today view section. Several reminders never add rows.
- **OneDrive conflict copies** (two files with the same `id`) show today as two rows with ⚠. New: **one row with ⚠ "2 copies"**. Tapping ⚠ compares them (the conflict dialog's differences view) and lets you keep one; the other goes to `.trash`. Nothing is hidden silently or deleted automatically.

**Acceptance:** every table row is a test, on phone and PC; no task id appears twice in any view, including with conflict copies, several reminders, filters and search; the clock passing midnight redraws the list and writes nothing.

**Built (2026-12-26, branch).** Pure functions `remindCount`, `mainDate`, `remindTidy`, `remindMoveDate`; one write path for every date change in the list (`setDate`). Test group `r34`: every table row on phone and PC.

Details filled in while building **(choices)**:
- **The bell next to the title is gone:** the date itself now carries the 🔔. To answer a reminder you closed with ✕, tap the date; a reminder whose time has passed has **Answer…** next to it.
- **The date popup** lists every reminder, "+ Remind date" and the due date. Pick one, then the same choices as before (↑ ● ↓, Tomorrow, …) change it. It opens on the date you tapped. ⋯ has "Change due date…" and "Change remind date…".
- **Several reminders on the shown day** all move together with a swipe, drag or arrow; the popup moves one.
- **Moving a timed reminder to today when its time has passed** keeps only the date, so nothing rings late.
- **An undated row** shows a grey bell instead of a grey calendar, since its date sets a remind date.
- The Undo message also names the task: "Due date → Dec 26 · “Fix gate”".
- **Conflict copies:** the file with the shorter name is the one shown. Search finds the row by either copy's text. Subtasks stay under the kept copy.
- A `due` that isn't a real date still shows ⚠; on the phone only when the task has no remind date.

---

## R3-5 — Status button, and one Done everywhere
**Asked ("Edit task screen" feedback):** "closing a task from the edit screen takes too many steps." **("Remind pop up" feedback):** "Allow me to dismiss it dismiss and complete task."

### Options for the gesture
- **A. Tap = done, save and close; hold = Active on/off (chosen by Geoff, 2026-12-25).** *Pros:* the common action gets the easy gesture; nothing hidden to learn; the same as the list. *Cons:* an accidental tap closes the editor (Undo reverses it, and the edits are saved).
- **B. The original spec: tap cycles without saving, hold = done.** *Pros:* a tap never closes anything. *Cons:* the main action is hidden, and it's the opposite of the list.

### The button
- Replaces the Status dropdown. Sits in a **slim bar pinned to the bottom** of the editor, phone and PC. Hidden while the on-screen keyboard is up; visible in full-screen notes. Delete, Demote and + Subtask stay where they are.
- **Look:** the list's checkbox as its icon. Open: ☐, no text. Active: ☐ with the green dot, "Active". Done: ☑ "Done". Plain neutral colors.
- **Tap (open or active):** saves the edits, then does exactly what ticking in the list does, then closes with the Undo bar. If the save fails or the conflict dialog is cancelled, the editor stays open and the task isn't marked done.
- **Tap (done or archived):** reopens the task; the editor stays open **(default)**.
- **Hold:** Active on/off, saved with the other edits. Also in the editor's ⋯ menu, for keyboard users **(default)**.
- **Unknown status value (⚠):** a tap asks which status to use **(default)**.

### In the list
- Tap the checkbox = done, as now. **Hold the checkbox = Active on/off.** Holding elsewhere on the row still drags. Tasks shown as a bullet: same, on the bullet, if it takes taps today; otherwise editor only **(default, check at build)**.

### Every Done is the same Done
List, status button, HTA's popup, HTA Alarms on phone and PC: repeating tasks roll forward, open subtasks or checklist lines bring up "Check only this / Check all", reminders follow R3-2, and Undo works in HTA.

**Bug this fixes:** choosing Done in today's dropdown and saving only sets the status (`readDrawerInto`). A repeating task never rolls forward, and there's no question about subtasks.

**Parked:** coloring the button by how close the due date is, including the red and gray outlines ("I'm not even sure i want to implement this").

**Acceptance:** Done from each place gives the same file for the same task (one-off, Recycle, Copy, with open subtasks); unsaved edits aren't lost; long titles and large text sizes don't break the bar.

**Built (2026-12-26, branch).** `fillStatus`, `statusTap`, `statusToggleActive`, `onHold`, `toggleActive`; `toggleDone` is the one Done for the list, the button and HTA's popup, and reports whether it was done. Test group `r35` compares the files Done leaves behind from all three, for a one-off, Recycle, Copy and open subtasks.

Details filled in while building **(choices)**:
- A small grey hint in the bar says "Tap = done · hold = active".
- Active set by holding in the **list** is saved at once (one line changes) and has Undo; in the **editor** it waits for Save, as the spec says.
- Reopening a done or archived task from the editor saves at once, like the list's checkbox.
- A new task without a title: the button asks for the title first.
- HTA's popup: Done is the blue button, "Pick…" is now called "Snooze until…". Cancelling the "Check only this / Check all" question brings the popup back.
- If saving a repeating Done fails halfway, what wasn't saved goes back to how it was on screen.
- **Bullets** don't take taps today, so Active for them is in the editor only.
- **On the PC the editor panel now scrolls** when its unfolded fields are taller than the window. Before, the footer (⋯, Delete) could sit under the pinned bar, out of reach.

---

## R3-6 — HTA Alarms (Android)
**Asked (Geoff, 2026-12-25):** "when a time reminder pop up appears, i want to be able to silent the voice sound while leaving it up so I can still choose to snooze, dismiss, or mark it as done without feeling rushed to make the voice stop."

**The popup:** Done · Dismiss · Snooze 10 min · 1 hour · Tomorrow · Snooze until… · Reschedule… · **Mute**.

- **Mute** stops the voice for good for that reminder; the popup stays. The volume buttons do the same.
- **The popup waits until it's answered**, spoken, silent or muted. (Today the app speaks for 3 minutes, closes the popup and leaves a "Missed" notification.)
    - The voice stops after 3 minutes. Unanswered and not muted, it speaks again every 10 minutes for up to an hour, then waits silently.
    - The screen may turn off; the popup is there on waking the phone. If Android closes the app or you leave the popup, a permanent notification brings it back **(default)**.
    - Before each new round it re-reads that task, so an answer given elsewhere stops it. With no connection it speaks anyway **(default)**.
- **Done:**
    - **Simple task:** HTA Alarms completes it itself: a line-level edit in `core` (`donePatch`: `status`, `completed`, `remind`), with `If-Match`. Every other byte stays.
    - **Repeating, or with open subtasks or checklist lines:** opens the task in HTA, where Done does the full job. It never completes anything just by opening a link, since any web page could contain one. *To check at build: how reliably Android opens the installed HTA from a link.*
    - **Offline, signed out or a newer data format:** says "not marked done" and keeps the popup. It never pretends.
- **Dismiss and Snooze** follow R3-1, for repeating tasks too.
- Reads the new grammar; date-only entries never ring. `KNOWN_FORMAT` = 6.
- Includes R3-8.

**Options for Done on a repeating task:**
- **A. Hand over to HTA (chosen).** *Pros:* the repeat rules stay in one place. *Cons:* one more tap.
- **B. Port the repeat rules to Kotlin.** *Pros:* no extra tap, works in the PC app too. *Cons:* a second copy of the most intricate rules. Possible later.

**Not doing: a "nag" reminder type** (asked in "Some notification system"). Snooze plus the repeating voice covers it with no new setting or data.

**Acceptance:** `core` tests for the grammar, `donePatch` and the ring schedule; on Geoff's phone: locked, in use, silent, muted, unanswered for over an hour, answered on the PC meanwhile.

**Built (2026-12-26, branch).** `core`: `Planner`, `Waiting` (the voice schedule), `WriteBack` (`edit`, `done`), `Config`; app: `RingService`, `RingActivity`, `Actions`, `Notify`, `Checker`. The APK builds in GitHub Actions. **Not tried on a phone yet.** Choices made while building **(choices)**:
- **Voice:** 3 minutes at 0, 10, 20, 30, 40 and 50 minutes, then silent waiting. Two reminders of one task at the same minute are one popup.
- **Mute:** the volume buttons mute only while the popup is on the screen. Done mutes too.
- **Offline:** Dismiss and Snooze are kept on this phone only, and it says so. Done says "Not marked done" and the popup stays.
- **Done from the notification** opens the popup screen first.
- **Silent popups:** a normal notification for about 45 seconds, then the quiet permanent one.
- **Opening HTA for a repeating task:** a link `#task=<id>` that only opens the task. Android is asked for an installed app first, else the browser. HTA's address is a setting. A check follows a minute later.
- **A folder without a readable `_todo.json`** is never written to.
- If a reminder was answered elsewhere right before a new round, the popup can flash and close.
- **In a format 5 folder** (today's HTA next to the new HTA Alarms) the format 5 rules count, and the folder is never raised: Dismiss takes the reminder out of the file; on a repeating task Dismiss and Snooze stay on the device, because today's HTA moves those reminders itself at check-off. The new rules start once HTA has raised the folder to 6.
- **Fixed after Geoff's first phone test (2026-12-26):** Done, Dismiss and Snooze couldn't write on any phone, because the search for `_todo.json`'s format used `\G`, which never matches on Android. Fixed, and `core`'s tests now also run on an Android emulator in Actions.
- **Samsung line:** now says that HTA Alarms missing from the + list means it's already Unrestricted (approved 2026-12-21).

**R2-23 impact:** none beyond R3-1 and R3-2 (same writes, with `If-Match`).

---

## R3-7 — HTA Alarms for Windows
**Asked (Geoff, 2026-12-25):** "how about popups on my pc, is there any equivelent to hta alarms i can setup on my pc?" And: "could it be designed so the ui is similar to the hta alarm app on my android phone... including the done button".

**Replaces** R2-22 Phase 3 (the PowerShell popup).

### Options
- **A. A small Kotlin desktop app on HTA Alarms' `core` (chosen).** *Pros:* the same reminder code as the phone, so Done and every rule are written once; works with HTA closed. *Cons:* brings its own Java runtime (about 40–60 MB, an estimate); unsigned, so Windows warns on first run.
- **B. A PowerShell script (R2-22).** *Pros:* nothing to install. *Cons:* a third copy of the rules.
- **C. Windows notifications from HTA itself.** *Pros:* small. *Cons:* only while HTA is running; a corner notification, not an on-top window. Not in this round.
- **D. HTA in a desktop shell (Tauri).** *Pros:* everything in one app. *Cons:* the largest job. Later, if HTA is sold.

### Design
- **Popup:** centered, always on top, same content and buttons as the phone. The same rules for Mute, waiting and speaking again. Voice: the Windows voice.
- **Status window** like the phone's: folder, last check, upcoming and unanswered reminders, Check now, Test alarm in 1 min, Settings.
- **Tray icon:** opens the status window; "Start with Windows" (starts at sign-in, no admin rights); Quit.
- **Data:** a local folder, chosen in Settings. At home the synced OneDrive folder, at work the local task folder. No Microsoft sign-in. It watches the folder for changes, with a regular full check as a safety net **(default: every 5 minutes)**.
- **Writing:** re-read, change only the needed lines, check that the file hasn't changed, write to a temporary file, then replace. It writes nothing when `_todo.json` has a newer format.
    - *Known limit:* if the same task is edited on the phone within the same few seconds, OneDrive can keep both versions as a conflict copy. R3-4 shows that as "2 copies".
- **After sleep:** reminders that came due while asleep ring on waking, marked "late"; more than a day old = listed only.
- **Done on a repeating task:** opens it in HTA, as on the phone. *To check at build: how to open the installed HTA on a given task.*
- **Two popups on one PC:** HTA gets a setting for this device, "Reminder popups in HTA", to turn off where this app runs.
- **Build:** GitHub Actions, like the APK. Reaches the work PC through the GitHub release (rule 14). Whether an unsigned app may run there is IT's decision; don't work around it.

**Acceptance:** `core` tests plus tests of the folder reader and writer on a temporary folder; on the home PC: HTA closed, start at sign-in, sleep and wake, two reminders at once, an answer on the phone closing the PC popup.

**Built (2026-12-26, branch).** `windows/` (Kotlin, Swing) on `android/core`: `FolderStore` (reads and writes the folder), `Engine` (everything without a window), `Ui`, `Voice`, `Windows`, `Main`. GitHub Actions makes a zip with its own Java runtime. **Not tried on Geoff's PC yet.** Choices made while building **(choices)**:
- **The popup never takes the keyboard** when it appears, so typing can't press a button. Its ✕ hides it until the next round or a click on the tray icon; the reminder stays unanswered.
- **Mute** is a button only (no volume keys on the PC).
- **Voice:** Windows' own (System.Speech, through PowerShell). The text is passed as data, never as a command.
- **Its own files** (settings, what already rang, a small log) are in `%LOCALAPPDATA%\HTA Alarms`, never in the task folder. The temporary file is there too; only when the task folder is on another drive is it made next to the task, with a name HTA ignores.
- **If a file can't be written,** Dismiss and Snooze count on this PC only and it says so; Done says "Not marked done".
- **Files that aren't UTF-8** are skipped and never written.
- **Opening a task in HTA:** a web address goes to Windows. For an HTA opened from disk (`file:///…`) Chrome or Edge is started directly, because Windows drops the part of the link that names the task.
- **A second start** shows the window of the one already running.

**R2-23 impact:** none (same writes; a local folder).

---

## R3-8 — Survive a renamed task folder (R2-39, option A)
The full text, options and acceptance criteria are in `round-2-spec.md`, R2-39. Decided 2026-12-25: **option A** for HTA and HTA Alarms (Android), built along with R3-6. The folder picker (C) stays for later. HTA Alarms for Windows uses a local path: if the folder is gone it says so and never creates one.

**HTA part built (2026-12-26, branch); the HTA Alarms part comes with R3-6.** `GraphStore` keeps `_rootId`; every call after the first goes to `items/{id}…`. `todo.folderId` holds `{user, folder, id}` and only counts for that account and that folder name. This one lives in the OneDrive connector on purpose (rule 13): a local folder's handle already survives a rename, and the demo has no folder. Test group `r38`; the fake OneDrive records any create by path as a violation.

**(choices)**
- A rename or move is noticed at the start, by the change feed, or after a "not found"; without a change feed (work OneDrive) within 5 minutes. The note stays 9 seconds and is in Diagnostics.
- Deleted folder: the list stays on screen, saving is refused with the message, and nothing is created. Another folder with the same name is used only after "Use the other folder".
- The device copy, unsaved-edit drafts and "already shown" reminders move from the folder's name to its id once. The first start lists the folder again but downloads nothing it already has.
- Typing another folder name in Settings looks that one up by name, as before.

---

## R3-9 — Collapsible fields in the editor
**Asked ("Edit task screen" feedback):** "Add an expand/collapse control for all the other fields (reminder, due date, etc.), collapsed by default, so the markdown box gets the space."

**Design:**
- The title always shows. Under it, one summary line, e.g. "🔔 Dec 28 · 📅 Jan 5 · ↻ weekly · errands". Tap it to expand or collapse everything else.
- Collapsed each time the editor opens, phone and PC. New tasks too **(default)**.
- Warnings (⚠ unknown values, sign-in, "changed elsewhere") always show, even collapsed.
- The existing full-screen notes button (⤢) stays.

**Acceptance:** collapsing never loses an edit or marks the task as changed; a field with an error can always be reached.

**Built (2026-12-26, branch).** `setFieldsOpen`, `sumRender` (the summary, from what's in the fields right now, saved or not), class `fld-min` on the drawer. Test group `r39`.

**(choices)**
- The status bar (R3-5) and the attached reminders popup aren't fields, so they always show. A new task's summary shows its folder, a subtask's its parent.
- Values the app can't read show ⚠ in the summary too.
- An empty summary says "Dates, repeat, folder, tags".
- The fields stay as you left them while you save; they fold again the next time the editor opens.

---

## R3-10 — Small editor fixes
From the "Edit task screen" feedback:
- **Larger default font** in the notes box. Default: the same size as the list's titles; today 14 px × text size **(default)**.
- **Checkboxes sit a little higher than their text.** Fix the alignment at every text size.
- **Tapping the checklist or bullet button on a line that already has it** turns the line back into plain text.

**Built (2026-12-26, branch).** Checked at text sizes 85 % to 175 %, phone and PC: the box is within 1 px of its text's middle. `plainLine`. Test group `r39`.

**(choices)**
- The checkbox now grows with the text size (it was always 18 px).
- Turning a nested line into plain text takes it out of its list completely, and lines nested under it become top-level lines of their own; otherwise Markdown would glue them onto its text.
- A checklist line and a bullet are still two kinds: the bullet button on a checklist line works as before.

---

## R3-11 — Bug: gestures stop working until a restart
**Reported (List view feedback, 2026-12-22):** "gestures stopped working (long press/swipe on the date, and swipe-away undo). Restarting the app fixed it."

**Suspected cause (not confirmed):** the row under the finger is redrawn during a gesture, so the "finger lifted" event never arrives. `S.dragging` then stays true, which also holds back redraws.

**Plan:**
1. Reproduce it in a test: redraw or remove the row during a hold, a drag and an Undo swipe.
2. Listen for the end of a gesture on the document, not the row.
3. A new touch, or the app coming back to the front, always resets a stuck gesture.
4. Write each reset to the Diagnostics log, so a remaining cause can be found.

**Acceptance:** the tests from step 1 fail before the fix and pass after; no gesture survives a redraw, a switch to another app or a screen lock.

**Built (2026-12-26, branch). Cause confirmed:** a touch belongs to the element it started on. When that row was removed or redrawn during a drag, the lift-off went to the old element and never reached the list, so `S.dragging` stayed on and froze the list. The test `r311` reproduced it before the fix (list no longer redraws) and passes after.

- `followTouch` listens on the touched element itself. This differs from step 2 above: the *document* doesn't get touch events of a removed element either. Mouse and pointer gestures (date and tags, the checkbox hold, the Undo swipe) end on the document as planned.
- `gestureReset` runs on every new press and when the app leaves or comes back. It changes nothing in the data and logs "gesture reset (…)" to Diagnostics.
- Also fixed on the way: a row that disappears during a long press no longer opens the task that moved up under the finger, and the Undo bar can't stay off to the side when it's replaced mid-swipe.

---

## Left for round 4
- **List view:** separate sort and filter popups, has-date filters (on / off / any), multi-level sort, time window, filters and tags per folder, query engine, search (R2-33).
- **Editor:** promoting lines, Enter for subtasks (check against R2-11), clicking outside closes (R2-31), file names (check against R2-32).
- **Other:** saving while offline, a recorded sound of your own (where does the file live?), sharing a family list.

## Contract changes (rules 5 and 15)
When built, update together:
- `CLAUDE.md` "Task file contract": format 6, the entry grammar, Dismiss/Snooze/Done, repeat needs a due date, tidying up, and "changing `due` means rebuilding relative reminders in the same write".
- `docs/task-folder-README.md`, then recopy it to the task folder (Geoff's OK).
- `tools/check_tasks.py`: the grammar; WARN when a relative reminder doesn't match its due date and wasn't snoozed or dismissed; WARN for a relative reminder without a due date.
- **R2-23 impact:** still one file and one `If-Match` write per change; no hidden state. The connector must rebuild relative reminders when it changes `due`, and needs a "done" tool with R3-2's rules. Add both to the plan's §2 and §4.4.

## Build order
**Building can start now, on a branch** (Geoff, 2026-12-25). Nothing is merged to `main` or released until Geoff has tested.

This changes the order Geoff agreed on 2026-12-25 in one way: **the new HTA Alarms goes on the phone before the new HTA is released.** Otherwise silent and relative reminders wouldn't ring on the phone in between.

1. **Shared rules:** the grammar, main date, rebuild and Done as pure functions, with fixtures; JavaScript and Kotlin `core` (R3-1, R3-2).
2. **HTA on a branch:** R3-3, R3-4, R3-5, R3-8 to R3-11. Automated tests, then Geoff tests on a copy folder.
3. **HTA Alarms for Android:** R3-6, R3-8. It reads formats 5 and 6, so it's safe to install early.
4. **Release, only after Geoff's tests and his go-ahead:** the R2-22 step 13 test is done first (see below), then install the new APK, then merge HTA, then convert the one existing repeating reminder.
5. **HTA Alarms for Windows:** R3-7. Home PC first, then the work pack.

**Before the release (step 4), not before building:** the outstanding R2-22 step 13 test (a repeating task with a reminder, on real data). It runs on the version that is live today (build 2026-12-22c), since nothing new is merged before then.

## Open questions for Geoff
None. The **(default)** lines stand unless Geoff objects.

## Decision log

| Date | Item | Decision | Notes |
|---|---|---|---|
| 2027-01-01 | R3-7 | Further work on HTA Alarms for Windows is lower priority, for some time later (Geoff) | HTA Alarms on his phone is working well |
| 2026-12-26 | R3-1, R3-6 | HTA Alarms must work with both format 5 and format 6 folders (Geoff) | So only HTA raises a folder's format |
| 2026-12-26 | R3-1 to R3-11 | Built on the branch; small details chosen by Claude are marked **(choices)** in each section | Geoff hasn't reviewed the choices yet |
| 2026-12-25 | R3-1 to R3-11 | **Approved for build, on a branch.** No merge or release until Geoff has tested | Building can start now, in a separate cloud session |
| 2026-12-25 | R3-2 | Option A: subtask due dates move with the repeating parent by the same number of days | |
| 2026-12-25 | Build order | The R2-22 step 13 test happens before the release instead of before step 2 | |
| 2026-12-25 | Scope | R3-1 to R3-11 in; the rest to round 4 | "include list is right" |
| 2026-12-25 | R3-6 | No "nag" type. The popup waits; the voice returns every 10 minutes for up to an hour | Snooze covers the rest |
| 2026-12-25 | R3-5 | Tap = done, hold = Active, in the editor and the list; pinned bar; checkbox icon | Replaces the feedback file's "tap cycles, hold = done". Date-based colors parked |
| 2026-12-25 | R3-4 | The due date wins when today or past, else the earliest; red ! when due today; 🔔 and 📅 | |
| 2026-12-25 | R3-4 | Old remind dates: ignored at once, deleted on the next save; kept for repeating tasks when relative | |
| 2026-12-25 | R3-4 | A task shows once in any list; conflict copies share one row | |
| 2026-12-25 | R3-2 | Repeat needs a due date; no link between repeats and reminders | Replaces R2-22's "reminders move with the repeat" |
| 2026-12-25 | R3-1 | Date-only, spoken, silent; fixed or relative; Dismiss leaves the date | Replaces R2-22's "Dismiss removes the entry" |
| 2026-12-25 | R3-7 | A Kotlin app on the shared `core` instead of the PowerShell popup | Replaces R2-22 Phase 3 |
| 2026-12-25 | R3-8 | R2-39 option A, along with the HTA Alarms work | |

## Change history of this spec
- 2027-01-01 — v5: round 3 marked released (merged to `main` on 2026-12-27); R3-7 follow-up work parked.
- 2026-12-26 — v4: HTA Alarms follows format 5 rules in a format 5 folder; HTA's saves change only the lines they need.
- 2026-12-26 — v3: all items built on the branch; each section has a **Built** note, with the choices made while building marked **(choices)**.
- 2026-12-25 — v2: R3-1 to R3-11 approved for build on a branch; R3-2 subtasks decided (A); step 13 test moved to before the release.
- 2026-12-25 — v1: written from the discussion of 2026-12-25 and the HTA Feedback files.
