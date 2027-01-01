# Brief: round 4, modules first, then SQL queries in the list view

**For:** Claude Code (CLI) on Geoff's home PC, in `C:\dev\github.com\gvd1024\html-todo-app`.
**Written:** 2027-01-01 by the Claude in Geoff's hta-app channel, from his decisions that day and a read of `main` at `f78232f` (build 2026-12-26c, data format 6).
**Labels:** "Geoff" = his decision. "Suggested" = Claude's proposal, not confirmed: check it with him when you get there. Line numbers are from build 2026-12-26c and will drift.

## 0. Before you write any code

1. Read `CLAUDE.md` (rules 1, 2, 6, 10, 12, 13, 14 and 15 matter most here) and `HANDOFF.md`.
    * `HANDOFF.md` is out of date: round 3 **was released** on 2026-12-27. `main` is build 2026-12-26c, format 6, and Geoff's `HTA-Data` folder is on format 6. Fix those lines in your first commit.
2. Read the two task files that hold the full specs (read only; they are in his real folder):
    * `C:\Users\gvd10\OneDrive\HTA-Data\HTA Feedback\list-view.md`, **section 0 first**. It wins over sections 1 to 5.
    * `C:\Users\gvd10\OneDrive\HTA-Data\HTA Feedback\redesign-for-multiple-platforms.md`.
    * They may be newer than this brief. If they disagree with it, tell Geoff and ask.
3. Copy this brief to `docs/briefs/r4-build.md`, and write `docs/specs/round-4-spec.md` the way rule 3 asks: items R4-1 to R4-7 for the steps below, with Geoff's wording, options where something is still open, acceptance criteria and a decision log.
4. **Ask Geoff which step to start, and wait for his yes.** This brief is not a go-ahead for all seven steps. Each step is built, tested by him and released on its own.

## 1. Hard rules

* **Work on a branch per step** (for example `r4-1-split`). Don't push to or merge into `main` until Geoff has tested and says so. `main` is the live app on his phone and PC.
* **Never touch `HTA-Data`.** Tests use the demo store, OPFS and `tests/fake_graph.py`. For manual tests use the OneDrive folder `HTA-Test`.
* **No change to the task files or the data format** in any of these steps. If you think one is needed, stop and ask.
* **Public repo:** no employer name, work paths or personal data. Use made-up tasks in tests and examples.
* **The app stays one HTML page** that opens from disk (`file://`) with no web server and works with the Network lock on. The work PC depends on it.
* **One code path for every store** (rule 13). Run the store suite on all three stores.
* Bump `BUILD` for every build you push. Commit only when `python tests/run_tests.py` passes.
* If something is blocked, write it in the report. Don't fake it.

## 2. The order

| Step | What | Visible to Geoff? |
|---|---|---|
| 1 | Split `app/index.html` into modules, joined back by a build script | no |
| 2 | Move OneDrive into its own module behind the storage contract | no |
| 3 | SQLite trial: same results as today's list, measured | no, or behind a setting |
| 4 | Query files and the query dropdown, with starter queries | yes |
| 5 | Query editor and the folder button; remove the old dropdown and popups | yes |
| 6 | Finish the sync engine: offline saving, conflicts | yes |
| 7 | Dropbox | later |

Restructuring before any other major work is Geoff's decision, and so is Dropbox as the very last step, probably after many more important features. The order of steps 3 to 6 is suggested. His other waiting feedback (repeating reminders without a due date, edit screen, search) has no place in this order yet. Don't add it on your own.

## 3. Step 1: split the file

**Goal:** the same app, from smaller source files. No change in behavior.

* `app/index.html` is about 4,900 lines: head scripts (1 to 34), CSS (42 to 498), markup, then one script (589 to 4927).
* Suggested layout: `src/` with `head.html`, `styles.css`, `body.html` and the script in parts, cut at the existing section comments. For example:
    * `store/contract.js` (685), `store/mem.js`, `store/folder.js`, `store/onedrive.js` (824), `store/cache.js` (1071), `store/auth-microsoft.js` (1263)
    * `tasks/parse.js` (1294), `tasks/remind.js` (1351), `tasks/helpers.js` (1609), `tasks/repeat.js` (3010), `tasks/trash.js` (1883)
    * `sync/load-save.js` (1670), `sync/poll.js` (2026)
    * `ui/list.js` (2116), `ui/list-popups.js` (2342), `ui/drag.js` (2694), `ui/editor.js` (3437), `ui/reminders.js` (3690 to 4295), `ui/settings.js` (4474), `boot.js` (4675 on)
* A build script joins them in a fixed order into `app/index.html`. Suggested: `tools/build.py`, plain Python with no packages, since the repo's tools are already Python.
    * **Plain joining, not ES modules or a bundler.** Everything stays in one script scope, as now, so nothing has to be rewired in this step. Browsers don't load separate module files from disk.
    * Write LF line endings on every system, so Windows and GitHub produce the same bytes.
* **Keep committing the built `app/index.html`.** GitHub Pages serves it straight from `main`, and `tools/make_work_pack.py` and the tests read it. Put a "generated, edit src/" comment at the top, after the doctype.
* Add a check to the test run and to `web-tests.yml`: rebuilding must give exactly the committed page. Add `src/**` and `tools/build.py` to that workflow's `paths`.
* `tools/make_work_pack.py` reads `BUILD` from `app/index.html`; keep that working. Update the work-pack templates and `CLAUDE.md`'s code map so that both Claudes edit `src/`, never the built page.

**Done when:** the first joined page is byte for byte the old `app/index.html`, apart from the "generated" comment and `BUILD`; the full suite passes, served and from disk.

## 4. Step 2: OneDrive in its own module

**Goal:** adding a provider later means writing one new module and changing nothing shared. The contract, the list of leaks and the rules are in `redesign-for-multiple-platforms.md`, sections 2 to 4.

* `MemStore`, `FsStore` and `GraphStore` already share the file calls and `caps`. Still to move behind the contract: sign-in and sign-out, settings fields, the folder id, the device-copy scope and the wording (recycle bin, folder gone, status tooltip).
* Shared code checks `caps` and asks the store for its texts. It never checks `store.kind === 'onedrive'`. In 26c that check, or the setting `todo.source`, is at about lines 1244, 2052, 3290, 4132, 4477, 4487, 4631 to 4662, 4679, 4687, 4716 to 4724, 4759 and 4919.
* Keep existing devices working: the same `localStorage` keys, the same IndexedDB copy and scopes, the same sign-in. Nobody should have to sign in again or download everything again.
* HTA Alarms (`android/`, `windows/`) is not part of this step.
* **Open question for Geoff:** can one device use two storage places at once, such as his own folder and a shared family folder? Ask before you settle the contract.

**Done when:** no shared source file names OneDrive, Microsoft or MSAL; all stores pass the same contract tests; an upgrade test shows that an existing device copy and settings still work.

## 5. Step 3: SQLite trial

**Goal:** find out whether SQL can drive the list, before anything depends on it.

* **Geoff:** real SQL with SQLite as the engine, no homemade SQL parser. The task files stay the source of truth. The index is built on each device and can always be thrown away and rebuilt.
* Suggested: build the database **in memory** from the tasks already loaded (`S.tasks`) and update it when a task changes. Don't store it on the device yet, and never put it in OneDrive.
* SQLite decides only **which tasks show and in what order**. `S.tasks`, the editor, saving, repeats and reminders stay as they are.
* Engine: compare the official `@sqlite.org/sqlite-wasm` with `sql.js`. The engine file is about 690 to 910 KB (340 to 415 KB compressed). Keep it in `app/vendor/` with its license.
    * It has to load from disk and with the Network lock on, so it can't be fetched. Suggested: embed it as base64 in a script file. The lock's policy has no script rule, so this should work, but **it hasn't been tested**. Workers are blocked by the lock.
* Suggested schema, written down for people and AI:
    * `tasks`: `id, title, body, folder, status, parent, "order", due, remind, repeat, completed, main_date`. `main_date` and `remind` (the one that counts) come from the existing `mainDate()` and `remindCount()`, so the date rules are never rewritten in SQL.
    * `tags`: `task_id, tag`.
    * Make today's **local** date easy to use, for example a `:today` value or a small SQL function. `date('now')` is UTC and gives tomorrow in the evening where Geoff lives.
* Compare against today's `render()` and `renderToday()` on made-up tasks: every folder, each sort (Manual, Date, Tags), the tag filter, Show done, archived, search, two copies with one id, and a parent that shows only because its subtask matches (`rowShown`). The ids and their order must match.
* Measure at 1,000, 5,000 and 10,000 tasks with `tests/stress.py`: load the engine, fill the index, query, draw. A rough run outside a browser took 114 ms to fill 10,000 tasks and 3 ms to query; plain JavaScript took 0.7 ms. **So the gain is flexibility, not speed.** Redrawing the whole list is the slow part, and this doesn't fix it.

**Done when:** the results match, and a short report gives Geoff the timings, the added size and whether it runs on his phone, from disk and with the lock on. **Then stop and let him decide whether to go on.**

## 6. Step 4: query files and the dropdown

**Geoff:**
* The folder dropdown becomes a dropdown for choosing which query displays the list.
* Each query is its own `.sql` file, and the file name is the name in the dropdown.
* The files stay in sync across his devices. He expects many changes at first and few later.
* He's fine with losing the quick one-tag or one-folder filter.
* New tasks get their folder and reminder date from the two buttons next to the add box (`#qa-list`, the **folder button**, and `#qa-date`, the **date button**), not from the query.

**Suggested:**
* Keep the files in `_queries` inside the task folder. Sync them like tasks: same change check, same `If-Match` saving, same device copy, same "changed elsewhere" warning.
    * OneDrive's change list already covers that folder, but `isStorePath()` (708) drops the files. `list()` in the OneDrive and PC folder stores skips folders that start with `_`, so those need a change too. `folders()` must still not show `_queries` as a task folder.
    * Older HTA versions and HTA Alarms ignore folders that start with `_`. Confirm with a test.
    * Don't put queries in `S.tasks`.
* Names follow the folder name rules, because they are file names on Windows too.
* Starter queries: one per folder, Planner (today's Today view) and "All open tasks". "All open tasks" is built in and can't be deleted, so a task can never be hidden by accident. Create files only after Geoff agrees to the list, and never overwrite one he changed.
* Planner needs its sections (Upcoming, Today, Overdue). Suggested: an optional `section` column makes the headings.
* HTA decides how subtasks sit under their parents; the query only picks and sorts.
* Dragging by hand works only when the query sorts by `order`. Otherwise say why it's off.
* Show the folder and date buttons for every query (26c shows them only in Today). Remember the last folder per query. If a new task doesn't match the query on screen, keep it in view until he switches, and say which folder it went to.
* Only a single `SELECT`, with writes, `ATTACH` and `PRAGMA` refused. A query with an error, or one that runs too long, shows a clear message and leaves the last good list on screen. Treat query files as untrusted input, like task files: escape everything they return.
* Update `docs/task-folder-README.md` (the master) to allow `_queries/*.sql`, list the columns and give examples. Geoff recopies it to his folder. Update `tools/check_tasks.py` and the "Task file contract" in `CLAUDE.md` too, with an R2-23 impact note (rule 15).

**Done when:** a query added, changed, renamed or deleted on one device shows up on another, on all three stores; two devices editing one query get the conflict warning; the starter queries match today's views.

## 7. Step 5: query editor and the folder button

**Geoff:**
* A very simple editor in HTA to create, edit and delete queries.
* SQL queries **completely replace** the filter and sort popups.
* The **folder button** at the bottom right does two jobs: it chooses the folder for new tasks, and the same button opens the UI for creating new folders and deleting existing ones.

**Suggested:**
* Editor: a name, a text box, Save and Delete. Save runs the query first: with a mistake it shows the error and saves nothing. Deleting moves the file to HTA's trash, with Undo. It must be usable on the phone, where he spends about three quarters of his time.
* The folder button's popup is today's `listPicker()` (3326), with its open-task counts: tap a folder to use it for new tasks, a pencil for rename or delete, "+ New folder" at the bottom (`addListDialog()`, `renameListDialog()`). Keep the rule that only an empty folder can be deleted. A new folder is chosen right away, and HTA offers to create a matching query.
* Remove the folder dropdown and the filter and sort popups **last**, once the starter queries cover them. Go through sections 4 and 5 of `list-view.md` and show that a query can do each item there.

**Done when:** he can add, change and delete queries and folders on the phone and the PC without the old dropdown or popups, and nothing those did is lost without him knowing.

## 8. Step 6: finish the sync engine

Saving while offline, handled once for every store, and the "Changed elsewhere" fix. Query files get the same treatment as tasks. Details: `redesign-for-multiple-platforms.md` step 3, and in the same feedback folder `refresh-tasks.md` ("Saving and Sharing", section 1) and `high-volume-stress-test.md` (section 3).

This step can lose data if it goes wrong, so write the design and a test plan first and get Geoff's yes. Include offline edits to one task on two devices, and Done on a repeating task on both.

## 9. Step 7: Dropbox

**Don't start this.** Geoff wants it last. Until then it's only the yardstick for step 2: would Dropbox fit the contract without changing shared code?

## 10. After each step

1. Run the full suite. Look at the phone and PC screenshots. Review your own diff.
2. Write `docs/briefs/r4-N-report.md`: what's built, what differs from this brief and why, test results, what you couldn't check, and open questions.
3. Give Geoff **short, numbered test steps, one device at a time**, in `HTA-Test`. Set up the test tasks for him with clearly different names, so he only has to do the actions.
4. Update `HANDOFF.md`, `CLAUDE.md` (code map) and the round 4 spec in the same commit.
5. Merge to `main` only on his yes. Before a build goes to work, he needs a new work pack.
