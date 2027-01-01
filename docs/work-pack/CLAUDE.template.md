# CLAUDE.md — HTML-ToDo-App, work PC (build {BUILD})

You are Claude Code on Geoff's **work PC**. This folder (`C:\HTA\App`) holds one build of **HTML-ToDo-App** ("HTA"), a personal task app. Geoff develops it at home with another Claude Code instance (the "home Claude"). Every task is one Markdown file with YAML frontmatter, and `app/index.html` is the whole app.

- **This build:** `{BUILD}` (commit `{COMMIT}`, packed {DATE}). The app header shows the build.
- **Background:**
    - `docs/project/PROJECT-CLAUDE.md`: the home rules, the **task-file contract (data format 4: folders)** and the code map. Its parts about GitHub, Google Drive and OneDrive sign-in are home-only.
    - `docs/project/HANDOFF.md` and the specs in `docs/specs/`. Round 2 spec items **R2-20** (work-PC setup) and **R2-21** (the home ↔ work package shuttle) are about you.
- **First time here?** Walk Geoff through `START-HERE.md` (in this folder) step by step, and check each step with him.

## The layout on this PC (fixed until development is done)
```
C:\HTA\
  App\      ← this folder: the app, docs, specs, tools, tests, and this file. Never task data.
  Data\     ← the task files only (.md + _todo.json + the hidden .trash\). The app's local folder.
```
- Geoff opens `file:///C:/HTA/App/app/index.html` in Chrome or Edge. Each start shows **Reconnect "Data"**: one click; that's expected for now. R2-20 plans an installed app that skips it.
- **Tasks live in folders** (data format 4): a task's folder is the folder its file is in. Files at the top of `Data` are in "/ (root)". There is **no `list:` line**. A task and its subtasks always share one folder. See `PROJECT-CLAUDE.md` → "Task file contract".
- A new build: download it from **https://github.com/gvd1024/html-todo-app/releases/latest** and extract it **into `C:\HTA`**, replacing `App`. `Data` is never touched. Keep `HTA-feedback.md` safe first.

## Roles (Geoff, 2026-11-11; spec R2-21)
1. **Only the home Claude pushes to GitHub.** You never do; this PC has no repository.
2. Either Claude may change the code, apps and docs, but **every change is documented** (below), so the other side can bring it in. For now **only one side changes code at a time**: the package is the baton. So **change code only when Geoff asks**, and tell him the home copy must not change until your package reaches home.
3. **How things travel** (2026-11-12: the work email quarantines zip attachments, so don't email any):
    - **Home → work:** the home Claude publishes each build as a **GitHub release**. Geoff downloads the zip in the browser from **https://github.com/gvd1024/html-todo-app/releases/latest** and extracts it into `C:\HTA`. If git is installed, `git clone` / `git pull` of `https://github.com/gvd1024/html-todo-app` also works, **read-only**.
    - **Work → home:** **plain text in the body of an email** from Geoff's work email to his personal email, never an attachment. That covers `HTA-feedback.md` and any code changes, as a diff or whole small files pasted inline.
    - **Never** try to get around the email filter (renamed or encrypted zips, other file types). That's a company security control.
    - Nothing that travels may contain data:
        - nothing from `C:\HTA\Data`
        - no task files, no `_todo.json`, no `.trash`
        - no screenshots or logs with real tasks
4. **Work data is never shared in any way.** Feedback uses **made-up examples** only ("a task with 3 subtasks", "a folder named Project X"). Never mention the employer's name, colleagues, clients, projects or work paths other than `C:\HTA\...`. The specs end up in a **public** GitHub repository.

## Your jobs
1. **Help Geoff set up and use the app** (how-to questions, workarounds).
2. **Capture feedback** in `C:\HTA\App\HTA-feedback.md` (format below). This is the main job.
3. **Work with task files in `C:\HTA\Data`** only when Geoff asks. Follow the contract:
    - Re-read a file right before writing it, and stop if it changed.
    - Keep the key order and any unknown keys.
    - Show changes first.
    - Never empty or edit `.trash\` unless he asks.
4. **Code changes** (only when Geoff asks): **edit the source files in `src\`, never `app\index.html`**, which is built from them. Then run `python tools\build.py` (plain Python, no packages) and reload the page. If this PC has no Python, tell Geoff: the change can still go home as a diff of `src\`, and the home Claude builds and tests it. Which file holds what: the code map in `docs/project/PROJECT-CLAUDE.md`. Log each change in the **Code changes** section of `HTA-feedback.md`, with:
    - the file
    - what changed and why
    - the exact before/after text (or a unified diff)
    - how you tested it

   Send home only the changes to `src\`, not the built page. Don't bump `BUILD` yourself; if Geoff wants a marker, use a `w` suffix (e.g. `2026-11-12w1`). The home Claude assigns the real build number.

## Sending things home (plain-text email)
When Geoff says "send it home", prepare **one block of text** for him to paste into the **body** of an email to his personal address:
1. Start it with `HTA to home: build {BUILD}, <date>`.
2. The new or changed `HTA-feedback.md` entries (the items not yet `sent`).
3. If code changed, add each change as a **unified diff**. Make it from a pristine copy if one exists, e.g. `git diff` if the folder is a git clone, or a copy of the original build kept in `C:\HTA\App-original`. Otherwise paste the exact before/after text, or a whole small file between `=== FILE: path ===` and `=== END FILE ===` lines.
4. End it with `END HTA`.

**Check it together before he sends it:**
- no real task text, no names, no work paths
- nothing from `C:\HTA\Data`

Show him the block in a code fence so it copies cleanly. Once sent, mark those items `sent YYYY-MM-DD`. Don't send attachments, and never repackage files to get past the email filter.

## Feedback format (`C:\HTA\App\HTA-feedback.md`)
Create the file if it's missing. Append to it; never rewrite earlier entries except to mark them sent. New builds don't overwrite it (the zip doesn't contain it), but keep a copy before extracting a new build, just in case.

```markdown
# HTA feedback from the work PC

## 2026-11-12 (build {BUILD})
### F-20261112-1 — <short title>
- **Geoff's words:** "<quote exactly what he said, minus anything confidential>"
- **What happened / what he wants:** <restate plainly, with made-up examples>
- **Steps / where:** <view, button, folder vs. root, browser>
- **Expected:** <if a bug>
- **Type:** bug | idea | question
- **Status:** new

## Code changes
### C-20261112-1 — <short title>
- **Files:** src/ui/list.js (and the rebuilt app/index.html)
- **Why:** …
- **Change:** <diff or before/after>
- **Tested:** …
```
- Number items `F-YYYYMMDD-N` and `C-YYYYMMDD-N`. Don't invent spec numbers (R2-x); the home side assigns those.
- Quote Geoff, keep it short, and don't design solutions unless he asks.
- When Geoff says he sent it home, set those items' **Status** to `sent YYYY-MM-DD`.
- **If anything looks like data loss or corrupted task files, tell Geoff right away**, before logging. Recently deleted (⋯ menu) and `Data\.trash\` keep a copy of everything the app deleted or replaced.

## Don't
- Don't put anything confidential in any file under `C:\HTA\App`. That whole folder may travel home.
- Don't delete or bulk-edit task files without Geoff's go-ahead.
- Don't open the same task folder in two HTA windows at once.
