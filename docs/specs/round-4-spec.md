# HTML-ToDo-App — Round 4 Spec

| Field | Value |
|---|---|
| **App** | HTML-ToDo-App (`app/index.html`) |
| **Baseline** | v0.2.0-dev, build 2026-12-26c, data format 6 (`main` at `f78232f`) |
| **Theme** | Split the app into modules first, then let SQL queries drive the list view |
| **Spec status** | **Nothing is approved for build yet.** Geoff picks each step; each one is built, tested by him and released on its own |
| **Last updated** | 2027-01-01 |

**Sources:** the brief `docs/briefs/r4-build.md` (2027-01-01) and two tasks in Geoff's HTA Feedback folder, "List view" (its section 0 wins over its sections 1 to 5) and "Redesign for multiple platforms". Line numbers are from build 2026-12-26c and will drift.

## Ground rules
Same as rounds 1 to 3:
- No code until Geoff approves; only named items get built.
- Statuses: `Open → Discussing → Decided → Approved for build → Built → Verified`.
- Decisions are logged at the bottom.
- **(suggested)** marks a detail from Claude that Geoff hasn't confirmed. Check it with him when its step starts.

For every step in this round:
- One branch per step. `main` is the live app, so nothing merges until Geoff has tested and says so.
- Manual tests use the OneDrive folder `HTA-Test`, never `HTA-Data`. Automated tests use the demo store, OPFS and `tests/fake_graph.py`.
- **No change to the task files or the data format.** If one seems needed, stop and ask.
- The app stays one HTML page that opens from disk and works with the Network lock on.
- One code path for every store (rule 13). The store suite runs on all three.

## Summary

| # | Item | Status | Visible to Geoff? | Needed from Geoff before it starts |
|---|---|---|---|---|
| R4-1 | Split the page into modules, joined by a build script | Open | no | Go-ahead, and a yes to the joining build step (Q1) |
| R4-2 | OneDrive in its own module | Open | no | Two storage places at once? (Q2) |
| R4-3 | SQLite trial | Open | no, or behind a setting | Go-ahead |
| R4-4 | Query files and the query dropdown | Open | yes | His decision after R4-3, and the list of starter queries (Q3) |
| R4-5 | Query editor and the folder button | Open | yes | Go-ahead |
| R4-6 | Finish the sync engine | Open | yes | A yes to the design and test plan, before any code |
| R4-7 | Dropbox | **Parked: last** | later | Don't start |

**Order:** restructuring first and Dropbox last are Geoff's decisions. The order of R4-3 to R4-6 is **(suggested)**.

---

## R4-1 — Split the page into modules
**Asked (Geoff, 2026-12-30):** redesign HTA in modules, so the file storage can be swapped with as little customization as possible in the modules all platforms share. **Confirmed 2027-01-01:** this comes before any other major work.

**Problem:** the whole app is one file of about 4,900 lines. Storage, task rules and screens are mixed, so each change risks touching something unrelated.

### Options
- **A. Plain joining with a small script (suggested).** Source files in `src/`, joined in a fixed order by `tools/build.py` (Python, no packages).
    - *Pros:* everything stays in one script scope, so nothing is rewired; the first result can be compared byte for byte; works from disk.
    - *Cons:* the files aren't truly isolated, so any file can still use anything; there is a build step to remember.
- **B. ES modules with a bundler (esbuild).**
    - *Pros:* real boundaries, with imports checked by a tool.
    - *Cons:* every shared name has to be rewired, so "no change in behavior" is hard to prove; needs Node on each PC that builds.
- **C. Separate script files loaded by the page.**
    - *Pros:* no build step.
    - *Cons:* not one page any more, and a half-loaded app is possible on a bad connection.

**Recommendation: A.** It is the smallest safe step, and B stays possible later.

### Implementation notes (suggested)
- **Files:** `src/head.html`, `src/styles.css`, `src/body.html` and the script in parts, cut at the existing section comments. The proposed list of files is in the brief, section 3.
- **The built `app/index.html` stays committed.** Pages, the work pack and the tests all read it. A "generated, edit src/" comment goes right after the doctype.
- **Line endings:** the repository stores LF, but this Windows checkout has CRLF (`core.autocrlf=true`, no `.gitattributes`). The script writes LF, so a plain comparison would fail on Windows. Add a `.gitattributes` that keeps `src/**` and `app/index.html` at LF, or compare after converting.
- **Check:** the test run and `web-tests.yml` rebuild the page and fail if it differs from the committed one. That workflow's `paths` gain `src/**` and `tools/build.py`.
- `tools/make_work_pack.py` keeps reading `BUILD` from the built page.
- **Work PC:** the work-pack templates and the code map in `CLAUDE.md` say to edit `src/`, never the built page. The work Claude then needs Python to rebuild. Not checked whether the work PC has it. Without it, code changes made there would be sent home as `src/` diffs and built here.

### Acceptance
- The first joined page is byte for byte the old `app/index.html`, apart from the "generated" comment and `BUILD`.
- The full suite passes, served and from disk.
- Rebuilding on Windows and on GitHub gives the same bytes.

**R2-23 impact:** none on the data. Separate files for the pure contract functions make them easier to share later.

---

## R4-2 — OneDrive in its own module
**Asked (Geoff, 2026-12-30):** see R4-1. Adding a provider later should mean writing one new module and changing nothing shared.

**Problem:** `MemStore`, `FsStore` and `GraphStore` share the file calls and `caps`, but shared code still checks `store.kind === 'onedrive'` or the setting `todo.source`, and holds Microsoft sign-in, settings fields and OneDrive wording.

### Implementation notes
- **Moves behind the contract:** sign-in and sign-out, settings fields, the folder id, the device-copy scope, and the wording (recycle bin, folder gone, status tooltip). The same for the PC folder and the demo data.
- Shared code checks `caps` and asks the store for its texts.
- **Existing devices keep working:** the same `localStorage` keys, the same IndexedDB copy and scopes, the same sign-in.
- HTA Alarms is not part of this step.

### Open question: two storage places at once (Q2)
For example Geoff's own folder plus a shared family folder.
- **A. One place at a time, as now.**
    - *Pros:* the simplest contract.
    - *Cons:* a family folder would mean reopening it later.
- **B. The contract allows several, the app still opens one (suggested).** Nothing in a store module is global: each has its own sign-in, scope and settings.
    - *Pros:* little extra work now, and nothing new to test on screen.
    - *Cons:* the part that isn't used yet can't be fully proven.
- **C. Build two places now.**
    - *Pros:* the family folder works sooner.
    - *Cons:* new behavior in a step that should change none; ids, moves between places and Today all need rules first.

### Acceptance
- No shared source file names OneDrive, Microsoft or MSAL.
- All stores pass the same contract tests.
- An upgrade test shows that an existing device copy and existing settings still work: no new sign-in, no full download.

**R2-23 impact:** none on the data. Keep the Graph calls plain (rule 15).

---

## R4-3 — SQLite trial
**Asked (Geoff, 2026-12-30):** he wants to write real SQL for sorting and filtering, with SQLite as the engine and no homemade SQL parser. The very first step is to test whether SQLite would actually help, with a folder of thousands of tasks.

**Decided (Geoff, 2026-12-30):** the task files are the source of truth. The index is built on each device and can always be deleted and rebuilt.

### Options for the engine
- **A. `@sqlite.org/sqlite-wasm`**, the official build. **B. `sql.js`.** Compare size, loading from disk, and loading with the Network lock on. Chosen by the trial. The engine goes in `app/vendor/` with its license.

### Implementation notes (suggested)
- An in-memory database, filled from `S.tasks` and updated when a task changes. Not stored on the device yet, and never in OneDrive.
- SQLite decides only **which tasks show and in what order**. Editing, saving, repeats and reminders stay as they are.
- **Loading:** it can't be fetched, so embed it as base64 in a script file. **Not tested yet.** The lock blocks workers.
- **Schema:** `tasks` (`id, title, body, folder, status, parent, "order", due, remind, repeat, completed, main_date`) and `tags` (`task_id, tag`). `main_date` and `remind` come from `mainDate()` and `remindCount()`, so the date rules are never rewritten in SQL.
- **Today's local date** is offered as a value or function. `date('now')` is UTC and gives tomorrow in the evening in US time zones.
- **Comparison with today's list**, on made-up tasks: every folder, each sort, the tag filter, Show done, archived, search, two copies with one id, and a parent shown only because a subtask matches.
- **Timings** at 1,000, 5,000 and 10,000 tasks with `tests/stress.py`: load the engine, fill, query, draw. Time today's app in the same run, split by step, because the "High volume stress test" feedback asks for that too.

**Expectation:** the gain is flexibility, not speed. Redrawing the whole list is the slow part, and this doesn't fix it.

### Acceptance
- The ids and their order match today's list in every case above.
- A short report gives the timings, the added size, and whether it runs on the phone, from disk and with the lock on.
- **Then stop.** Geoff decides whether R4-4 goes ahead.

**R2-23 impact:** none. The index is local and never the source of truth.

---

## R4-4 — Query files and the query dropdown
**Asked (Geoff, 2027-01-01):**
- The folder dropdown becomes a dropdown for choosing which query displays the list.
- Each query is its own `.sql` file, and the file name is the name in the dropdown.
- The files stay in sync across devices. He expects many changes at first and few later.
- He's fine with losing the quick one-tag or one-folder filter.
- New tasks get their folder and reminder date from the folder button (`#qa-list`) and the date button (`#qa-date`), not from the query.

### Options for where the files live
- **A. `_queries` in the task folder (suggested).**
    - *Pros:* uses the same sync, conflict check and device copy as tasks; readable and editable by people and AI.
    - *Cons:* the stores have to let this one folder through; the task folder's README has to allow it.
- **B. Inside `_todo.json`.** *Pros:* already synced. *Cons:* not one file per query, which Geoff asked for; two devices editing different queries would conflict.

### Implementation notes (suggested)
- `isStorePath()` and the folder stores' `list()` skip these files now and need a change. `folders()` must still not show `_queries` as a task folder. Queries don't go into `S.tasks`.
- Names follow the folder name rules.
- **Built in and can't be deleted:** "All open tasks", so a task can never be hidden by accident.
- **Sections:** an optional `section` column makes headings, so Planner (Upcoming, Today, Overdue) is a normal query.
- HTA decides how subtasks sit under their parents; the query only picks and sorts.
- Dragging by hand works only when the query sorts by `order`. Otherwise the app says why it's off.
- The folder and date buttons show for every query, and the last folder is remembered per query. A new task that doesn't match stays in view until he switches, with a note saying which folder it went to.
- **Safety:** a single `SELECT`; writes, `ATTACH` and `PRAGMA` refused; a limit on run time. A failing query shows a message and leaves the last good list. Query files are untrusted input, so everything they return is escaped.

### Open questions
- **Q3, the starter queries.** Suggested: one per folder, Planner (today's Today view) and "All open tasks". Files are created only after Geoff agrees to the list, and a changed one is never overwritten.
- **Q4, Upcoming in Planner.** "List view" section 6 asks for the line that collapses Upcoming to sit right above Today, so he doesn't have to scroll to the top. The brief gives it no step. Suggested: do it here, since R4-4 rebuilds the sections.

### Acceptance
- A query added, changed, renamed or deleted on one device shows up on another, on all three stores.
- Two devices editing one query get the conflict warning.
- The starter queries match today's views.
- A test confirms that HTA builds before this one and HTA Alarms ignore `_queries`.

**Contract change:** `_queries/*.sql` becomes allowed in the task folder. Update `docs/task-folder-README.md` (Geoff recopies it), `tools/check_tasks.py` and the contract in `CLAUDE.md`.

**R2-23 impact:** plain files reachable with plain Graph calls. The connector's allowlist needs `_queries/*.sql` if agents should edit queries.

---

## R4-5 — Query editor and the folder button
**Asked (Geoff, 2027-01-01):**
- A very simple editor in HTA to create, edit and delete queries.
- SQL queries completely replace the filter and sort popups.
- The folder button at the bottom right does two jobs: it chooses the folder for new tasks, and it opens the UI for creating new folders and deleting existing ones.

### Implementation notes (suggested)
- **Editor:** a name, a text box, Save and Delete. Save runs the query first: with a mistake it shows the error and saves nothing. Delete moves the file to HTA's trash, with Undo. It has to work well on the phone.
- **Folder button:** today's `listPicker()` with its open-task counts. Tap a folder to use it, a pencil for rename or delete, "+ New folder" at the bottom. Only an empty folder can be deleted; the root can't be renamed or deleted. A new folder is chosen right away, and HTA offers to create a matching query.
- **Remove the folder dropdown and the filter and sort popups last,** once the starter queries cover them.

### Must be possible with a query before the popups go
From "List view", sections 4 and 5:
- has a reminder date / doesn't / either, and the same for the due date, in any combination
- a time window on the reminder date or the due date
- a different filter and different tags for each folder
- a sort with up to three levels, each ascending or descending, on at least due date, reminder date and tags

### Acceptance
- On the phone and the PC, Geoff can add, change and delete queries and folders without the old dropdown or popups.
- Nothing those did is lost without him knowing.

**R2-23 impact:** as in R4-4.

---

## R4-6 — Finish the sync engine
**Asked (Geoff):** "And what if I am offline, any way to temporarily save changes til back online?" Also: no "Changed elsewhere" box after an ordinary Dismiss or Snooze, and whatever is on the screen is updated first.

**Problem:** offline, HTA shows its saved copy but refuses changes. Done on a task whose file changed a moment ago opens a conflict box he can't judge.

### Implementation notes (suggested)
- **Saving offline** is handled once, for every store. Query files get the same treatment as tasks.
- **Done** reads the newest file, applies only what Done changes, and saves with no box. A repeating task never rolls forward twice. Undo returns to the newest version from before Done. The box stays where a person really has to choose.
- **What's on the screen first:** changed files for visible tasks download before the rest.
- Leave room for a shared family folder (see Q2).

**This step can lose data if it goes wrong.** The design, its options and a test plan come first and need Geoff's yes. The plan includes offline edits to one task on two devices, and Done on a repeating task on both.

### Acceptance
To be written with the design.

**R2-23 impact:** every write still uses `If-Match`. Changes waiting to be sent live on the device only until they are sent.

---

## R4-7 — Dropbox
**Decided (Geoff, 2027-01-01):** the very last step, probably after many more important features. **Don't start it.** Until then it is only the yardstick for R4-2: would Dropbox fit the contract without changing shared code?

---

## Not in this round
These are in the feedback files but have no step in the brief. Nothing is added without Geoff.
- Export and import of the database as one SQLite file ("List view", section 1).
- Splitting HTA Alarms the same way ("Redesign for multiple platforms", step 4).
- A phone folder and Google Drive (same item, after Dropbox).
- Repeating reminders without a due date, the edit screen, search, and the shared family list.
- **Fixed reminders on repeating tasks (a later round; Geoff, 2027-01-01).** Done removes a fixed reminder from a repeating task without saying so (R3-2 works as designed, but it surprised him). Proposed by Claude, not decided:
    - A note in the editor under a fixed reminder on a repeating task or its subtasks: "Rings once. Done removes it."
    - A button next to it that keeps the same day and time but ties it to the due date, and names the result ("Repeat: 2 days before due, 5:00 PM"). A subtask without a due date needs one first.
    - The Undo bar after Done mentions a removed one-time reminder.
    - New reminders on a subtask that has a due date start relative, as on the repeating task itself.

## Open questions for Geoff

| # | Item | Question | When |
|---|---|---|---|
| Q1 | R4-1 | Is a joining build step fine? `app/index.html` is edited directly today; after this, `src/` is edited and the page is generated | Before R4-1 |
| Q2 | R4-2 | Can one device use two storage places at once? Suggested: B, the contract allows it but the app still opens one | Before R4-2 |
| Q3 | R4-4 | Which starter queries? | Before R4-4 |
| Q4 | R4-4 | Move the line that collapses Upcoming to right above Today, as part of Planner? | Before R4-4 |

## Decision log

| Date | Item | Decision | Notes |
|---|---|---|---|
| 2027-01-01 | Fixed reminders on repeating tasks | Put off to a round after round 4 | The proposal is under "Not in this round" |
| 2027-01-01 | Order | Restructuring the modules comes before any other major work; Dropbox is last | The order of R4-3 to R4-6 is Claude's suggestion |
| 2027-01-01 | R4-4, R4-5 | SQL queries completely replace the filter and sort popups; the folder dropdown becomes a query dropdown | Replaces the filter popup and the sort popup decided on 2026-12-30 |
| 2027-01-01 | R4-4 | One `.sql` file per query; the file name is its name; synced across devices | His "initial thought" |
| 2027-01-01 | R4-4 | New tasks take their folder and reminder date from the two buttons by the add box | Replaces taking them from the query |
| 2027-01-01 | R4-4 | Losing the quick one-tag or one-folder filter is fine | |
| 2027-01-01 | R4-5 | The folder button chooses the folder for new tasks and opens the UI to create and delete folders | |
| 2026-12-30 | R4-3 | Real SQL with SQLite as the engine, no homemade parser; test first whether it helps | |
| 2026-12-30 | R4-3 | The task files are the source of truth; the index is local and can be rebuilt | |

## Change history of this spec
- 2027-01-01 — v2: the warning about fixed reminders on repeating tasks put off to a later round.
- 2027-01-01 — v1: written from the brief `docs/briefs/r4-build.md` and the two feedback tasks. Nothing approved for build.
