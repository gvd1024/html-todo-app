# R4-1 — build report (2027-01-01): the page split into source files

**Released 2027-01-01** (built on the branch `r4-1-split`), build **2027-01-01a**, data format 6 (unchanged). Geoff's PC test passed. `HTA-Data` wasn't touched.

## What's built
- **`src/`:** 50 files: the page's frame (`page.html`), the styles and 48 script files in `core/`, `store/`, `tasks/`, `sync/`, `ui/` and `boot/`. The list is in the code map in `CLAUDE.md`.
- **`tools/build.py`:** joins them into `app/index.html`. Plain Python, no packages. It stops, with a clear message, when:
    - a file is missing, forgotten or included twice
    - `app/index.html` was edited by hand, so those edits can't be lost silently
- **`.gitattributes`:** `src/` and `app/index.html` have LF line endings on every computer.
- **Test group `build`,** and `web-tests.yml` also runs when `src/` or the build script changes.
- **Docs:** `CLAUDE.md` (code map, testing, rule 16 on composition), both READMEs, and the work-pack guide: edit `src/`, never the built page.

## Proof that nothing changed
- Joining the files gives the old `app/index.html` back **byte for byte**. The new page differs in two lines: the "generated" note and the build number.
- **Full suite on Geoff's PC: 1465 passed, 0 failed** (1456 before, plus 9 for the build), served and from disk.
- **GitHub: 1465 passed, 0 failed,** after one test was fixed. It tapped the middle of a title at the largest text size on a 360 px screen. In early January, yesterday's date includes the year ("12/31/26") and covers that spot. The old `main` fails the same test on January 1, so the split isn't the cause.

## What differs from the brief
- **One `page.html`** with `@include` lines instead of `head.html` and `body.html`: the order is in one place, and no file holds half a tag.
- **More, smaller files** than the suggested list, cut where the topic changes. `store/scope.js` (which device copy belongs to which store) is on its own because R4-2 works on it.

## Good to know
- The files still share one scope. They are easier to find your way in, but nothing stops one file from using another's names yet. R4-2 draws the first real boundary, around storage.
- The comment at the top of the script still describes an older data format (`list`, format 2). Left alone here, because this step changes nothing.

## Not checked
- A real phone, real OneDrive and the Microsoft sign-in. The code is the same, so the risk is low.
- Whether the work PC has Python. Without it, changes made there go home as `src/` diffs.
- A work pack. `make_work_pack.py` still finds the build number the same way, but it needs a clean working tree, and Bitdefender keeps removing `Voice.kt` on the home PC.

## Your test (PC, about 5 minutes)
1. Open `http://localhost:8000/app/` with the folder set to `HTA-Test`. The header says 2027-01-01a.
2. Open the folder "Step 1 test": tick "Test A" off, then Undo.
3. Open "Test B", change its due date and add a line to the notes, Save & close. Open it again: both are there.
4. Tick "Test C" (repeats daily): it moves to tomorrow. Undo.
5. Reload the page: everything is still as you left it.
