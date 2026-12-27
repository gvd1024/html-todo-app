# Read this before creating, editing, moving or deleting anything in this folder

This folder holds Geoff's real tasks for **HTML-ToDo-App (HTA)**. Every task is **one Markdown file**. HTA (on his phone
and PC) reads and writes these same files, so a small mistake can make a task vanish, show the wrong title or open
read-only. Follow these rules exactly. When you're unsure, ask Geoff instead of guessing.

> Master copy: `docs/task-folder-README.md` in the `html-todo-app` repository. Edit the master, then copy it here.

## The 8 rules people (and Claudes) break most

1. **Always put the title in single quotes.** A `:` or `#` in an unquoted title breaks the whole file.
   Double any `'` inside it: `title: 'Geoff''s birthday: buy cake'`.
2. **Marking a task done means two lines:** `status: done` **and** `completed: YYYY-MM-DD` (today).
   Also delete the task's `remind:` line if it has one (`remind_text` stays).
   Reopening it means `status: open` **and** deleting the `completed:` line.
3. **Don't mark a task with a `repeat:` line done.** Let Geoff tick it in the app (it moves the date forward or makes the next copy).
4. **Only the keys listed below, in that order, with those exact values.** No `tags`, `priority`, `notes`, `created`,
   `list`, `doing`, `todo`, times in `due` or `completed`, etc. (Times belong only in `remind`.)
5. **Nothing but task files here.** No reports, images, HTML, notes, exports or "Claude outputs". Save those anywhere else.
6. **Never touch** `.trash/`, `_todo.json`, or any file or folder whose name starts with `.` or `_`.
7. **Don't delete task files.** To get rid of a task, set `status: archived` (hidden) or `status: done`. If it truly has
   to go, ask Geoff to delete it in the app (the app keeps a copy he can restore).
8. **Re-read a file right before you write it.** If it changed since you last read it, start over from the new text.
   Change only the lines you mean to change: keep every other line, the body, unknown keys and the line endings exactly
   as they are. Save as UTF-8 **without** a byte-order mark.

## Where tasks live

- **The folder a file is in is its list.** `Real Todo/call-dad.md` is in the list *Real Todo*. Files directly in this
  folder are in the list shown as "/ (root)". Only **one level** of folders: files deeper down are ignored.
- **A new list = a new folder** (just create it; the app picks it up). Folder names: no `/ \ : * ? " < > |`, not starting
  with `.` or `_`, no trailing space or dot, not a Windows reserved name (`CON`, `NUL`, …), unique ignoring case.
- **Not tasks:** `README.md`, names starting with `_` or `.`, and anything in a folder starting with `.` (e.g. `.trash/`).

## A task file

```markdown
---
id: t-20261212-k3x9
title: 'Fix gate latch'
status: open
prefix: checkbox
parent: t-20261210-ab12
order: 3
due: 2026-12-20
remind: 2026-12-20 09:00
repeat: weekly on mon, thu
completed: 2026-12-21
---
Free-form Markdown notes. Checklist lines look like this:
- [ ] buy a new latch
- [x] measure the post
```

Keys, **in this order**. Leave out any optional key you don't need (don't write it empty).

| Key | Required | Value |
|---|---|---|
| `id` | yes | `t-` + the date it was created as `YYYYMMDD` + `-` + 4 random lowercase letters/digits, e.g. `t-20261212-k3x9`. Must be unique across the whole folder. **Never change an existing id.** |
| `title` | yes | The text shown in the app, in single quotes (rule 1). |
| `status` | yes | `open`, `active`, `done` or `archived`. Nothing else. |
| `prefix` | no | `checkbox` (default), `bullet` or `none`: the mark in front of the task in the list. |
| `collections` | no | The task's **tags**: a list of plain words, e.g. `[1, errands]`. **No `#`** (in YAML a `#` starts a comment, so the tag is lost). Number tags (`1`, `2`, `10`) order the day when Geoff sorts *By tags* (numbers first, then words). |
| `parent` | no | The `id` of the parent task, which makes this a **subtask**. The parent must be in the **same folder**. |
| `order` | yes for new tasks | A number; position among its siblings (same folder, same parent). New task: one more than the highest sibling. Decimals are fine (`3.5` to slot between 3 and 4). |
| `due` | no | The deadline: `YYYY-MM-DD`, a real date. No times, no words. Changing it may mean changing `remind` too ("Reminders" 5). |
| `remind` | no | When to start or be reminded (independent of `due`, the deadline): a date `2026-12-20` (only shows in the lists), or a date and 24-hour local time `2026-12-20 09:00` (HTA and HTA Alarms ring). Several: one sorted list on the same line, e.g. `[2026-12-18, 2026-12-20 17:00]`. See "Reminders" below. |
| `remind_text` | no | What the reminder says, in single quotes. Leave it out to have the title used. Only with a `remind`. |
| `repeat` | no | Works only with a `due`. One of the phrases below. |
| `series` | no | Set by the app on recurring "keep copies" tasks. Don't add or change it. |
| `completed` | when done | `YYYY-MM-DD`. Present exactly when `status: done` (rule 2). |
| `demoted_into` | no | Set by the app. Don't add or change it. |

Any other key you find in a file: **leave it exactly as it is**, and don't add new ones.

### `repeat:` phrases the app understands

`daily` · `every N days` · `weekdays` · `weekly` (on the due date's weekday) · `weekly on mon, thu` ·
`every N weeks` · `every N weeks on mon` · `monthly` · `monthly on day N` · `monthly on last day` ·
`every N months` · `every N months on day N` · `every N months on last day` · `yearly` · `every N years`

Optional endings, after a comma: `, keep copies` (each completion leaves a done copy) and **one** of `, catch up` or
`, after done`. Example: `repeat: monthly on day 1, after done`. Pick a `due` that fits the schedule (e.g. a 1st for
`monthly on day 1`). Anything else isn't understood: the task gets a warning and won't repeat.

## How to do each thing

**Create a task**
1. Pick the folder (list). Make the `id` (today's date + 4 random characters) and check no file in the whole folder
   already uses it.
2. **File name** = the title turned into a slug: lowercase; every run of characters that isn't a letter or digit
   becomes one `-`; no `-` at the start or end; cut to 40 characters (then drop a trailing `-`); then `.md`.
   If the slug is `readme`, `claude`, `agents`, `con`, `prn`, `aux`, `nul`, `com1`–`com9` or `lpt1`–`lpt9`, add `-task`.
   If that name is already taken in the folder (ignoring case), add `-2`, `-3`, …
   Example: `'Call Bliss Dental: replace crown'` → `call-bliss-dental-replace-crown.md`.
3. Write the frontmatter as above (`status: open`, an `order`), then the notes.

**Add a subtask:** a new task file in the **same folder** as the parent, with `parent: <the parent's id>` and an `order`
among that parent's other subtasks.

**Edit a task:** change only the lines you need. **Changing the title never renames the file** (Geoff can do that in the
app with ⋯ → *Rename file to match title*; don't rename files yourself).

**Complete / reopen:** rule 2. Subtasks are separate files; complete each one you mean to.

**Move a task to another list:** move the file into the other folder, **together with all its subtasks' files**
(and theirs). Don't change anything inside the files. Don't move only a subtask on its own.

**Delete:** rule 7.

**Reminders** (only when Geoff asks for one)
1. **Check `_todo.json` first (read it, don't edit it).** `"format": 4` → **don't add reminders**. `"format": 5` → only
   add plain ones with a time (`2026-12-24 09:00`). `"format": 6` → every kind below is fine. If the folder isn't there
   yet, ask Geoff to add the first reminder of that kind in the app, which moves the folder to the next format.
2. **Edit only the `remind` line** (and `remind_text` if asked). Every other line, the key order, quotes, comments, the
   body and the line endings stay exactly as they are. A new `remind` line goes right after `due` (no `due`: right
   after `order`).
3. **One reminder** is one of these (two-digit hours and minutes, 24-hour local time):
   - `2026-12-24`: a date only. It shows in the lists and never rings.
   - `2026-12-24 09:00`: rings and is spoken. `2026-12-24 09:00 silent`: the popup without the voice.
   - `2026-12-22 09:00 due-2@09:00`: **relative**, here 2 days before the due date at 09:00. First the actual date and
     time (work it out from `due`), then the rule. `due+0@09:00` = on the due date; `due-2` without `@` = a date only.
     Only on a task with a `due`.
   Several: `remind: [2026-12-20, 2026-12-24 17:00]`, sorted, no duplicates, all on that one line.
4. **Remove a reminder** by taking it out of the list; **remove the last one** by deleting the `remind` line (and
   `remind_text`). Never leave `remind:` empty.
5. **If you change `due`** on a task with relative reminders, work out their first part again from the rule, in the same
   edit (a time that is already past: leave the time out, keep the rule). If you remove `due`, drop the rule and keep
   the date and time. Other reminders never move.
   **Repeating tasks** (a `repeat:` line): give them relative reminders, because the others are removed when Geoff ticks
   the task. Don't move anything yourself when a date rolls forward; the app does it.
6. Only `open` and `active` tasks ring. The phone checks for changes every 15 minutes, so a reminder set less than 15
   minutes ahead may ring a little late.

## Before you finish

- [ ] Every title you wrote is in single quotes.
- [ ] Every `status: done` has a `completed:` date, and no open task has one.
- [ ] Keys are in the order of the table; no new keys; dates are real `YYYY-MM-DD`.
- [ ] Every reminder is one of the forms under "Reminders"; several are one sorted list on the line; relative ones match the `due`.
- [ ] Subtasks are in the same folder as their parent.
- [ ] You left nothing in this folder that isn't a task file.

If you can run Python on Geoff's home PC, check your work with:
`python C:\dev\github.com\gvd1024\html-todo-app\tools\check_tasks.py` (it only reads; it should say 0 errors, 0 warnings).
