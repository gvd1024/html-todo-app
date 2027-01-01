# R4-2 report: OneDrive in its own module
**Released 2027-01-01** (built on the branch `r4-2-onedrive-module`), build **2027-01-01e**, data format 6 (unchanged).

## What changed
- Everything about OneDrive is in `src/storage/onedrive/`: reading and writing files, opening the folder, signing in and out, its settings and messages, the script for the small sign-in window, and the line that loads Microsoft's library.
- New: `src/storage/shared/places.js`, the list of storage types. Each type (OneDrive, PC folder, demo) describes itself there. Screens ask the one that's open (`S.place`) and never check which service it is.
- The two Microsoft library files moved to `app/vendor/onedrive/`, byte for byte the same.
- Nothing should look or work differently. No change to task files or the data format.

## Choices
- **Q2 = B (Geoff, 2027-01-01):** one place at a time, with room for a shared family folder in cloud storage later. What a OneDrive place remembers is inside it, so a second one doesn't mix with the first (tested for sign-in, folder and settings; two open at once isn't built).
- **No copies of the Microsoft files at the old address.** The installed app always asks for the newest page. A browser tab without the service worker could use a page up to 10 minutes old; if its sign-in library is missing, reloading fixes it. Not tested on the live site.
- **The build can leave a storage folder out** (`build.joined(without=...)`), used only by a test for now. HTA No Cloud Service (R4-10) stays parked.

## Checks
- 1634 automated tests passed on Geoff's PC. New: test group `r42`, and two checks in `build` that fail when OneDrive is named outside its folder or a screen asks which storage is open.
- **Upgrade, once by hand-written script:** the live page (2027-01-01d), then this one, in the same browser: 31 of 31 files came from the device copy, none downloaded, no new sign-in, same settings, unsaved edit offered. Going back to the old page worked too. PC and phone size, plus a PC folder.
- **Looks:** start screen, menu, Settings and status, 10 screens each at PC and phone size: same words and same pixels as the live page.
- **Without the OneDrive folder:** the page starts, works with a PC folder in the browser's test storage, and makes no request to another address.

## Not checked
- A real phone: Geoff checks it after the release. (The real Microsoft sign-in and sign-out worked in his PC test. After signing out, Microsoft's own page stayed open instead of returning to HTA; the sign-out steps are the same as before.)
- A real `C:\` folder with the page that leaves OneDrive out.
