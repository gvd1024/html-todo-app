/* ---------------- the types of storage (R4-2) ----------------
   HTA can open tasks from several kinds of places: a folder on the PC, a cloud service, the demo. Each kind describes
   itself in its own folder and adds itself to PLACES. Shared code never asks "which service is this?"; it asks the place
   that is open (S.place). A new service = a new folder with a store (see contract.js) and a place. Nothing shared changes.
   A place has:
     id, name              id = what the setting todo.source says, and its store's `kind`
     online                true: needs the internet, so the Network lock turns it off
     open()                start-up: open the task folder, or show the start screen
     startButton()         its button on the start screen: { label, primary, run } or null
     startTitle, startText()    the start screen when this place is chosen in Settings (optional)
     settingsLabel, settingsOff(), settingsFields()     its choice in Settings; can't be picked here; its own fields
     settingsChanged(), saveSettings(), afterSettings()     (optional; without afterSettings the page reloads)
     icon, tip(store)      the status icon while it's open
     restoreHint           how to get back a folder that was deleted outside HTA
     deleteNote, renameNote     a sentence to add when a task is deleted, or its file renamed ('' = nothing to add)
     folderGone(error)     the task folder itself is gone: offer what can be done (optional)
   and, when it needs a sign-in:
     user(), canSignIn(), signIn(), signOut()
   HTA opens one place at a time. Everything a place remembers is inside it, so a second one could be open next to it. */
const PLACES = [];                                     // in the order Settings shows them = the order of the files in page.html
const placeById = id => PLACES.find(p => p.id === id);
const chosenPlace = () => placeById(ls.get('todo.source', '')) || PLACES[0];      // what Settings says; the first one by default
const choosePlace = place => ls.set('todo.source', place.id);                         // open this one from now on
const onlineNames = () => PLACES.filter(p => p.online).map(p => p.name).join(' and ');
