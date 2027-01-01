# R4-8 — build report (2027-01-01): no "Changed elsewhere" box after Done, a date or a tag

**Released 2027-01-01** (built on the branch `r4-8-done`), build **2027-01-01b**, data format 6 (unchanged). `HTA-Data` wasn't touched.

## What changes for Geoff
- **Done, Undo, a date, tags and Active** no longer bring up the box when the file was changed somewhere else. HTA reads the newest version, makes only that change and saves. The other change stays.
- **Done is never half done.** If one of the files can't be saved, the ones already saved go back, and a message says so.
- **Done never counts twice.** If another device was first, HTA says so and shows the new version.
- **The box still comes up** when the same task was edited in two places in the editor, and for dragging and moving between folders (R4-6).

## How it's built
- New file `src/saving/save-action.js`. An action is a list of small steps, one per file. A step can be applied again to a newer version. Done, repeating tasks, dates, tags, Active and Undo all use it, for all three storage types.
- The old code for putting tasks back after a failed save is gone from `done.js`, `repeat.js`, `list.js` and `list-popups.js`.
- No extra requests when nothing changed elsewhere, with one exception: a "keep copies" task with subtasks checks once for newer versions, because their text is copied.

## Checked
- **The original problem:** in build 2027-01-01a the box comes up on all three storage types, with the main task already moved on. In this build it doesn't.
- **Full suite on Geoff's PC: 1585 passed, 0 failed.** New group `r48`: the same cases on the demo, a local folder and the test OneDrive.

## Known limits
- **Offline halfway:** the file that was saved can't be put back without a connection. HTA names it: "Only partly saved".
- **New subtasks made elsewhere** are only noticed when the main task's own file changed too. Otherwise they show up at the next regular check, as before.
- **Tags:** the last tap replaces the whole list of tags, as decided. A tag added elsewhere at the same moment goes, and Undo brings it back.

## Not checked
- A real phone.

## Geoff's test (2027-01-01, PC, real OneDrive, folder `HTA-Test`)
- Two windows: a note added in one, Done on the repeating parent in the other; a tag in one, a due date in the other. No box came up.
- He clicked the repeating task twice at first, because it stays in place after Done. That became R4-12.
