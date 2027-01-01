# HTA's source code: where everything is

HTA is one web page that shows a folder of task files. Each task is a plain text file (`.md`). These source files are joined into that one page, `app/index.html`.

**To change HTA:** edit the files here, then run `python tools/build.py`. Never edit `app/index.html` itself.

## The folders

| Folder | What it does |
|---|---|
| `startup/` | Basic settings, and opening the app |
| `tasks/` | The rules for tasks: reading a task file, dates, repeats, reminders, Done, trash |
| `saving/` | Loading and saving tasks, and noticing changes made somewhere else |
| `storage/shared/` | What every type of storage must be able to do, and the list of types |
| `storage/pc-folder/` | Task files in a folder on the PC |
| `storage/onedrive/` | Everything about OneDrive, with the Microsoft sign-in. No other folder mentions it |
| `storage/demo/` | Sample tasks for trying HTA out; nothing is saved |
| `screens/list/` | The task list |
| `screens/editor/` | The screen for editing one task |
| `screens/dialogs/` | Everything that opens on top: menus, settings, reminder popups |

Two files are on their own: `page.html` (the page's layout, and the order the files run in) and `styles.css` (colors and sizes).

## Where to start reading
1. `tasks/parse.js`: how a task file becomes a task, and back.
2. `storage/shared/contract.js`: what HTA asks of any storage.
3. `storage/demo/mem.js`: the simplest storage. Then compare it with `storage/pc-folder/folder.js`.
4. `saving/load-save.js`: how tasks are loaded and saved.
5. `screens/list/list.js`: how the list is drawn.

## What happens when you tick a task off
1. `screens/list/list-actions.js` notices the tap.
2. `tasks/done.js` decides what changes. For a repeating task, `tasks/repeat.js` works out the next date.
3. `saving/save-action.js` saves it, and starts again from the newest version if the file changed elsewhere. `saving/load-save.js` changes only the lines that are different.
4. The open storage writes it: a PC folder, OneDrive or the demo.
5. `screens/list/list.js` draws the list again, and `screens/list/undo-bar.js` offers Undo.

## Every file

### `startup/`
- `setup.js`: version numbers, phone or PC, text size, the app's shared state, the types of errors
- `start.js`: the start screen, and opening a storage
- `links.js`: links that open a task, and the link to HTA Alarms on Android
- `boot.js`: the last file to run; it starts everything

### `tasks/`
- `parse.js`: reads and writes a task file
- `line-edit.js`: changes single lines and leaves the rest of the file alone
- `helpers.js`: subtasks, order, ids, file names
- `remind.js`: reminder rules
- `repeat.js`: repeating tasks and their next date
- `done.js`: ticking off and unticking
- `tags.js`: tidying and sorting tags
- `trash.js`: keeps a copy before a file is deleted or replaced, and restores it

### `saving/`
- `load-save.js`: loads all tasks; saves, moves and deletes task files
- `poll.js`: checks for changes made outside this window
- `save-action.js`: saves Done, a date, tags and their Undo; if a file changed elsewhere, applies the change to the newest version
- `conflict.js`: the "Changed elsewhere" box, for when a person has to choose

### `storage/`
- `shared/contract.js`: the list of things every storage can do, and which files count as tasks
- `shared/cache.js`: the copy of the task files kept in the browser, for a quick start
- `shared/places.js`: the list of storage types, and what each one tells HTA about itself (name, settings, messages, sign-in)
- `shared/scope.js`: moves what this device keeps for a folder to a new label
- `pc-folder/folder.js`: reads and writes files in a folder on the PC
- `pc-folder/pc-folder-place.js`: choosing that folder, and its settings and messages
- `onedrive/onedrive.js`: reads and writes files in OneDrive
- `onedrive/onedrive-place.js`: opening it, signing in and out, and its settings and messages
- `onedrive/auth-microsoft.js`: talks to Microsoft's sign-in library
- `onedrive/sign-in-window.js`: runs first in the page, for the small sign-in window
- `onedrive/libraries.html`: loads Microsoft's sign-in library
- `demo/mem.js`: the demo storage, in memory only
- `demo/demo-place.js`: opening the demo, and its messages
- `demo/sample-data.js`: the sample tasks

### `screens/list/`
- `list.js`: draws the list and the Today view
- `list-popups.js`: the bar above the list, and the date, tag, folder and filter popups
- `list-actions.js`: taps and keys in the list
- `list-gestures.js`: hold and slide on a date or tag
- `drag.js`: dragging a task to another place
- `row-menu.js`: a task's ⋮ menu: move, delete and more
- `folders.js`: choosing, adding and renaming folders
- `quick-add.js`: the "Add a task" box
- `done-mark.js`: the short checkmark after Done on a repeating task
- `undo-bar.js`: the Undo bar
- `status-icon.js`: the saving and connection icon, and error messages

### `screens/editor/`
- `editor.js`: the notes editor and its toolbar
- `editor-save.js`: opens, fills, saves and closes the editor
- `editor-fields.js`: the title, repeat and folder fields
- `editor-reminders.js`: the Remind section
- `editor-tags.js`: the Tags box, and closing with a click outside
- `date-picker.js`: the date and time picker for reminders
- `status-button.js`: the done / active button
- `drafts.js`: keeps unsaved changes safe
- `rename-file.js`: renames a file to match its title
- `promote-demote.js`: turns a checklist line into a task, and back

### `screens/dialogs/`
- `modal.js`: the base every dialog uses
- `app-menu.js`: the ⋯ menu and search
- `settings.js`: Settings and Diagnostics
- `recently-deleted.js`: Recently deleted, with Restore
- `reminder-popup.js`: the reminder popup

## Adding another storage service
1. Make a folder for it in `storage/`, with a store (the list in `shared/contract.js`) and a place (the list in `shared/places.js`).
2. Add its files to `page.html`, next to the other storage files.

Nothing else changes. `tools/build.py` can also leave a storage folder out of the page.
