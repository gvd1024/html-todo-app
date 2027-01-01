/* ---------------- start-up / storage choice ---------------- */
async function useStore(store, place = placeById(store.kind)){
  if (S.editing) closeDrawer(true);
  S.place = place; let notReady = null;
  try { await store.prepare?.(); } catch (e){ notReady = e; }
  const name = store.scopeName(), scope = store.copyScope && ls.get('todo.deviceCopy', true) && window.indexedDB ? await store.copyScope() : null;
  if (scope){                                                                     // R2-7 A: keep a copy on this device
    store = new CachedStore(store, scope);
    navigator.storage?.persist?.().catch(() => {});
  }
  guardWrites(store); S.tooNew = 0; $('#ro-bar').hidden = true;
  S.store = store; S.signedOut = false; S.list = ls.get('todo.list', '');
  S.draftScope = scope || name;                       // R2-8 Overwritten C
  let fromCopy = false;
  if (store.warm){ const recs = await store.warm(); if (recs.length){ buildFrom(recs); syncLists(); render(); fromCopy = true; } }
  if (store.cachedLayer && !fromCopy){                // T2-4: nothing on this device yet — say what's happening while every file downloads once
    S.firstFill = { n:0, total:0 };                   // T3-2: until it's done the half-loaded list can't be acted on (render, quick-add, list picker)
    store.onProgress = (n, total) => { if (S.store !== store || !S.firstFill) return; S.firstFill = { n, total }; render(); };
  }
  S.folderGone = false;
  try { if (notReady && !(notReady instanceof OfflineError)) throw notReady; await loadAll(); }
  catch (e){
    if (store.cachedLayer) store.onProgress = null;
    S.firstFill = null;
    if (fromCopy && e instanceof OfflineError){            // no connection: keep showing this device's copy, keep retrying
      S.offline = true; setStat(); toast("Offline — showing this device's saved copy"); schedulePoll(); return;
    }
    S.store = null; render();
    if (e instanceof AuthError){                  // remembered account, but the service wants a fresh sign-in (e.g. 24 h limit)
      logNote('sign-in: background renewal failed (' + e.message + ')');       // R2-6 C: no automatic redirect any more
      S.signedOut = true; showStart('Your sign-in expired — tap Sign in to continue.');
      return;
    }
    showStart(e instanceof FolderError ? e.message : e instanceof OfflineError ? "You're offline — connect and reload." : 'Could not load the task files: ' + e.message); if (e instanceof FolderGone) S.place.folderGone?.(e); return; }
  if (store.cachedLayer) store.onProgress = null;
  if (!store.demo && S.tasks.size === 0 && !S.cfgVersion) offerSeed();
  restoreDraft();
  offerDrafts();                                      // R2-8 Overwritten C
  schedulePoll();
}
function showStart(msg){
  const at = chosenPlace();
  S.store = null; render();
  $('#list-label').textContent = 'HTML-ToDo-App';
  fitListName();
  const buttons = PLACES.map(p => [p.id, p.startButton()]).filter(([, b]) => b)
    .map(([id, b]) => `<button ${b.primary ? 'class="primary" ' : ''}data-start="${id}">${b.label}</button>`).join('');
  $('#rows').innerHTML = `<div class="start">
    <h2>${at.startTitle || 'Choose your task files'}</h2>
    <p>${msg ? esc(msg) : at.startText?.() || 'Open a folder of task files.'}</p>
    <div class="btns">${buttons}<button data-start="settings">Settings…</button></div></div>`;
}
$('#rows').addEventListener('click', e => {
  const b = e.target.closest('[data-start]'); if (!b) return;
  if (b.dataset.start === 'settings') settingsDialog(); else placeById(b.dataset.start).startButton()?.run();
});
/* signing in and out belongs to the place that's open (storage/shared/places.js) */
const signIn = () => S.place?.signIn?.();
$('#d-signin').onclick = () => signIn();
function reauth(){                       // session gone mid-use (S-5): the tasks stay on screen; a tap signs in again (R2-6 C)
  if (S.signedOut) return;                // already handled — don't repeat on every poll
  S.signedOut = true; setStat(); logNote('sign-in: expired mid-session');
  toast('Sign-in expired — tap the status icon to sign in again.');
}
function offerSeed(){
  modal(`<h3>This folder has no task files</h3><p>Write the sample tasks here so you have something to try? (About 15 small <code>.md</code> files and <code>_todo.json</code>.)</p>
    <div class="btns"><button data-a="no">Start empty</button><button class="primary" data-a="yes">Add sample tasks</button></div>`,
    async a => { closeModal(); if (a !== 'yes') { await saveConfig(); return; }
      try { for (const [name, text] of Object.entries(sampleFiles())) await S.store.create(name, text); } catch (e){ storeError(e, 'sample tasks'); }
      await loadAll(); toast('Sample tasks written to the folder'); });
}

