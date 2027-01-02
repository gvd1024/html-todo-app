# HTML-ToDo-App — Round 4 Spec

| Field | Value |
|---|---|
| **App** | HTML-ToDo-App (`app/index.html`) |
| **Baseline** | v0.2.0-dev, build 2026-12-26c, data format 6 (`main` at `f78232f`) |
| **Theme** | Split the app into modules first, then let SQL queries drive the list view |
| **Spec status** | **R4-1 is released (2027-01-01, build 2027-01-01a); R4-9 is on `main`; R4-8 is released (2027-01-01, build 2027-01-01b); R4-12 is released (2027-01-01, build 2027-01-01d); R4-2 is released (2027-01-01, build 2027-01-01e), phone check still to come.** Nothing else is approved for build yet. Geoff picks each step; each one is built, tested by him and released on its own |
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
- **Every change fits the modular, easy-to-read source layout** (rule 17, R4-9).
- One code path for every store (rule 13). The store suite runs on all three.

## Summary

| # | Item | Status | Visible to Geoff? | Needed from Geoff before it starts |
|---|---|---|---|---|
| R4-1 | Split the page into modules, joined by a build script | **Verified**, released 2027-01-01 (build 2027-01-01a) | no | Nothing, done |
| R4-8 | Done without the "Changed elsewhere" box | **Verified**, released 2027-01-01 (build 2027-01-01b) | yes | Nothing, done |
| R4-12 | Show that Done worked on a repeating task | **Verified**, released 2027-01-01 (build 2027-01-01d) | yes | Nothing, done |
| R4-2 | OneDrive in its own module | **Built**, released 2027-01-01 (build 2027-01-01e), tested on the PC | no | A quick look on his phone |
| R4-9 | Clearer source folders (**before R4-8**) | **Verified**, on `main` since 2027-01-01 (page unchanged) | no | Nothing, done |
| R4-10 | **HTA No Cloud Service**: a version without cloud code | **Parked: a later round** | later | Don't start |
| R4-11 | One-page summary for IT | **Parked** with R4-10 | later | Don't start |
| R4-3 | SQLite trial | **Verified** 2027-01-01, a separate trial (no change to the app); works on his phone | no | Does R4-4 go ahead? |
| R4-4 | Query files and the query dropdown | Open | yes | His decision after R4-3, and the list of starter queries (Q3) |
| R4-5 | Query editor and the folder button | Open | yes | Go-ahead |
| R4-6 | Finish the sync engine | Open | yes | A yes to the design and test plan, before any code |
| R4-7 | Dropbox | **Parked: last** | later | Don't start |

**Order:** restructuring first, R4-9 before R4-8, R4-8 before R4-2, and Dropbox last are Geoff's decisions. The rest is **(suggested)**: R4-3 to R4-6 in that order. R4-10 and R4-11 wait for a later round (Geoff, 2027-01-01).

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

**Decided: A (Geoff, 2027-01-01).** It is the smallest safe step, and B stays possible later.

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

**Built, tested by Geoff and released (2027-01-01, build 2027-01-01a).** `tools/build.py`, 50 files in `src/`, test group `build`. Details: `docs/briefs/r4-1-report.md`. Choices made while building **(choices)**:
- One `src/page.html` with `@include` lines instead of `head.html` and `body.html`: the order of the files is in one place, and no file holds half a tag.
- More and smaller files than the brief's list, cut where the topic changes.
- The "generated" note carries a checksum, so a build stops when someone edited the built page by hand instead of dropping those edits.

---

## R4-8 — Done without the "Changed elsewhere" box
**Comes right after R4-1** (Geoff, 2027-01-01). The number only follows the brief's steps, R4-1 to R4-7.

**Asked (Geoff, "Saving and Sharing", section 1):** no "Changed elsewhere" box after an ordinary Dismiss or Snooze.

**What happened:** HTA on the PC loaded a daily task and its subtask at 10:41. At 10:48 he dismissed the subtask's reminder in HTA Alarms. At 10:50 he pressed Done on the daily task in HTA, and the box came up for the subtask. He didn't know what to pick.

**Problem:** the box protects against overwriting, but here nothing really clashes, and every answer is wrong:
- The main task is saved first (`saveMany`), so it has already moved to its next date when the box appears for the subtask.
- **Use their version** and **Keep both** leave the task half done, with no Undo. Keep both also adds a copy of the subtask.
- **Overwrite with mine** finishes Done but drops the other change. Harmless for a Dismiss, not for edited notes.

Checking for changes more often doesn't fix it: HTA doesn't check while its window is hidden, and OneDrive needs time to sync.

### Options
- **A. On a refused save, read the newest version, apply only this action's change to it, and save once more (chosen).**
    - *Pros:* no extra request in the normal case; `remindEdit` already works this way.
    - *Cons:* each action has to be written as a change to a task instead of a whole new version of it.
- **B. Read every file again before each Done.** *Pros:* simple. *Cons:* slower every time, and a change can still land in between.
- **C. Merge every save field by field, the editor included.** *Pros:* covers everything. *Cons:* much larger, and notes edited in two places still need a person. Part of R4-6.

### Scope
- **Included:** Done and its Undo everywhere in HTA (`setDone`, `recycleTask`, `copyTask`), and date and tag changes from the list (`saveField`).
- **Left for R4-6:** dragging, moving between folders, the editor, and saving offline.

### Rules
- **Done changes only what Done changes:** status, completed date, due date, reminders and check marks. Notes, title, tags and a new reminder time from elsewhere are kept.
- **Never done twice.** If the main task's status or due date isn't what Done started from, HTA stops, shows the new version and says so. The person taps Done again if it's still needed.
- **Never half done.** If a file still can't be saved after the second try, the files already written go back, and HTA says that nothing was marked done.
- **Undo** returns to the newest version from just before Done, not to the older copy HTA had in memory.
- **A subtask deleted elsewhere** is skipped **(suggested)**. If the main task was deleted, HTA stops and says so.
- **New open subtasks or unchecked lines on a one-time task** that showed none before: HTA stops and asks the usual "Check all / Check only this" **(suggested)**.
- **Dates and tags from the list:** the new value is applied to the newest version, in one write. If that same field was also changed elsewhere, the last tap wins, and Undo brings the other value back **(suggested)**.
- **The box stays** where a person really has to choose, such as the same notes edited in two places.

### Acceptance
- A Dismiss, a Snooze or a notes edit made elsewhere, then Done in HTA before it refreshes: no box, and both changes are in the file.
- Tested for one-time, repeating, "keep copies" and with subtasks, each with Undo, on all three stores.
- Done on the same repeating task on two devices moves it forward once.
- A save that fails halfway leaves every file as it was before Done.
- A date or tag change from the list after an edit elsewhere: no box, and the edit is kept.
- Every write still uses `If-Match`.

**R2-23 impact:** none on the data. "Read, apply the change, write with `If-Match`" is also the pattern the connector's own tools need.

**Built, tested by Geoff and released (2027-01-01, build 2027-01-01b).** One new file, `src/saving/save-action.js`; details and limits in `docs/briefs/r4-8-report.md`. The three **(suggested)** rules are built as written. Choices made while building **(choices)**:
- **Marking a task Active** from the list works the same way; it used the same saving code.
- **"Keep copies" has the same question** as a one-time task when new open subtasks or lines turn up.
- **Done that became a different Done stops too:** if the repeat was changed elsewhere.
- **A task moved to another folder elsewhere** is found there, and Done goes on.
- **A second tap on a repeating task** while the first is still being saved does nothing, so it can't move two dates.
- **If the connection drops halfway,** the first file can't be put back either. HTA then names it: "Only partly saved".
- **A moved reminder that was dismissed or snoozed elsewhere** counts as the same reminder if it's on the same day.

---

## R4-12 — Show that Done worked on a repeating task
**Asked (Geoff, 2027-01-01, while testing R4-8):** "i didn't understand that clicking the "Daily walk" would keep the task right where it was and just change the due dates. so I thought i did something wrong and clicked it again then clicked undo at some point". He agreed to add this idea to the spec.

**Problem:** in a folder view, a repeating task stays where it is after Done. Its checkbox is empty again at once, because the task is open for the next date. The only signs are the changed date and the Undo bar ("next: …"), which goes away after 5 seconds. So it looks as if nothing happened, and a second click moves the task one more date.

### Options
- **A. Show it on the row.** The checkbox shows a checkmark for about 1.5 seconds and the new date is highlighted, then the row looks normal again.
    - *Pros:* the answer is where the person is looking; nothing moves.
    - *Cons:* the checkmark is only for show, since the file already says open.
- **B. A, and a second click during that time does nothing (suggested).**
    - *Pros:* also prevents the accidental second Done.
    - *Cons:* someone who really wants to skip two dates has to wait a moment.
- **C. Only keep the Undo bar longer.**
    - *Pros:* the smallest change.
    - *Cons:* it's at the bottom of the screen, and he missed it twice today.

### Implementation notes (suggested)
- Screen only: nothing extra is saved, and the task file is the same as today.
- The same for "keep copies" tasks, where the finished original disappears (unless done tasks are shown) and a new copy takes its place.
- Subtasks that roll on together with the task are highlighted too.
- In the Today view the task leaves the Today section. Decide whether it shows the checkmark first and then moves.
- If Done can't be saved, the checkmark goes away with the message (R4-8).
- With "reduce motion" set on the device: no animation, only the checkmark and the color.

### Acceptance
- After one click on a repeating task, the checkmark and the new date are clearly visible without looking at the bottom of the screen.
- Two quick clicks move the task one date.
- Phone and PC, folder and Today views, all three stores.

**R2-23 impact:** none.

**Built, tested by Geoff and released (2027-01-01, build 2027-01-01d): option B.** New file `src/screens/list/done-mark.js`, test group `r412`; 1615 tests passed on Geoff's PC. Nothing about saving changed, so the new tests run on the test OneDrive only. **How long: half a second** (Geoff, 2027-01-01, after testing 1.5 seconds: too long), or until the task is saved if that takes longer. He tested that and likes it. It's one number, `DONE_SHOWN_MS`. The second click is ignored for the same time, or until the task is saved. Choices made while building **(choices)**:
- **Today view and sort by Date:** the row stays where it was, with the checkmark and the new date, and moves when the checkmark goes.
- **Subtasks that moved along** get the highlighted date but no checkmark, because they weren't ticked off themselves.
- **"Keep copies":** the new copy shows the checkmark, in the place of the finished original.
- **A slow connection:** the checkmark stays until the task is saved. If it can't be saved, it goes at once and the old date is back.
- **Undo** takes the checkmark away at once.

---

## R4-2 — OneDrive in its own module
**Asked (Geoff, 2026-12-30):** see R4-1. Adding a provider later should mean writing one new module and changing nothing shared.

**Problem:** `MemStore`, `FsStore` and `GraphStore` share the file calls and `caps`, but shared code still checks `store.kind === 'onedrive'` or the setting `todo.source`, and holds Microsoft sign-in, settings fields and OneDrive wording. Counted on build 2027-01-01a: besides its own two files, 18 source files mention OneDrive, Microsoft or the sign-in, some only in a comment.

### Implementation notes
- **Moves behind the contract:** sign-in and sign-out, settings fields, the folder id, the device-copy scope, and the wording (recycle bin, folder gone, status tooltip). The same for the PC folder and the demo data.
- **Everything OneDrive goes into `src/storage/onedrive/`** (R4-9), including the sign-in script at the top of `page.html`. The build can then leave it out (R4-10).
- Shared code checks `caps` and asks the store for its texts.
- **Composition (rule 16):** each store is a separate piece with the same interface. What two services have in common goes into helpers they call, not into a base class.
- **Existing devices keep working:** the same `localStorage` keys, the same IndexedDB copy and scopes, the same sign-in.
- HTA Alarms is not part of this step.

### Two storage places at once (Q2): answered, B
**Geoff, 2027-01-01:** "I do eventually plan to modify it so (when using onedrive and possibly other cloud drives), we can have a family shared folder that contains things like a shopping list, etc. but for the "HTA No Cloud" version I will use at work, there is no need to handle shared folders / files."

So the contract leaves room for a shared family folder, in cloud storage only, and HTA opens one place for now. The family folder itself is a later round and needs its own design first (ids, moving tasks between places, Today and reminders across places, who may change what). HTA No Cloud Service (R4-10) never needs it.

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
- No source file outside `src/storage/onedrive/` names OneDrive, Microsoft or MSAL, apart from the `@include` lines.
- A build without that folder starts and works with a PC folder.
- All stores pass the same contract tests.
- An upgrade test shows that an existing device copy and existing settings still work: no new sign-in, no full download.

**R2-23 impact:** none on the data. Keep the Graph calls plain (rule 15).

**Built, tested by Geoff on the PC (real sign-in and sign-out included) and released (2027-01-01, build 2027-01-01e).** His phone check comes after the release, because a phone can only open the live version. What changed, the choices and what isn't checked yet: `docs/briefs/r4-2-report.md`.

---

## R4-9 — Clearer source folders
**Asked (Geoff, 2027-01-01):** "is there any way you would suggest we change the file folder structure to make it easier for a human to understand the code structure? how about putting any onedrive specific code/files in a onedrive folder?" The reason: approval for the work PC is easier to get with "few simple easy to understand files".

**Problem:** `src/ui/` holds 26 files in one folder, and OneDrive's files sit between the shared ones. Someone new can't see where to start.

### Options
- **A. Plain folder names, grouped by what a person sees (suggested).** Layout below.
    - *Pros:* only files move. The joined page stays the same, so it can be checked byte for byte.
    - *Cons:* file paths in the docs and the code map change once more.
- **B. Keep today's folders and add a README.**
    - *Pros:* almost no work.
    - *Cons:* `ui/` stays a long list, and OneDrive stays mixed in.
- **C. Fewer, bigger files.**
    - *Pros:* a shorter list.
    - *Cons:* undoes R4-1; long files are harder to review.

### Layout (suggested)

| Folder | What it does | Files today |
|---|---|---|
| `src/` | The page and its styles, plus `README.md`: one page on what each folder does and where to start reading | `page.html`, `styles.css` |
| `startup/` | Basic settings, opening the app, links that open a task | `setup`, `start`, `boot`, `links` |
| `tasks/` | The rules: reading a task file, dates, repeats, reminders, tags, Done, trash | `parse`, `line-edit`, `helpers`, `repeat`, `remind`, `tags`, `done`, `trash` |
| `saving/` | Loading, saving, checking for changes, "Changed elsewhere" | `load-save`, `poll`, `conflict` |
| `storage/shared/` | What every storage type must be able to do, and the device copy | `contract`, `cache`, `scope` |
| `storage/pc-folder/` | Files on the C drive | `folder` |
| `storage/onedrive/` | Everything Microsoft, sign-in included | `onedrive`, `auth-microsoft` |
| `storage/demo/` | Sample data | `mem`, `sample-data` |
| `screens/list/` | The list and its buttons, popups and gestures | `list`, `list-popups`, `list-gestures`, `drag`, `list-actions`, `row-menu`, `undo-bar`, `folders`, `quick-add`, `status-icon` |
| `screens/editor/` | The task editor | `editor`, `editor-fields`, `editor-tags`, `editor-reminders`, `editor-save`, `status-button`, `date-picker`, `drafts`, `rename-file`, `promote-demote` |
| `screens/dialogs/` | Everything that opens on top | `modal`, `app-menu`, `settings`, `recently-deleted`, `reminder-popup` |

### Implementation notes (suggested)
- **Its own step, before R4-8** (Geoff, 2027-01-01), so that everything after it goes straight into its final place. Only files move; no code changes.
- The running order stays in `page.html`, so moving a file doesn't change when it runs.
- Each file should start with one or two plain sentences: what it does and who uses it. That changes the page, so it isn't part of this step. Do it when a later step works on a file; `src/README.md` covers all of them until then.
- **Library files:** the two Microsoft files move to `app/vendor/onedrive/`. That belongs to R4-2, because the page then loads them from a new address. Check that a page still cached on a device keeps working.
- Update the code map in `CLAUDE.md` and the example in `docs/work-pack/CLAUDE.template.md`.

### Acceptance
- After the move alone, the built page is byte for byte the same, apart from `BUILD` and the check number.
- `src/README.md` names every folder and file, and the `build` test fails when one is missing from it.

**Built and merged (2027-01-01).** 40 of the 48 script files moved; the 8 in `tasks/` stayed; the layout is the one above. The built page is byte for byte the live one, so `BUILD` stays 2027-01-01a and devices get nothing new. `app/vendor/` is unchanged (R4-2).

**R2-23 impact:** none.

---

## R4-10 — HTA No Cloud Service: a version without cloud code
**Parked (Geoff, 2027-01-01):** not until a later round. The design below is kept for then. Until then, every change has to leave it possible (rule 17).

**Name:** "HTA No Cloud Service" (Geoff, 2027-01-01). It shows at the top of the app, on the browser tab, in the download's file name and in the IT summary.

**Asked (Geoff, 2027-01-01):** for work, "lets assume I don't use any cloud file storage and rely exclusively on the files saved on the local pc C drive". It should be easy to get approved.

**Problem:** HTA already works fully from a folder on the C drive. But the page also contains OneDrive code and a Microsoft sign-in, so a reviewer has to take our word that they aren't used.

**Checked on 2027-01-01, build 2027-01-01a:** five files are enough (about 1.2 MB): `index.html`, `js-yaml.min.js`, `toastui-editor-all.min.js`, `toastui-editor.css`, `toastui-editor-dark.css`. With the Network lock on, HTA opened from disk, edited a task and marked one done. Saving to a folder worked in the browser's test storage. **Not checked:** a real `C:\` folder on the work PC.

### Options
- **A. A second page from the same source files (suggested).** The build script leaves out `storage/onedrive/` and the Microsoft files.
    - *Pros:* a reviewer can see that there's no cloud code; one set of source files; fixes reach both versions.
    - *Cons:* two pages to test; needs R4-2 first.
- **B. The normal page with the Network lock on.**
    - *Pros:* works today, nothing to build.
    - *Cons:* the OneDrive code is still inside, and the lock is a setting that can be switched off.
- **C. A separate, smaller app.**
    - *Pros:* the least code to review.
    - *Cons:* two apps to maintain, which goes against one code path (rule 13).

### Implementation notes (suggested)
- **The build script picks the storage types for each version.** No shared file asks "am I the No Cloud Service version?". That is why R4-2 comes first: today 18 shared files mention OneDrive or the sign-in.
- **Network lock always on:** written into the page, with no switch in Settings. The browser then blocks every connection.
- **Settings** offer only a PC folder and the demo data. A first start opens with "Open a local folder…".
- **Google Analytics:** the notes editor library contains its address. HTA turns it off and the lock blocks it, but a scan could flag it. Build the library from its published source with that part removed, using a script in the repository so anyone can repeat it. This also settles F3 in `SECURITY-REVIEW.md`.
- **The notes editor is old:** its last release was in February 2023 (F3). A reviewer may ask. Replacing it is a separate, larger decision and isn't part of this step.
- **License texts** of the libraries go into the download, plus HTA's own license (Q6).
- **Download:** a small zip with the five files, the licenses and the IT summary (R4-11). It contains no task data and none of the HTA Alarms code, which one virus scanner on the home PC objects to. It must not replace the work pack as GitHub's "latest" release, because the work pack link depends on that.
- **The same data format,** so the same task folder opens in both versions.
- **Limits to state plainly:** reminders pop up only while HTA is open; Chrome or Edge only; a click on Reconnect may be needed at each start; with no cloud storage, the folder needs its own backup.

### Acceptance
- The built page has no OneDrive, Microsoft or sign-in code, and none of our code makes a network request. A test searches for it and fails if it comes back.
- No Google Analytics address in any file.
- A test records every network request while tasks are created, edited, moved, completed, restored and deleted: none leaves the PC.
- The store suite and the list, editor, repeat and reminder tests pass on this version too, opened from disk.
- Geoff tests it with a made-up folder on the C drive at home before it goes to work.

**R2-23 impact:** none on the data.

---

## R4-11 — One-page summary for IT
**Parked with R4-10,** because it describes that version.

**Asked (Geoff, 2027-01-01):** something that makes HTA easy to explain when he asks for approval.

**Problem:** the facts exist, but in long technical documents (`SECURITY-REVIEW.md`, this spec) that also cover OneDrive.

### Options
- **A. One page in Markdown, in the download and on GitHub (suggested).** *Pros:* one source, easy to keep up to date. *Cons:* plain looks.
- **B. A PDF or Word file.** *Pros:* looks familiar. *Cons:* goes out of date; can be made from A when he needs it.
- **C. Send `SECURITY-REVIEW.md` as it is.** *Pros:* no work. *Cons:* long, and mostly about OneDrive, which HTA No Cloud Service doesn't have.

### Contents (suggested)
1. **What it is:** a personal task list. One web page opened from the C drive. No installation, no administrator rights, no server.
2. **Where the data is:** plain text files in one folder the user picks.
3. **What it can't do:** connect to anything, or open folders the user didn't pick. For each point, how to check it.
4. **What's in it:** the five files, the libraries with version, license and checksum.
5. **Known limits:** the notes editor's age, no backup of its own, reminders only while it's open.
6. **How updates arrive:** a new download that can be reviewed again. Nothing updates itself.
7. **Where the source code is,** and how to rebuild the page and compare it.

### Rules
- **Written after R4-10 is built,** and only from what its tests show. No claim without a way to check it.
- No employer name, work paths or work examples (rule 12).
- It doesn't say that HTA is approved or certified by anyone.
- Using Claude Code on the work PC is a separate approval. The summary covers only the app.

### Acceptance
- It fits on one printed page, and someone who has never seen HTA understands it.
- Every claim has a test or a check behind it.
- Checksums and versions are filled in by the build, not by hand.

**R2-23 impact:** none.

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

**Built (2027-01-01, branch `r4-3-sqlite-trial`).** Kept outside the app, in `trial/sqlite/`, so nothing changes for Geoff; the engine moves to `app/vendor/` only if R4-4 goes ahead. Result: SQL gives exactly today's lists (23,040 compared), and the official engine is the one to use. Numbers, and six points for R4-4: `docs/briefs/r4-3-report.md`. On his phone it works too: about 0.2 s once at the start with 1,000 tasks, then at most 0.02 s per list.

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
**Asked (Geoff):** "And what if I am offline, any way to temporarily save changes til back online?" Also: whatever is on the screen is updated first. (The "Changed elsewhere" box after Done moved to R4-8.)

**Problem:** offline, HTA shows its saved copy but refuses changes.

### Implementation notes (suggested)
- **Saving offline** is handled once, for every store. Query files get the same treatment as tasks.
- **Builds on R4-8:** changes waiting to be sent are applied to the newest version in the same way. Dragging, moving between folders and the editor get that treatment here.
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
- **A later round for the HTA Alarms apps (Geoff, 2027-01-01).** Round 4 doesn't touch them.
    - **Show that Done is being saved (phone).** Done closes the popup only once the task is saved, after at least five requests to OneDrive, and nothing shows meanwhile. A second tap can then say "already changed elsewhere". Dismiss, Snooze and Reschedule close at once, so only Done needs this. Proposed by Claude, not decided: "Saving…" with a spinner and that reminder's buttons off; after about 10 seconds "Still trying, the connection is slow"; after a failure the buttons come back and the reason stays on the popup. The same for Done from the notification and from the app's own list. Not proposed: closing at once (a failed save could go unnoticed) or skipping the check before Done (it could miss a new subtask).
    - **Candidates for the same round (suggested), from "Reminders and Alarms":** Done on repeating tasks inside the alarm apps; repeating reminders without a due date (also changes HTA and the file format, and belongs before or with the previous one); never speaking on Windows.
- **Fixed reminders on repeating tasks (a later round; Geoff, 2027-01-01).** Done removes a fixed reminder from a repeating task without saying so (R3-2 works as designed, but it surprised him). Proposed by Claude, not decided:
    - A note in the editor under a fixed reminder on a repeating task or its subtasks: "Rings once. Done removes it."
    - A button next to it that keeps the same day and time but ties it to the due date, and names the result ("Repeat: 2 days before due, 5:00 PM"). A subtask without a due date needs one first.
    - The Undo bar after Done mentions a removed one-time reminder.
    - New reminders on a subtask that has a due date start relative, as on the repeating task itself.

## Open questions for Geoff

| # | Item | Question | When |
|---|---|---|---|
| Q2 | R4-2 | Can one device use two storage places at once? **Answered 2027-01-01: B.** Room for a shared family folder later, cloud storage only; HTA No Cloud Service doesn't need it | Done |
| Q6 | R4-10 | Which license does HTA get? It has none today, so by default nobody else has permission to use or copy it. Suggested: MIT, like the libraries. It also lets anyone reuse the code, which matters if he wants to sell HTA later | Before R4-10, in a later round |
| Q3 | R4-4 | Which starter queries? | Before R4-4 |
| Q4 | R4-4 | Move the line that collapses Upcoming to right above Today, as part of Planner? | Before R4-4 |

## Decision log

| Date | Item | Decision | Notes |
|---|---|---|---|
| 2027-01-01 | R4-3 | Go-ahead ("lets work on the next item in round 4") | A trial only; R4-4 waits for his decision |
| 2027-01-01 | R4-3 | The test page works on his phone | |
| 2027-01-01 | R4-2 | Released after his PC test | Phone check still to come |
| 2027-01-01 | R4-2 | Q2: a shared family folder (a shopping list, etc.) is planned for later, with OneDrive and maybe other cloud drives. HTA No Cloud Service doesn't need shared folders. So R4-2 is built as B | The family folder itself: a later round, own design first |
| 2027-01-01 | R4-2 | Approved for build, after R4-12 is live | |
| 2027-01-01 | R4-12 | The checkmark shows for half a second, or until the task is saved if that takes longer | He likes that it waits for the save. His test passed |
| 2027-01-01 | R4-12 | Approved for build: option B, right after R4-8 and before R4-2 | |
| 2027-01-01 | R4-8 | Released after his PC test | |
| 2027-01-01 | R4-12 | Idea added: show on the row that Done worked on a repeating task | Not approved for build |
| 2027-01-01 | R4-8 | Approved for build, with the three suggested rules as written | |
| 2027-01-01 | R4-9 | Approved for build: the suggested layout, before R4-8 | |
| 2027-01-01 | R4-10 | Put off to a later round; R4-11 waits with it | R4-11 waiting too is Claude's reading |
| 2027-01-01 | All | Every change from now on fits the modular, easy-to-read source layout | CLAUDE.md rule 17 |
| 2027-01-01 | R4-10 | The version without cloud code is called "HTA No Cloud Service" (Q5) | |
| 2027-01-01 | R4-9, R4-10, R4-11 | Added to this round: clearer source folders with one for OneDrive, a PC only version, a summary for IT | Not approved for build; the details are Claude's suggestions |
| 2027-01-01 | R4-1 | Approved for build: option A, plain joining with a script (Q1); released the same day after his PC test | |
| 2027-01-01 | All | Code is reused through composition, not inheritance, unless there's a reason to deviate | CLAUDE.md rule 16; matters most for R4-2 |
| 2027-01-01 | R4-8 | Added right after R4-1: Done, and date and tag changes from the list, read the newest version and save again instead of showing the box | Taken out of R4-6 |
| 2027-01-01 | HTA Alarms | Showing that Done is being saved waits for a round that focuses on the alarm apps; round 4 doesn't touch them | |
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
- 2027-01-01 — v21: R4-3 verified on his phone.
- 2027-01-01 — v20: R4-3 built as a separate trial.
- 2027-01-01 — v19: R4-2 released.
- 2027-01-01 — v18: R4-2 built on a branch.
- 2027-01-01 — v17: Q2 answered (B; a shared family folder later, cloud storage only).
- 2027-01-01 — v16: R4-12 released; R4-2 approved for build.
- 2027-01-01 — v15: R4-12 shows for half a second.
- 2027-01-01 — v14: R4-12 built on a branch.
- 2027-01-01 — v13: R4-8 released; R4-12 approved for build.
- 2027-01-01 — v12: R4-12 added from the R4-8 test; Geoff's R4-8 test passed.
- 2027-01-01 — v11: R4-9 merged; R4-8 approved and built on a branch.
- 2027-01-01 — v10: R4-9 approved, moved before R4-8 and built on a branch.
- 2027-01-01 — v9: R4-10 and R4-11 put off to a later round; every change has to fit the source layout (rule 17).
- 2027-01-01 — v8: R4-10 is named "HTA No Cloud Service".
- 2027-01-01 — v7: R4-9 (source folders), R4-10 (PC only version) and R4-11 (summary for IT) added; R4-2 now puts everything OneDrive in one folder.
- 2027-01-01 — v6: R4-1 released.
- 2027-01-01 — v5: R4-1 approved and built on a branch; composition over inheritance decided.
- 2027-01-01 — v4: showing that Done is being saved on the phone put off to a later HTA Alarms round.
- 2027-01-01 — v3: R4-8 added, to be built right after R4-1.
- 2027-01-01 — v2: the warning about fixed reminders on repeating tasks put off to a later round.
- 2027-01-01 — v1: written from the brief `docs/briefs/r4-build.md` and the two feedback tasks. Nothing approved for build.
