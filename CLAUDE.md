# CLAUDE.md — HTML-ToDo-App project

Claude Code reads this file automatically at the start of every session in this repository. Read `HANDOFF.md` next for the current state.

## What this is
**HTML-ToDo-App** is a personal task app that Geoff and Claude both work on. Every task is one Markdown file with YAML frontmatter. `app/index.html` is a phone-first list view (plus a Today view) over a folder of those files, on phone and PC. Claude edits the same files directly. **Goal (2026-10-19):** eventually replace Super Productivity and Microsoft To Do, with Claude helping manage Geoff's personal and work tasks.

The long-term goal is one board that can open task folders in several places:
- a local folder on the PC
- Google Drive (personal tasks)
- Microsoft OneDrive (personal, then **work** OneDrive for work tasks)

with **full create/read/update/delete from Geoff's Android phone** on the exact same files.

## Working rules (Geoff's standing instructions — follow them strictly)
1. **Don't start a new revision of the app until Geoff explicitly says so.** Discussing, writing specs and pitching options are fine. Changing app code is not, until approved.
2. **Address only the items Geoff names.** Even items marked Decided in the spec aren't built until he names them.
3. **Every feedback round gets a Markdown spec** in `docs/specs/round-N-spec.md`:
   - Number each item (R1-1, R1-2, …).
   - Quote Geoff's wording, restate the problem, and pitch options A/B/C/D with pros and cons, plus a recommendation.
   - Add details as each item is discussed: decision, implementation notes, acceptance criteria.
   - Log every decision in the spec's Decision log, and keep the spec's change history.
   - Statuses: `Open → Discussing → Decided → Approved for build → Built → Verified`.
4. **Specs are Markdown only.** No HTML copies.
5. **Versioning:** app version in `APP_VERSION` (shown in Settings; the header shows `BUILD`, R2-10) plus a separate **data format** (`DATA_FORMAT`, written to `_todo.json`). Released: v0.1.0, v0.1.1 (git tag `v0.1.1`). In progress: **v0.2.0-dev**. Data format 2 added `prefix` and `completed` (statuses open/active/done/archived); **data format 3** (2026-10-20) adds `repeat` and `series`; **data format 4** (R2-5, build 2026-11-08b) = folders: the folder a file is in is its "list", and `list:` is gone; **data format 5** (R2-22, on `main` since 2026-12-21, build 2026-12-21b) adds `remind` and `remind_text`, and a folder's `_todo.json` says 5 only once its first reminder is written. The full R1-6 scheme can follow later.
6. **Geoff reviews before anything is executed.** Propose, wait for approval, then act. He wants detailed technical explanations with honest tradeoffs, and both simple and more complex options. He prefers phased checklists and a casual, direct tone.
7. **Resolve the hardest or most architecturally dependent problems first** (Geoff's design approach). The storage and phone requirements (R1-9, R1-10) come before UI polish.
8. **Verify before saying something doesn't exist.** Geoff has caught wrong "that's not possible" answers before.
9. **Prefer open, swappable, low-lock-in choices** (Geoff's principle). Data stays in plain `.md` and `.json`.
10. **Real data vs. test data.** Preserving the `.md` files is the top priority.
    - **Real tasks:** personal OneDrive folder **`HTML-ToDo-App`** (`C:\Users\gvd10\OneDrive\HTML-ToDo-App` on the home PC). It was the test folder `HTML-ToDo-App-Test` until Geoff renamed it on 2026-10-21; it has been his daily data since the MVP. **Protected:** never touch it unless Geoff asks, and show changes first.
    - **Tests** use the demo store and the fake OneDrive (`tests/fake_graph.py`), never a real folder. If a manual test needs real files, make a separate copy folder (e.g. `HTML-ToDo-App-Test`) first.
    - **Until the MVP runs**, the existing "real" tasks (Google Drive `AI Brain/HTML_ToDo_Files`) aren't important, and Claude may fix or migrate them by hand (Geoff, 2026-10-16).
    - **Once the MVP runs**, Geoff will use the app for real (rapid prototyping in his personal life). From then on, real task files are protected: never touch them unless Geoff asks, and show changes first.
    - `AI Brain/ToDo App/` belongs to a different, older app (Vue plus `server.js`). Don't modify it.
11. **OneDrive is the committed datastore** (personal now, work later; decided 2026-10-16). The architecture lives in `docs/specs/storage-spec.md`.
12. **Public repo hygiene:** never write the employer's name or work folder paths in committed files. Say "work OneDrive" / "work PC".
13. **One code path for every storage mode** (Geoff, 2026-11-11: "I want to minimize situations where there is different code for the onedrive mode vs folder mode"):
    - Fixes and features go in the shared layers: `applyChanges`, `saveTask`, the folder and family rules, trash and restore, `CachedStore`, the UI.
    - A fix one mode needs goes in the shared code if it also works for the others.
    - Connector code (`GraphStore`, `FsStore`, `MemStore`) holds only what that storage truly needs (sign-in, change feed, file handles), behind the shared store interface.
    - When a store-specific change is unavoidable, tell Geoff and explain why.
    - Test changes against every connector (the store suite).
14. **Home ↔ work: two Claude instances, one package** (Geoff, 2026-11-11; details and open problems in round-2 spec R2-21):
    - **Only the home Claude pushes to GitHub.**
    - Either Claude may change code, apps and docs. Every change is documented in the package's hand-off `.md` and `docs/coordination/LOG.md`.
    - **How things travel** (2026-11-12: the work email quarantined the zip, so email attachments are out):
        - **Home → work:** this Claude publishes the pack as a **GitHub release** (`make_work_pack.py --release`). Geoff downloads it at work from `https://github.com/gvd1024/html-todo-app/releases/latest` and extracts it into `C:\HTA` (giving `C:\HTA\App`).
        - **Work → home:** plain text in an **email body** (feedback entries, code changes as diffs or `=== FILE: path ===` blocks), framed by `HTA to home: …` and `END HTA`. Geoff pastes it here, and this Claude applies, tests and commits it.
        - Never work around the work email filter (renamed or encrypted zips).
    - **Nothing that travels contains data** (task files, `_todo.json`, `.trash`, `private/`, backups, logs).
    - **The work Claude never uses real work data in feedback, and work data is never shared in any way.** Use made-up examples.
    - Until the git-bundle merge (R2-21 P1) is built, only one side changes code at a time: the package is the baton.
15. **Stay compatible with the parked outside-agent plan** (Geoff, 2026-11-25: "Where possible / feasible please try to make future changes to the HTA compatible with the duet/cloudflare access plan"). The plan is R2-23, `docs/specs/r2-23-agent-access-plan.md`: a remote MCP server reaching the same files through Microsoft Graph. In practice:
    - **Data stays reachable with plain Graph calls:** read, `If-Match` write, `conflictBehavior=fail` create, `PATCH` move, delete, `delta`. No feature may depend on something only a browser or a local folder can do (local-only state, multi-file atomic writes, hidden indexes as the source of truth).
    - **Every contract change is written down** in "Task file contract" below (keys, values, rules such as the trash sidecar or recurring roll-forward). Bump `DATA_FORMAT` and `_todo.json` `format` when older clients could damage the new data. The connector's format guard depends on this.
    - **The task folder's guidance file** (R2-25) restates the contract for other Claude surfaces (chat, Cowork): master `docs/task-folder-README.md`, copied into each task folder as `README.md` (to become `CLAUDE.md` after R2-24, which also reserves `AGENTS.md`). Every contract change updates the master and recopies it; `tools/check_tasks.py` warns when a copy differs.
    - **Keep the contract logic in pure functions** with no DOM or store dependency, so it could be shared or ported later: parse/serialize, the surgical frontmatter edit, slug and id, trash naming, next-date.
    - **In each new spec item**, add a short "R2-23 impact" note when it touches the data, and update the plan's §2 / §4.4 (rules, key allowlist) if it changes them.
    - Where compatibility truly costs too much, tell Geoff and explain the tradeoff.

## Feedback review (Geoff's standing pattern, 2026-10-21) — do this at the start of every session
Geoff writes app feedback as tasks in the **Feedback** folder of his real task folder (OneDrive `HTML-ToDo-App`; before the R2-5 migration, the tasks with `list: Feedback`).
1. Run `python tools/feedback_check.py`. It lists the **new or changed items** (an item = one top-level body line with its indented sub-lines, or a new Feedback task), each with a key. It only reads the task files; what's been discussed is recorded in `private/feedback-ledger.json` (local, git-ignored).
2. Tell Geoff how many there are, then take them **one at a time**. Quote the item and give context (related spec items, whether it's already built) plus options and a recommendation.
3. **Before moving on, ask for a disposition:** implement now, add to the current round spec, add to a backlog, move to another list, check off, delete, or leave as is. "Implement now" counts as approval for that item (rules 1–2); still run the tests before committing.
4. Carry out the disposition. Edits to Feedback files follow rule 10: show the change first, re-read right before writing (S-12), keep key order and unknown keys.
5. Record it with `python tools/feedback_check.py ack <key>`, using the **current** key (re-run the check after editing a line, since the key follows the text). An item that stays in the file is then never raised again unless Geoff edits it.
6. Anything that becomes app work also goes into the current round spec as an R-item (rule 3), quoting the feedback line.

## Task file contract (don't break it) — data format 5 (folders R2-5 + reminders R2-22)
**Where a task is = which folder its file is in** (relative to the task folder). Files at the top are in **"/ (root)"**; `Real Todo/x.md` is in the folder *Real Todo*. There is **no `list:` line** any more (format ≤ 3 had one; the R2-5 migration removed it). Folders are one level deep for now (`MAX_DEPTH = 1`; deeper files aren't tasks), named by path with `/` so a tree only lifts that limit.
```markdown
---
id: t-20261012-ab12        # stable, unique, never change
title: Fix gate latch      # the exact display text (file name is only a handle)
status: open               # open | active | done | archived
prefix: checkbox           # optional: checkbox | bullet | none (missing = checkbox)
collections: [1, repairs]  # optional: the task's tags (R2-26), plain words, no #; number tags order the day By tags
parent: t-20261010-cd34    # optional → subtask
order: 3.5                 # fractional ordering among siblings
due: 2026-10-20            # optional, YYYY-MM-DD
remind: 2026-10-20 17:00   # optional (format 5): YYYY-MM-DD HH:MM, local time, 24 h; several: [2026-10-20 09:00, 2026-10-20 17:00]
remind_text: Call the vet  # optional (format 5): what is spoken/shown; the title when empty or missing
repeat: weekly on mon, thu # optional (format 3): plain-English schedule + optional suffixes (see below)
series: t-20261001-ab12    # optional (format 3): shared by all copies of a "keep copies" recurring task
completed: 2026-10-17      # optional: set when checked done, removed when unchecked
demoted_into: t-...        # only on archived tasks that were demoted
---
Free-form Markdown body; checklists are - [ ] / - [x].
```
- Keep frontmatter keys in this order. **Keep any unknown keys untouched**; the app shows ⚠ for unknown keys or values (e.g. old `doing`/`waiting`) and never rewrites them on its own. Claude migrates old values by hand (R1-12).
- The app keeps a file's line endings (LF or CRLF) and writes the body back **unchanged** when only fields were edited. A `due` that isn't a real `YYYY-MM-DD` date is flagged ⚠ and kept; a recurring task with one checks off without rolling forward.
- **Reminders (R2-22, format 5):**
    - `remind:` is a plain string for one reminder and a **sorted YAML flow list** for several; no reminders = no key (a task without reminders never gains it). `remind_text:` is shared by all of a task's reminders.
    - A value that isn't a real `YYYY-MM-DD HH:MM` is flagged ⚠, kept untouched and never rings. Only `open` and `active` tasks ring; done, archived and deleted ones never do.
    - A reminder in the past stays until answered. **Dismiss** removes that one entry; **Snooze / Reschedule** replace it. Exception: a **repeating** task (a `repeat:` and a real `due`) keeps its entries: Dismiss/Snooze there stay on the device, because its reminders move with the due date when it's checked off (Recycle: by the same days, same time; Copy: the copy gets them, the completed original loses them).
    - **Helpers edit only the `remind` line(s)** (HTA's `remindPatch`, HTA Alarms' `Frontmatter.remindPatch`): every other byte stays (key order, unknown keys, comments, quoting, CRLF/LF, BOM, body). The contract's test set is `tests/fixtures/frontmatter/` (both implementations must produce byte-identical files). New key position: after `due`, else after the last of id…order, else at the end.
    - `_todo.json` stays at format 4 until the folder's first `remind`/`remind_text` is written; then it's 5 (written before the task). Format-4 builds open a format-5 folder read-only.
    - A UTF-8 BOM at the start of a file is kept (format 5 builds read such files correctly; earlier builds didn't see their frontmatter).
- `_todo.json` holds `{"format": 4 or 5, "folders": [...]}` (only the display order of the folders; the root is always first) plus any other keys it already has (keep them). Since build 2026-11-08a the app **checks `format`** on load and when the file changes: a newer format than `DATA_FORMAT` opens the folder read-only (all writes refused, red bar with Reload). Builds before that don't check. Unknown keys are kept untouched (⚠). The app merges list order on conflict.
- These files are not tasks: names starting with `_` or `.`, `README.md`, and anything inside a folder whose name starts with `.` (e.g. the trash, `.trash/`).
- **A task and all its subtasks live in the same folder** (enforced by the app; a family moved apart outside the app shows ⚠ on the parent with a one-tap fix). `parent:` is the source of truth for nesting (S-11); subtasks are never subfolders.
- **Moving a task** = moving its file (and its whole family's) into another folder; the content doesn't change. In OneDrive the app uses a real move, so the file keeps its history. A stray `list:` key is kept untouched and flagged ⚠ (it means nothing in format 4).
- **Folder names:** no `/ \ : * ? " < > |`, not starting with `.` or `_` (hidden/system, e.g. `.trash`), no trailing space or dot, no Windows reserved names (`CON`, `NUL`, …), unique ignoring case.
- File names are a slug of the title when the task is created (S-11 rules: lowercase, dashes, max 40 characters, Unicode letters kept, Windows reserved names avoided, case-insensitive unique). Renaming the title doesn't rename the file, unless Geoff uses **Rename file to match title** (editor ⋯, R2-32): a real move in the same folder (OneDrive keeps the item), then any demote link (`[↗](old.md)`) to it is updated as a second write.
- **Demote:** a task becomes a checklist line in another task's body. When the original is kept, it becomes `status: archived` plus `demoted_into` (and moves into the target's folder), and the line ends with a link like `[↗](file.md)`: the file's name within that folder (URL-encoded). **Promote** restores from that link; the nested body text wins over the archived file's body.
- **Recurring tasks (R2-1):**
    - **Phrase format:** `repeat: <schedule>[, keep copies][, catch up | after done]`, case-insensitive.
    - **Schedules:** `daily` · `every N days` · `weekdays` · `weekly` (the due date's weekday) · `weekly on mon, thu` · `every N weeks [on …]` · `monthly` · `monthly on day N` · `monthly on last day` · `every N months [on day N | on last day]` · `yearly` · `every N years`.
    - **Without `keep copies` (Recycle):** checking it off moves `due` to the next date in the **same file** and unchecks the task, its subtasks and every `- [ ]` line. Nothing is logged.
    - **With `keep copies` (Copy):** the original is completed like a normal task and loses `repeat:`. A copy `<slug>-YYYYMMDD.md` gets the next date, `repeat:`, a new id, the shared `series:` and fresh copies of the subtasks.
    - **Next date:** default = the next date after today, skipping missed ones; `catch up` = the next after the old due date; `after done` = counted from the completion day.
    - **Unknown phrases** → ⚠, kept untouched; the task checks off normally.
- **When Claude edits task files:** re-read right before writing and stop if the file changed (S-12); keep the key order and unknown keys.

## Code map
- `app/index.html` — the whole app (vanilla JS, single file), **v0.2.0-dev** (MVP done; round 2 in progress, see `docs/specs/round-2-spec.md`). Served at `/app/`; `app/todo.html` just redirects there. Main parts:
  - **Storage (storage-spec S-2):** one interface — `list / read / write(path, text, expectedVersion) / create / remove / changes()` keyed by relative path with an opaque version; R2-5 adds `move(from, to, expectedVersion)`, `folders()`, `createFolder / renameFolder / removeFolder` (empty only). Internally a task's `t.list` is its folder path (`''` = root, shown "/ (root)" via `fname`); `saveTask` moves the file when it changed (`moveFile`). `GraphStore` tracks folders by item id (`dirs`, saved with the device copy's bookmark) because the change feed has no paths, and re-paths a renamed folder's files itself (Graph doesn't resend them). Connectors: `MemStore` (demo), `FsStore` (local folder, File System Access API; deletes keep a copy in the folder's hidden `.trash`), `GraphStore` (OneDrive via Microsoft Graph: `If-Match` writes → 412, `conflictBehavior=fail` creates → 409, deletes to the recycle bin, folder delta for changes, listing fallback for work OneDrive).
  - **Device copy (R2-7 A):** `CachedStore` wraps any source that has `snapshot()` (and optionally `changesSince(bookmark)`), keeping every file plus the change bookmark in IndexedDB (`hta-device-copy`). A launch draws from the copy, then downloads only the files that changed. Writes always go to the source first; a cached file is used only when its version matches the source's. New data sources (an index file, a backend) plug in as sources. Settings → Diagnostics → **Clear device copy**; `todo.deviceCopy=false` turns it off. Scopes: OneDrive = account + folder; a local folder = its own id (IndexedDB `task-board` → `copyIds`, matched with `isSameEntry`), since many folders are named `data`. **Sign out** deletes that account's copy. A full load never leaves the open editor holding a newer version than the text it shows (`keepOpenEdit`). Stress harness: `tests/stress.py`.
  - **Trash + Recently deleted (R2-8 Deleted A, Overwritten B; build 2026-11-01a; on `main` since 2026-11-07):** before the app deletes a task file, or a conflict choice replaces a version, it saves the exact text in the task folder's hidden `.trash/` on every store (`trashPut`), as `.trash/<YYYYMMDD-HHMMSS>-<random>-<slug>.md` plus a `.json` sidecar (`path`, `id`, `title`, `due`, `deletedAt`, `reason` deleted|replaced, `by` this device|elsewhere, `device`). No shared index. Trash files go to the source store directly (not the device copy). `isTaskPath` rejects anything inside a `.`-folder; `GraphStore` keys items by relative path and counts a file as a task only when its parent is the task folder's id (the change feed covers subfolders without paths). ⋯ → **Recently deleted** lists entries (due-dated first) with **Restore** to the original path. Restore follow-up (build 2026-11-07a): the sidecar also records `parent`; `trashKin` links entries by id/parent, so Restore offers the trashed subtasks at every level (restored top level first) and a trashed parent chain, with one Undo. Nothing is emptied automatically. **Claude: don't empty or edit `.trash/` unless Geoff asks.**
  - **Drafts (R2-8 Overwritten C):** unsaved editor changes go to `localStorage` `todo.autodraft|<store scope>|<task id>` ~2 s after typing; offered as Restore / Discard on the next start (a changed file opens with the "changed elsewhere" banner). Separate from the sign-in stash `todo.draft`.
  - **Conflict dialog (R2-8 Overwritten A):** reads their version and shows the differences, due date first, plus who and when. Also R2-8: delete dialog names subtasks + 15 s delete Undo, demote keeps due-dated tasks, Check all needs a second tap, search bar, overdue badge.
  - **Sign-in (S-5, R2-6 C):** `MsalAuth` (MSAL Browser 5.22.0). The app window never leaves on its own. Renewal order: cached token → refresh token → background renewal (hidden frame, `ssoSilent` with the last account) → on a tap, a **popup** → the **redirect** only if the popup can't open or report back (or after a popup failed once this session). The redirect is what dropped the Android app into desktop mode. Popup and background answers come back to `app/` itself; a script at the top of `<head>` runs MSAL's official bridge (`vendor/msal-redirect-bridge.min.js`) and swallows the rest of the page, so no second app starts (same redirect URI, no Azure change). Signed out mid-session: tasks stay on screen, the editor shows its own Sign in bar (on phones it covers the status icon). Unsaved edits are stashed in `localStorage` only before a redirect. Every sign-in step is written to the Diagnostics log.
  - **Files:** `parseTask` and `serializeTask` use js-yaml with CORE_SCHEMA, so dates stay strings.
  - **UI (R1-12):** the phone-first list view (one list at a time, sticky prefix and ⋯ columns, sideways scroll with ⇤ and snap-back, subtask badges, quick-add), list-picker sheet, **Today view** (R2-2: Upcoming / Today / Overdue across all lists, time running upward, ↑ ↓ ● buttons (R2-14: a day later / earlier from the due date, today), ⋯ → Change due date… with No date; internal view key stays `due`), inline "+ Add subtask…" line under expanded parents and Enter-to-next in the editor (R2-11), full-screen Toast UI editor on phones with a prefix selector, demote and promote, check-off with Undo and the Check all/only dialog, long-press move (`placeTask`), pull to refresh. The board view is retired.
  - **Sync (S-4):** `poll()` every ~10 s on phones / ~5 s on PCs plus on `visibilitychange`; reloads a file only when its version differs from the loaded one; conflict dialog with *Use theirs / Overwrite / Keep both*.
  - Settings (⋯ menu): text size; **Network lock** (R1-14: a CSP written at the top of `<head>` blocks all connections; OneDrive is off while on); storage choice (OneDrive folder, local folder, demo). Defaults: OneDrive folder `HTML-ToDo-App`; local folder `data` next to the build folder (R2-4: the app shows the path to paste into the folder dialog and asks before using a folder that looks like the app's own or has no tasks and isn't named `data`), client ID of the Azure registration `HTML-ToDo-App PoC`.
  - Installable app (R1-13): `app/manifest.webmanifest`, `app/icons/`, `app/sw.js` (no caching).
  - Security: see `SECURITY-REVIEW.md`. Tests include hostile task files (XSS) and the network lock.
  - **CSS class names must be unique to the app.** Toast UI adds plain class names such as `more`, `active`, `checked` and its toolbar item names. Twice a shared name leaked styles (`.ok` on the status dot, `.more` sizing the editor's ⋯ button). Use specific names (`row-more`, `btn-green`) and check new ones against `app/vendor/toastui-editor*.css`. Status-icon states (`ok`, `sync`, …) are also class names.
- `app/vendor/` — libraries kept in the repository so the app works offline:
  - Toast UI Editor, bundled with ProseMirror by esbuild (the npm package has no "all" bundle)
  - MSAL Browser 5.22.0 (`msal-browser.min.js`, same file as the PoC) plus its redirect bridge (`msal-redirect-bridge.min.js`, same version, `lib/redirect-bridge/` in the npm package)
  - js-yaml 4.1.0
  - SortableJS 1.15.2 (**not used**: Phase 5's long-press move is custom code; candidate for removal)
- **Reminders (R2-22, live since build 2026-12-21b):** the editor's Remind section (`rmdRender`, entries opening HTA's own 12-hour date + time picker `pickWhen`, quick picks, text, the limits note, the <15-minute warning off the phone), the 🔔 on rows (`rmdIcon`), the in-app popup (`remindTick` every 10 s, which also redraws the list when a 🔔 changes (`rmdSig`), `rmdPopup` with a ✕ that changes nothing, `rmdAct`, `remindEdit` = line-level edit through `saveTask`, re-read once on 412), the format-5 bump (`ensureFormat`, `cfgFormat`), the Android handoff link to HTA Alarms (`pokeAlarms`; the Settings switch `todo.alarmsPoke`, off by default). localStorage: `todo.remindSeen` (shown on this device, pruned after 30 days), `todo.remindSnooze` (repeating tasks' local snoozes).
- **List view R2-26 … R2-32 (build 2026-12-22a, branch `r2-26-list-view` until Geoff merges):** the bar under the header (`lv-bar`: Filter, Details, Manual / By tags, ⓘ), rows with a second line (`row-l2` tag pills; the folder under the date in the Today view) and the date next to a vertical ⋮ (`row-date`, coloured; PC-only ↑ ● ↓ in the Today view), day backgrounds in the Today view. Sort `tagCmpL` (pure), filter `S.flt` (`todo.filter`), `todo.details`, `todo.sort|today` / `todo.sort|folder:<path>`. Popups through `lvSheet` (on `modal`): `datePopup`, `tagPopup`, `folderPopup`, `filterPopup`. Hold-and-slide / PC drag on the date and tags (the gesture IIFE: `HOLD_MS`, `STEP`, `DEAD`; `setNumTag`). List-view writes go through `saveField` → `fmSetKey` (only that key's line changes; queued per task). Editor: Tags box with suggestions (`tagSugRender`), ⋯ → Rename file to match title (`renameTarget`, `renameFile`, `relinkText`), click outside closes (R2-31).
- `android/` — **HTA Alarms** (R2-22 Phase 2), the Kotlin Android app (`io.github.gvd1024.htaalarms`) that turns reminders into spoken alarms. `core/` = plain Kotlin (frontmatter reader + line-level edit, time math, Graph delta bookkeeping, planner, write-back), unit-tested on any JVM against the shared fixtures; `app/` = the Android app (MSAL, Graph, AlarmManager, the ringing service with text-to-speech, the status panel). Build: `.github/workflows/hta-alarms.yml` (signed from repo secrets; the keystore never enters the repo). Locally without an Android SDK, `cd android && ./gradlew :core:test` builds only `core`.
- `poc/index.html` — the OneDrive proof of concept (R1-10 step 1), kept as a reference and test tool.
- `tests/` — automated tests: `run_tests.py` (Playwright), `fixtures/frontmatter/` (the shared task-file contract set, written by `fixtures/make_frontmatter_fixtures.py`), `fake_graph.py` (a strict in-memory Microsoft Graph), `store_suite.js` (the shared store suite), `screenshots/` (phone and PC screenshots from the last run).
- `docs/specs/` — round specs and `storage-spec.md`.
- `tools/migrate_to_folders.py` — the one-time R2-5 conversion of a flat task folder (format ≤ 3) to folders: preview by default, `--apply` backs up to `private/backups/`, moves each file into its list's folder (Inbox → root; a family follows its top parent), removes only the `list:` line, re-checks each file first, writes `_todo.json` last (re-runnable).
- `tools/check_tasks.py` — read-only check of a task folder against the task file contract (ERROR / WARN / info; exit 1 on any ERROR or WARN). Parses frontmatter with the app's own js-yaml through Node and ports `parseRepeat`, so keep it in step with contract changes. Run it after any Claude or person edits task files outside the app: `python tools/check_tasks.py [--folder PATH] [--quiet]`.
- `tools/make_work_pack.py` — the **nightly work-PC pack** (Geoff asks for it at the end of each evening session): commit and push first, then `python tools/make_work_pack.py --release` → GitHub release `build-<BUILD>` with `html-todo-app-<BUILD>.zip`:
  - **Layout:** top folder `App/`, so extracting into `C:\HTA` gives `C:\HTA\App`.
  - **Contents:** the whole committed tree, with the home `CLAUDE.md`/`HANDOFF.md` under `docs/project/`, plus the work-PC `CLAUDE.md` and `START-HERE.md` from `docs/work-pack/*.template.md` (both required) and `SHA256SUMS.txt`.
  - **No data:** it refuses anything that looks like task data. Bump `BUILD` when the app changed; `--replace` republishes the same build. Give Geoff the download link. Feedback comes back as `HTA-feedback.md` (items `F-YYYYMMDD-N`), which goes into the round spec.
- `private/` — **git-ignored, local only**: Geoff's project memory export and the transcript of the Cowork session that produced all of this. Read these for background; never commit them, never copy their contents into committed files (the repository is public).

## Testing
- **Run:** `python tests/run_tests.py` from the repository root (or name groups: `store demo onedrive desktop signedout`). Needs `pip install playwright` and `python -m playwright install chromium` (installed on Geoff's PC 2026-10-17).
- **What it covers:** the store suite for all three connectors (OPFS stands in for a real folder; `fake_graph.py` for OneDrive, and it records any write without `If-Match` as a violation), the R1-12 list view at phone size, conflicts and Keep both, list-order merge, the sign-in bounce, and draft restore. Group `r25`: folders (picker, New folder rules, Move to folder with families, a subtask alone, rename, delete-if-empty, the editor's Folder field, demote/promote across folders, OneDrive moves keeping the item, strays ⚠, folders made/renamed/deleted elsewhere). Group `fmtcheck`: newer or old-layout folders open read-only. `fake_graph.py` converts old flat fixtures to the folder layout (`to_v4`; `raw=True` keeps them). Group `r28p1`: the R2-8 Phase 1 safeguards (trash on all three stores, Recently deleted, conflict diff, drafts, Check all, search bar, overdue badge). `HTA_TEST_PORT` overrides the test server's port (default 8765) when another checkout runs its tests at the same time.
- Group `r222`: reminders (the shared fixtures byte for byte, parse/serialize, the Remind section, the popup, repeating shifts, the format-5 bump, If-Match, two tabs, a local folder, the Android handoff). HTA Alarms: `cd android && ./gradlew :core:test` (and the CI workflow builds the APK).
- **Cloud sessions:** this sandbox's Chromium crashes (SIGTRAP) in groups `localfolder`, `devicecopy`, `agentr1` and `r28p1`, on `main` too; the runner relaunches the browser and carries on. `.github/workflows/web-tests.yml` runs the whole suite on GitHub's runners.
- **Not covered automatically:** real Microsoft sign-in and real phones (touch, Android back gesture). Geoff tests those.
- **Serve locally:** `python -m http.server 8000` from the repository root → `http://localhost:8000/app/` (needs that address as a redirect URI in Azure for sign-in).

## Where things live
- **Personal tasks (live data):** personal OneDrive folder `HTML-ToDo-App` (see rule 10). Phone and home PC reach it through Microsoft Graph; Claude reads it through the synced folder.
- **Older task set:** Google Drive folder `AI Brain/HTML_ToDo_Files` (Inbox, Test List, Feedback; the Feedback list holds the round-1 feedback tasks). Not migrated yet (Phase 6).
- **GitHub:** repository `https://github.com/gvd1024/html-todo-app` (public; `main`). Git and GitHub operations go through the `gh` CLI, logged in as `gvd1024`. Commits use the repo-local noreply identity `35988830+gvd1024@users.noreply.github.com`.
- **GitHub Pages:** `https://gvd1024.github.io/html-todo-app/` (served from `main`, root). The app is at `/app/` and the proof of concept at `/poc/`. Each page's Microsoft redirect URI must be registered in Azure exactly, including the trailing slash.
- **Geoff's machines:** Windows PC (C: drive only) and an Android phone.
- **Code location:** `C:\dev\`, organized the way the code is hosted: `C:\dev\<host>\<account>\<repo>\`. Keep it **outside OneDrive**.
    - This repository: `C:\dev\github.com\gvd1024\html-todo-app\` (renamed from `taskboard` on 2026-10-14).
    - **Naming:** the app is called **HTML-ToDo-App** everywhere people read a name (docs, app title, Azure registration `HTML-ToDo-App PoC`). Folder, repo and URLs stay lowercase `html-todo-app`. Short form **HTA** is fine (Geoff uses it). Never call it "Task Board" or "TaskBoard" (old name, dropped 2026-10-15).
    - GitHub accounts: `gvd1024` (personal; this project) and `sivhold` (for a later project, at `C:\dev\github.com\sivhold\`).
    - Two GitHub accounts on one PC means each repository needs the right git identity and login. Set this per folder when the first `sivhold` repository is created.
