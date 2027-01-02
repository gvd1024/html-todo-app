# HANDOFF — current state (updated 2027-01-01)

## Read in this order
1. `CLAUDE.md`: rules (incl. 13 one code path, 14 home↔work, 15 agent-access compatible), file contract (**data format 6: folders + reminders**), code map, testing.
2. This file: the current state and what's next. **If you're the Claude Code session on Geoff's WORK PC, read "WORK PC — read this first" below.**
3. `docs/specs/storage-spec.md`: the architecture (S-1 to S-12) and the MVP build plan + build log (S-9).
4. `docs/specs/round-1-spec.md`: round-1 items (R1-4 text size, R1-12 phone list view, R1-13 home-screen app).
5. Optional background: `private/` (only on Geoff's home PC; local and git-ignored).

## Current state
**Next (2027-01-01): round 4, modules first, then SQL queries in the list view.** Brief: `docs/briefs/r4-build.md`; spec: `docs/specs/round-4-spec.md` (R4-1 to R4-12; order: R4-1, R4-9, R4-8, R4-2, then the rest; R4-10 "HTA No Cloud Service" and R4-11 are parked for a later round). **R4-1 (source files in `src/`, joined by `tools/build.py`) is released, build 2027-01-01a** (2027-01-01, data format 6, tested by Geoff on the PC): `docs/briefs/r4-1-report.md`. **R4-9 (clearer source folders, guide in `src/README.md`) is on `main`:** the page is byte for byte the same. **R4-8 (no "Changed elsewhere" box after Done, a date or a tag) is released, build 2027-01-01b** (2027-01-01, tested by Geoff on the PC): `docs/briefs/r4-8-report.md`. **R4-12 (a checkmark and the new date for a moment after Done on a repeating task) is released, build 2027-01-01d** (2027-01-01, tested by Geoff on the PC). **R4-2 (OneDrive in its own module) is released: `main` = build 2027-01-01e** (2027-01-01, tested by Geoff on the PC, real sign-in included; his phone check is still to come): `docs/briefs/r4-2-report.md`. **R4-3 (SQLite trial) is built on the branch `r4-3-sqlite-trial`, outside the app (`trial/sqlite/`): SQL gives exactly today's lists; still to do: the test page on Geoff's phone, then his decision on R4-4:** `docs/briefs/r4-3-report.md`. The rest isn't approved yet. Geoff picks each step; each one is built on its own branch, tested by him and released on its own.
- **`make_work_pack.py` needs a clean working tree.** On the home PC, Bitdefender removes `windows/…/desktop/Voice.kt` (a false alarm: it starts PowerShell to speak). Don't restore or commit it; sort this out before the next pack.

**Before (2026-12-27): round 3 released.** Build **2026-12-26c**, data format 6: all 11 items of `docs/specs/round-3-spec.md` plus HTA Alarms' Samsung line. Geoff's `HTA-Data` folder is on format 6, and its `README.md` matches `docs/task-folder-README.md`. Results and downloads: `docs/briefs/r3-report.md`.
- **Test new builds on the OneDrive folder `HTA-Test`, never on `HTA-Data`.**
- **Work PC:** the newest published pack is still build 2026-11-11a (format 4). It needs a new pack before it opens any format 5 or 6 folder; whether the unsigned Windows app may run there is IT's decision.

**Before (2026-12-22): list view R2-26 to R2-32 and R2-35 to R2-38 released** (merged to `main`, build **2026-12-22c**, data format unchanged, 5): tags with a Manual · Date · Tags sort, filter popup, second line + Details, dates on every row with a date popup, hold-and-slide (phone) and drag (PC), day backgrounds, tag editor, number slide, folder picker, click outside the editor closes it, Rename file to match title, swipe away the Undo bar, drag that moves the task through the list (drag right = subtask), Today-section drag order in `_todo.json` `today`. Geoff tested 2026-12-22a/b on the PC; the phone is tested in daily use. Details in `docs/briefs/r2-26-report.md` and the spec. 1021 checks pass (groups `r226`, `r235`). Still to do: recopy the guidance master into the real task folder (it gained the tags line) when Geoff OKs it.

**Before (2026-12-21): R2-22 reminders released.** `main` = **build 2026-12-21b** (data format 5): reminders in the task files, HTA's 12-hour picker, the in-app popup with ✕, and **HTA Alarms** (`android/`, APK from GitHub Actions, installed on Geoff's phone). Geoff's tests passed except step 13 (a repeating task, to do on real data). The real folder goes to format 5 with Geoff's first real reminder. **Work PC:** still on an older pack; it needs a new pack (`make_work_pack.py --release`) before it opens any format-5 folder (its own work folder stays at 4 until a reminder is added there). Open: R2-24 (decided, not approved), R2-17/18/19/20/21/9, the Feedback items, HTA Alarms' Samsung line text (built in round 3).

**Before (2026-11-15): R2-22 reminders built on a branch, not merged.**
- Branch `claude/vibrant-mccarthy-dqcpgi` (an unattended cloud session, brief `docs/briefs/r2-22-build.md`). **Read `docs/briefs/r2-22-report.md` first**: what's built, what couldn't be verified, Geoff's steps, the data-format-5 rollout, open questions.
- HTA build **2026-11-15a = data format 5** (`remind:`, `remind_text:`, editor Remind section, 🔔, in-app popup, Android handoff). A folder goes to format 5 only with its first reminder; **every device must run a format-5 build before that** (older builds open it read-only).
- **HTA Alarms** (`android/`): the Kotlin app that speaks reminders on the phone. APKs come from GitHub Actions (`hta-alarms.yml`, signed with the repository secrets).
- `main` is unchanged (build 2026-11-11a).

**Before (2026-11-12):**
- `main` = **build 2026-11-11a**, live on Pages: **R2-5 folders (data format 4)**, the folder is the list.
- Geoff's real OneDrive folder is converted (Real Todo / Feedback / Entertainment), verified on PC and phone. The `r2-5-folders` branch is merged (not yet deleted). 735 checks pass.
- **Work PC:** layout `C:\HTA\App` (app + docs, no data) and `C:\HTA\Data` (tasks).
    - **Home → work:** GitHub release `build-2026-11-11a` (`releases/latest`).
    - **Work → home:** plain-text email body (`HTA to home: …` … `END HTA`).
    - The work email quarantines zip attachments; never work around it. See CLAUDE.md rule 14 and spec R2-21.
- **Open spec items:** R2-17 (repeat review, month-end drift), R2-18 (busy indicator), R2-19 (hide Add-subtask lines), R2-20 (work PC without Reconnect: installed app; **setup tool to build before the next work pack**), R2-21 (home↔work shuttle), R2-9 (Alexa).
- The table below is older history.

| Thing | State |
|---|---|
| App `app/index.html` | **v0.2.0-dev**, data format 3, live at `https://gvd1024.github.io/html-todo-app/app/`. **In daily use on Geoff's phone and home PC** against personal OneDrive `HTA-Data` (renamed from `HTML-ToDo-App` on 2026-12-22; before that from `HTML-ToDo-App-Test` on 2026-10-21). **Installed on the phone** as a home-screen app (R1-13: own window, no address bar). Restore point for v0.1.1: git tag `v0.1.1`. |
| Built since the MVP build | **MVP Phases 1–5 complete (2026-10-19).** Since then: R1-4 text size; R1-12 #15 pull to refresh, #16 subtask indent, #17 phone editor toolbar (Checklist, Bullet, Outdent, Indent, Inline code, More), #18 PC toolbar (same order, as many as fit, rest under More); R1-3 Save (blue) + Save & close (green); R1-13 installable app; R1-14 network lock; R1-15 phone in Chrome Desktop-site mode; done/total badge. **Round 2 (2026-10-20):** R2-1 recurring tasks (data format 3) R2-2 Today view, R2-3 quick-add chips and R2-4 local `data` folder, all built and awaiting Geoff's check (`docs/specs/round-2-spec.md`). **R2-7 A** device copy (2026-10-23a). **Agent rounds 1–3** (merged to `main` 2026-10-24; Geoff's PC checks passed): fixes from an automated tester, see round-2-spec "Agent rounds". **R2-6** A phone check (2026-10-24c); sign-in without leaving the app window (background → popup → redirect, MSAL redirect bridge), editor fits a desktop-mode phone, ⤢ bigger notes (2026-10-31a). **On `main`: build 2026-11-01b = R2-8 Phase 1** (merged 2026-11-07 after Geoff's 7 PC tests passed on the copy folder; phone check passed). **On `main`: build 2026-11-07a** = restore a task with its subtasks at any depth, and ask to restore a trashed parent too (verified on PC, merged 2026-11-07). **On branch `r2-5-folders` (not merged): build 2026-11-08b = R2-5 folders, data format 4** (the folder is the list; migration tool `tools/migrate_to_folders.py`; the real folder is still flat until Geoff OKs the conversion). **On `main`: build 2026-11-08a** (data-format check) and before it **build 2026-11-07c** = R2-10 build number in the header; R2-11 Enter-to-next + inline "+ Add subtask…" line; R2-12 Save & close subdued; R2-13 clear a due date (✕, No date); R2-14 Today ↑ ↓ ●; R2-15 readable Delete all (verified on PC and phone 2026-11-07). Phase 1: trash + Recently deleted on every store, demote/delete care, conflict diff, replaced versions kept, auto-saved drafts, Check all second tap, search bar, overdue badge; see round-2-spec R2-8 "Phase 1 — as built"). |
| Verified by Geoff | Phase 2 (sync, sign-in), Phase 4 deletes, R1-13 install, R1-15, the work-PC local mode (2026-10-19), and long-press/mouse move, indentation, Save & close and the toolbars on phone and PC (2026-10-19). |
| Automated tests | `python tests/run_tests.py` → **445 checks pass** on `main` (2026-10-31; groups `agentr1`–`agentr3` hold the agent-round regressions). **On branch `r2-8-phase1`: 557 checks pass** (2026-11-01; new group `r28p1` = 97 checks, plus 15 trash checks in the store suite). Set `HTA_TEST_PORT` to use another port when another checkout's tests are running. Commit only after a clean run. Screenshots: `tests/screenshots/`. |
| Specs | storage-spec: S-2 to S-12 decided; S-9 build log has **10 assumptions to confirm**. round-1: R1-4 built, R1-7/R1-8 obsolete, R1-11 built, R1-12 first cut built, R1-13 verified. |
| Azure registration | `HTML-ToDo-App PoC`, client ID `18f50dc2-e8ba-4b12-8735-1cf7d6c873cd`, in Geoff's free Azure "Default Directory" (personal). Account types: any organization + personal. SPA redirect URIs: `/html-todo-app/poc/`, `/html-todo-app/app/`, and `http://localhost:8000/app/` (added by Geoff 2026-10-31 for testing branches locally). Azure shows a warning: *"End users cannot grant consent to newly registered multitenant apps without verified publishers"*, which is exactly what the work test checks. |
| Repository / Pages | `https://github.com/gvd1024/html-todo-app` (public, `main`). On the home PC: `gh` CLI logged in as `gvd1024`, repo-local noreply identity. Pages serves `main`, root. |

## WORK PC — read this first (for Geoff's work Claude Code session)
> **Update 2026-11-12: superseded.** The work PC now uses `C:\HTA\App` + `C:\HTA\Data` and the pack's own `CLAUDE.md`/`START-HERE.md`; see CLAUDE.md rule 14 and spec R2-20/R2-21. The notes below are history.
>
> **Update 2026-10-20:** Geoff now installs a **nightly build pack** at work (`tools/make_work_pack.py`; GitHub releases `build-<BUILD>`). Each build extracts to its own `html-todo-app-<BUILD>` folder beside the older ones and shares one persistent task folder (verified: pages opened from disk share settings and storage across folders in Chrome and Edge). The work session's instructions are the pack's own `CLAUDE.md` (`docs/work-pack/CLAUDE.template.md`); it logs feedback to `HTA-feedback.md` in the root folder. The pinned `work-test-*` steps below are the earlier setup.

**Context (Geoff, 2026-10-18):**
- **AI at work is encouraged.** Geoff's leadership encourages using Claude on the codebase (bug fixes, features, improvements), **including access to personal drives and OneDrive**. So Claude helping with this app at work is in line with company direction. Still: only touch the task/test folders Geoff names.
- **Start local, not cloud.** Geoff would be fine using the app **only on the work PC, against a local or OneDrive-synced folder through the file system**, with no Microsoft sign-in. Phone access to work tasks is a nice-to-have for later. (Work apps on his phone live in a managed, partitioned work profile, run via a Microsoft app Geoff believes is called "Hub" — probably Intune's Company Portal or Microsoft Edge with app protection. To be confirmed.)
- **No IS proposal yet.** First prove the conservative local setup.

### Plan: the most conservative way to run it at work (local-only, no sign-in)
**Short, email-friendly version:** `docs/WORK-PC-SETUP.md`. Pinned download: `https://github.com/gvd1024/html-todo-app/archive/refs/tags/work-test-1.zip` (git tag `work-test-1`, with SHA-256 checksums in that file).

**Verified 2026-10-18:** opened straight from disk (`file://…/app/index.html`), the app makes **no network requests at all** in any mode. MSAL only contacts Microsoft if Sign in is pressed. The browser's folder picker (File System Access API) works from disk in Chrome and Edge.

**Steps:**
1. **Get a pinned copy onto the work PC** (no hosting, no auto-updates). Any one of:
   - **(a)** Download the repo ZIP once from GitHub ("Code → Download ZIP", or a tagged release), then check the SHA-256 checksums (see `SECURITY-REVIEW.md`).
   - **(b)** `git clone https://github.com/gvd1024/html-todo-app` (read-only, no login).
   - **(c)** Email a ZIP to yourself. **Caveat:** many corporate mail filters strip or quarantine `.html`/`.js` attachments or ZIPs containing them. If it arrives, verify the checksums.
   - Only the `app/` folder is needed (`index.html` plus `vendor/` plus `icons/`).
2. **Put it somewhere local,** e.g. `C:\Users\<you>\Apps\HTML-ToDo-App\` (not inside OneDrive, so it can't sync or auto-change).
3. **Make a test folder.** The most conservative choice is a plain local folder (e.g. `Documents\HTML-ToDo-App-Test`). Next step: a folder inside the **work OneDrive sync folder**, so tasks are backed up and visible in OneDrive (still no Graph and no sign-in, since OneDrive's own sync app moves the files).
4. **Open `app\index.html` in Edge or Chrome** (double-click, or drag into the browser) → ⋯ → **Settings** → tick **Network lock** and choose **A local folder on this PC** → Apply (the page reloads) → pick the test folder → allow edit access. An empty folder offers **Add sample tasks**. Optional check: press F12 → Console. Any blocked connection attempt would show as a Content-Security-Policy violation.
5. **Each new browser session,** Chrome/Edge asks again for permission to the folder: click **Reconnect "<folder>"**. That's expected for local files.
6. **Optional:** create a desktop shortcut to the local `index.html`.

**Network lock: built 2026-10-18 (R1-14).** Same app file for personal and work. ⋯ → **Settings → Network lock: Block all network access** → Apply (the page reloads).
- **What it does:** before anything else loads, the page installs a Content Security Policy that blocks **every** connection it could make (fetch/XHR, images, frames, forms, workers). The browser enforces it; blocked attempts show as CSP violations in DevTools.
- **While it's on:** OneDrive sign-in is off. Use a local folder (or demo).
- **Verified by automated tests,** served and from disk: calls to Microsoft, an image beacon, and an analytics ping are all blocked, and the app works normally.
- **Caveat:** the switch is stored in that browser's `localStorage`. It's enforced by the browser once on, but it's a setting rather than a hard-coded build.
- **At work, step 4 becomes:** Settings → tick **Network lock** + choose **A local folder on this PC** → Apply → pick the folder.

**Known limits in local mode:** PC only (Chrome/Edge desktop); no phone; the conflict check uses modified time (weaker than OneDrive's `If-Match`, fine for one person); polling every ~5 s picks up edits made elsewhere (Claude, other PCs via OneDrive sync).

### ⚠ Project risk #1 for work: the Azure / Entra app registration
**Why it's a risk:** reaching **work** OneDrive through Microsoft Graph (needed for phone access, and for the web version without a synced folder) requires an app registration that the **company's tenant** accepts. Geoff may not be able to set that up himself.
- **The plan so far:** reuse the existing registration `HTML-ToDo-App PoC` (in Geoff's **personal** Azure "Default Directory", multitenant: any organization + personal accounts), and have Geoff consent with his work account.
- **Likely blocker:** Azure already warns *"End users cannot grant consent to newly registered multitenant apps without verified publishers"*. Most company tenants block that, or need admin approval.
- **If it manifests, ways around it (best first):**
  1. **Don't need it:** use local-folder mode on the work PC (the plan above). No registration and no consent. Covers the PC; no phone.
  2. **Register in the company tenant:** Geoff (if the tenant setting "Users can register applications" is on) or IT creates a **single-tenant** registration in the work Entra ID: SPA platform, redirect URI of wherever the app is hosted, least-privilege permission (row 3 below). The app needs only a different client ID (setting `todo.clientId`; a UI field can be added).
  3. **Admin consent:** IT grants tenant admin consent to the existing multitenant app for Geoff only. Less attractive to IS, since the app is owned outside the company.
  4. **Publisher verification:** requires a Microsoft Partner (MPN) ID. Unrealistic for a personal project.
  5. **Phone without Graph:** not really possible. An Intune-managed browser (Edge) opening a company-hosted copy still needs Graph (needs 2 or 3). Otherwise, view tasks in the OneDrive app as plain files.

### Work red flags and how Geoff plans to handle them (from the 2026-10-18 discussion)
| # | Red flag | Approach |
|---|---|---|
| 1 | AI touching work data | Leadership **encourages** Claude, including drives/OneDrive. Keep Claude to the folders Geoff names. |
| 2 | App registered in a personal tenant (unverified publisher) | **Avoid it initially:** local-folder mode needs no registration. Later: a company-tenant registration (see risk #1). |
| 3 | Permission too broad (`Files.ReadWrite` = the whole OneDrive) | **Local mode: no Graph permission at all.** If Graph is used later, restrict it: `Files.ReadWrite.AppFolder` (only `/Apps/<app>/`) or a selected-files permission. Personal use can be restricted too once Geoff uses the app for real. |
| 4 | Code served from a personal GitHub Pages site | **Don't rely on GitHub at runtime:** run a pinned, reviewed local copy from disk. GitHub (or email) is only a one-time download source. Later options: host on company infrastructure. |
| 5 | Work data on a personal phone | **PC-only to start.** Phone later only through what IS already allows (managed work profile / app protection). |
| 6 | Shadow IT / support | A single-user pilot; data stays plain `.md` files in Geoff's own folder or work OneDrive; nothing lost if stopped. |
| 7 | Unmaintained library (Toast UI Editor, last release 2023-02) | Pinned plus checksummed. If it becomes an issue: replace it with a maintained, permissively licensed (MIT/Apache) editor, or a dependency-free editor (plain text area plus preview), which Claude can write. |
| — | Security review | `SECURITY-REVIEW.md` (2026-10-18): no malicious code; only Microsoft destinations; findings F1–F6 with fixes (link guard, official MSAL build, CSP, least privilege, hosting). |

### Original work-account test (Graph sign-in) — later, optional
Only if Geoff wants to know whether the company blocks consent: open the hosted app, sign in with the work account, and **screenshot** the result. (a) a permissions screen → Accept; (b) "Need admin approval" → **stop, don't request it**; (c) a device/compliance block → stop. Dummy test folder only. Results go to round-1 R1-10.

## Work-PC results (2026-10-19, from the work Claude Code session)
- **Setup works:** a pinned copy (`work-test-1`) opened from disk in **local-folder mode**. The task folder is a test folder inside the **work OneDrive sync folder**, so OneDrive's own sync app backs it up. No Graph and no sign-in. *(Public repo: never write the employer's name or the work folder's full path. Say "work OneDrive".)*
- **Verified:** SHA-256 of all 7 vendored files matches `SECURITY-REVIEW.md`. `app/index.html` contains only two outside addresses (Graph and Microsoft sign-in), used only in OneDrive mode.
- **S-12, path 1 (Claude Code CLI on the work PC): passed** for create, read and update:
    - Claude read all 18 sample tasks and `_todo.json`.
    - It created a task plus a subtask; Geoff saw both, with the 1/1 badge.
    - It updated three samples: done + `completed:`; a ticked body checklist item + a new item + a due-date change; `open` → `active`. All displayed correctly.
    - Every file parses with the app's parser. No duplicate ids, every parent exists, and the unknown key was kept.
- **Not yet exercised:** a concurrent-edit conflict, and delete (pending Geoff's answer in the work session).
- **Already done at work:** the Super Productivity MCP (`sp-local-rest`) works in Claude Code on the work PC.
- **Geoff's goal (new context, 2026-10-19):** HTML-ToDo-App ("HTA") should eventually **replace both Super Productivity (SPA) and Microsoft To Do**, and let Claude keep up with and help manage his work tasks.
    - **Features those apps have that HTA doesn't yet:** recurring tasks; reminders/notifications; time tracking (SPA); and My Day plus flagged Outlook emails (MS To Do).
    - Each becomes a spec item **only if Geoff raises it**.

## Next steps (Geoff), in order
- [x] **1. Work PC, local-only setup: done and passed 2026-10-19** (see "Work-PC results" below). Optional later: the Graph sign-in test.
- [ ] **1b. Answer the work Claude's two cleanup questions (in that session):** delete the two `claude-crud-*` test tasks (finishes the D in CRUD)? Restore or keep the three edited samples?
- [ ] **2. Review** the 10 assumptions in storage-spec S-9 → *Build log* (or just keep using the app and report what feels off).
- [x] **3. Phase 4 delete checks 1–4 passed on the phone (2026-10-19).**
- [x] **3b. R1-15 verified on the phone (2026-10-19)**, plus the done/total badge.
- [x] **4. Phase 5 tried and working (2026-10-19).** ~~Try Phase 5:~~ long-press a task until it flashes, then drag. Drop on another task's middle = make a subtask; on its top/bottom edge = above/below; drag left = out a level. Undo after each move.
- [ ] **5. Phase 6 (acceptance and go-live), when Geoff approves:** a full checklist on phone and PC, a Claude CRUD pass, then Geoff picks the real OneDrive folder and Claude migrates the current real tasks (from Google Drive `HTML_ToDo_Files`) by hand. **From then on, rule 10's protection of real files applies.**
- [ ] Optional: pin `work-test-2` for the work PC (it's still on `work-test-1`, without Phase 4/5).
- ~~3. Approve Phase 4~~ when ready: check-off with 5 s Undo, done items hidden (+ Show done), the "Check all / Check only this" dialog, `completed:` dates, delete with confirm + Undo (subtasks included). Then Phase 5 (long-press move).
- [ ] Optional: prove sign-in persistence after a **forced** Chrome close (swipe it out of recents, wait, open the ToDo app).

## Next steps (Claude, only once Geoff asks)
- Log the work-test results in round-1 R1-10 (and adjust S-4/S-6 if the work fallback misbehaves).
- Phase 4, then Phase 5, each only after approval (storage-spec S-9).
- **Findings from the work-PC code read (2026-10-19): all addressed in Phase 4** (built 2026-10-19; see the S-9 build log). Kept below for reference:
  1. Unchecking a task leaves a stale `completed:` date (`toggleDone()` doesn't clear it; app check-offs don't set it yet). Fix in Phase 4.
  2. `IS_PHONE` includes `(pointer:coarse)`, so a touchscreen laptop gets the phone defaults (10 s poll, 125 % text).
  3. Local-folder deletes are permanent (the browser API can't use the recycle bin). At work, the OneDrive sync folder's recycle bin softens this; the in-app Undo (S-7, Phase 4) matters more in local mode.
  4. Opened from disk, Chrome/Edge likely share one `localStorage` among **all** local HTML files, so settings (including the Network lock) aren't isolated per app. Document it in the work instructions.
  5. Tidy-up: a no-op `t.file = t.file` in the `#d-loaddisk` not-found branch.
- Small fixes queued: the grey horizontal scrollbar line above quick-add..
- **Future, Geoff's request (not yet):** a variable-width editor on the PC (R1-12 #18 note).
- **Parked: R2-23 cloud-agent access** (remote MCP connector on Cloudflare Workers, 2026-11-25). Full plan, open questions and a re-check list are in `docs/specs/r2-23-agent-access-plan.md`. Revisit only when Geoff asks.
- Parked follow-ups: spell-check setup for the CLI (Code Spell Checker + Ctrl+G external editor); S-12 Claude-access tests for the other surfaces; connecting the Super Productivity MCP to Claude Code on the **home** PC (already done on the work PC).

## Key decisions (details in the specs)
- **OneDrive is the datastore** (personal now, work later). Builds and tests use test data; the current "real" tasks may be changed until the MVP runs, then they're protected (CLAUDE.md rule 10).
- The prototype uses the OneDrive web connection on **both** PC and phone (S-10 A; per-device choice later).
- Storage interface keyed by relative path with opaque versions (S-2); OneDrive `If-Match` on every write, plus **Keep both** (S-3); delta change detection with three rules, listing fallback on work OneDrive (S-4); automatic sign-in bounce with fallback to the button (S-5).
- Phone list view (R1-12): one list at a time, one line per task, pinned prefix and ⋯, sideways scroll, subtask badges, quick-add, pull to refresh; the board is retired. Text size is a per-device setting (R1-4). Installable as a home-screen app (R1-13).
- Contract: data format 2 adds `prefix` and `completed`; statuses are open / active / done / archived; unknown frontmatter is kept and flagged, never auto-changed.

## Known technical facts to carry forward
- **MSAL Browser 5.x** keeps its cache key in a *session* cookie, so a browser restart loses the cached sign-in; Microsoft also caps SPA silent refresh at 24 h. Hence the automatic bounce (S-5). With "Stay signed in", the bounce is invisible in practice.
- **Personal OneDrive** supports folder delta; **work OneDrive** only root delta, so `GraphStore` falls back to listing (any 400/403/501 from folder delta switches it). Not yet tested against real work OneDrive.
- **Microsoft checks the redirect URI only after the account step**, so a missing URI shows up as AADSTS50011 after you sign in.
- **File System Access API** works only in desktop Chrome and Edge.
- **Claude's access to OneDrive tasks:** through the synced folder `C:\Users\gvd10\OneDrive\HTA-Data` on the home PC (CLI test passed, S-12). Chat and Android surfaces need an MCP server (S-12 paths 2–3).
- **Hosting:** GitHub Pages. The installed app's service worker caches nothing, so every launch loads the latest version from Pages.
