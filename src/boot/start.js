/* ---------------- start-up / storage choice ---------------- */
async function useStore(store){
  if (S.editing) closeDrawer(true);
  let noRoot = null;                                                              // R3-8: the folder's id first (by name, only when this device doesn't know it yet)
  if (store.kind === 'onedrive' && store.rootId && !store._rootId){ try { await store.rootId(); } catch (e){ noRoot = e; } }
  const scope = store.snapshot && ls.get('todo.deviceCopy', true) && window.indexedDB ? await deviceCopyScope(store) : null;
  if (scope){                                                                     // R2-7 A: keep a copy on this device
    store = new CachedStore(store, scope);
    navigator.storage?.persist?.().catch(() => {});
  }
  guardWrites(store); S.tooNew = 0; $('#ro-bar').hidden = true;
  S.store = store; S.signedOut = false; S.list = ls.get('todo.list', '');
  S.draftScope = scope || (store.kind === 'demo' ? 'demo' : store.kind === 'onedrive' ? `onedrive|${S.auth?.user?.() || ''}|${store._rootId ? 'id:' + store._rootId : store.folder.toLowerCase()}` : `local|${store.name}`);   // R2-8 Overwritten C
  let fromCopy = false;
  if (store.warm){ const recs = await store.warm(); if (recs.length){ buildFrom(recs); syncLists(); render(); fromCopy = true; } }
  if (store.cachedLayer && !fromCopy){                // T2-4: nothing on this device yet — say what's happening while every file downloads once
    S.firstFill = { n:0, total:0 };                   // T3-2: until it's done the half-loaded list can't be acted on (render, quick-add, list picker)
    store.onProgress = (n, total) => { if (S.store !== store || !S.firstFill) return; S.firstFill = { n, total }; render(); };
  }
  S.folderGone = false;
  try { if (noRoot && !(noRoot instanceof OfflineError)) throw noRoot; await loadAll(); }
  catch (e){
    if (store.cachedLayer) store.onProgress = null;
    S.firstFill = null;
    if (fromCopy && e instanceof OfflineError){            // no connection: keep showing this device's copy, keep retrying
      S.offline = true; setStat(); toast("Offline — showing this device's saved copy"); schedulePoll(); return;
    }
    S.store = null; render();
    if (e instanceof AuthError){                  // remembered account, but Microsoft wants a fresh sign-in (e.g. 24 h limit)
      logNote('sign-in: background renewal failed (' + e.message + ')');       // R2-6 C: no automatic redirect any more
      S.signedOut = true; showStart('Your sign-in expired — tap Sign in to continue.');
      return;
    }
    showStart(e instanceof FolderError ? e.message : e instanceof OfflineError ? "You're offline — connect and reload." : 'Could not load the task files: ' + e.message); if (e instanceof FolderGone) folderGoneAsk(e); return; }
  if (store.cachedLayer) store.onProgress = null;
  if (store.kind !== 'demo' && S.tasks.size === 0 && !S.cfgVersion) offerSeed();
  restoreDraft();
  offerDrafts();                                      // R2-8 Overwritten C
  schedulePoll();
}
function showStart(msg){
  const src = ls.get('todo.source', 'onedrive');
  S.store = null; render();
  $('#list-label').textContent = 'HTML-ToDo-App';
  fitListName();
  $('#rows').innerHTML = `<div class="start">
    <h2>${src === 'onedrive' ? 'Sign in to your OneDrive' : 'Choose your task files'}</h2>
    <p>${msg ? esc(msg) : src === 'onedrive' ? `Your tasks are plain <code>.md</code> files in the OneDrive folder <b>${esc(ls.get('todo.folder', DEFAULT_FOLDER))}</b>. The same files open on your phone and PC.` : 'Open a folder of task files.'}</p>
    <div class="btns">
      ${src === 'onedrive' && !window.__NETLOCK__ ? '<button class="primary" data-start="signin">Sign in with Microsoft</button>' : ''}
      ${window.showDirectoryPicker ? '<button data-start="local">Open a local folder…</button>' : ''}
      <button data-start="demo">Try the demo data</button>
      <button data-start="settings">Settings…</button>
    </div></div>`;
}
$('#rows').addEventListener('click', e => {
  const b = e.target.closest('[data-start]'); if (!b) return;
  const a = b.dataset.start;
  if (a === 'signin') signIn();
  else if (a === 'local'){ ls.set('todo.source', 'local'); pickLocalFolder(); }
  else if (a === 'demo'){ ls.set('todo.source', 'demo'); useStore(new MemStore(sampleFiles())); }
  else if (a === 'settings') settingsDialog();
});
/* R2-6 C: sign in on a tap. A popup first (the app window stays put, so Chrome can't switch it to desktop mode);
   if the popup can't open or can't report back, the old redirect. After one failed popup this session, go straight
   to the redirect, so a phone where popups don't work isn't stuck. */
async function signIn(){
  if (!S.auth || S.signingIn) return;
  if (S.auth.signInPopup && !sessionStorage.getItem('todo.popupFailed')){
    S.signingIn = true; let account = null, why = '';
    try { account = await S.auth.signInPopup(); } catch (e){ why = e.errorCode || e.message || 'error'; }
    S.signingIn = false;
    if (account){ logNote('sign-in: popup ok'); return afterSignIn(account); }
    logNote('sign-in: popup failed (' + why + ')'); sessionStorage.setItem('todo.popupFailed', '1');
    if (/user_cancelled/.test(why)){ toast('Sign-in window closed — tap Sign in again to retry.'); return; }
  }
  logNote('sign-in: redirect');
  stashDraft(); S.redirecting = true;
  $('#rows').innerHTML = '<div class="start"><h2>Signing in…</h2><p>Taking you to Microsoft.</p></div>';
  Promise.resolve(S.auth.signIn()).catch(e => { S.redirecting = false; showStart('Sign-in failed: ' + (e.errorCode || e.message)); });
}
async function afterSignIn(account){
  ls.set('todo.everSignedIn', true); if (account?.username) ls.set('todo.lastUser', account.username);
  S.signedOut = false;
  if (S.store?.kind === 'onedrive'){ setStat(); toast('Signed in again'); poll(true); }      // mid-session: carry on where you were
  else await useStore(oneDriveStore());
}
/* T1-8: signing out also removes this account's task files from the device copy (they'd otherwise stay in the browser) */
async function signOut(){
  if (S.editing && isDirty()) return toast('Save or close the open task first.');
  const user = S.auth?.user?.() || '';
  clearTimeout(pollTimer); if (S.store?.cachedLayer) S.store.usable = false;        // nothing more goes into the copy
  try { if (window.indexedDB) await devCache.dropScopes(s => String(s).startsWith(`onedrive|${user}|`)); } catch (e){ console.warn('device copy: not cleared', e); }
  S.redirecting = true; S.auth.signOut();
}
$('#d-signin').onclick = () => signIn();
function reauth(){                       // session gone mid-use (S-5): the tasks stay on screen; a tap signs in again (R2-6 C)
  if (S.signedOut) return;                // already handled — don't repeat on every poll
  S.signedOut = true; setStat(); logNote('sign-in: expired mid-session');
  toast('Sign-in expired — tap the status icon to sign in again.');
}
async function startOneDrive(){
  S.auth = window.__TEST_AUTH__ || new MsalAuth(ls.get('todo.clientId', DEFAULT_CLIENT_ID));
  let account = null, redirectReturn = false;
  try { ({ account, redirectReturn } = await S.auth.init()); }
  catch (e){ showStart('Sign-in problem: ' + (e.errorCode || e.message) + (/redirect_uri|AADSTS50011/i.test(e.message) ? ` — this page's address (${REDIRECT}) must be added to the Azure app registration.` : '')); return; }
  if (redirectReturn) logDevice('back from Microsoft (redirect)');     // R2-6: does the redirect bring desktop mode with it?
  if (!account && ls.get('todo.everSignedIn', false) && S.auth.silent){      // R2-6 C: renew in the background first
    try { account = await S.auth.silent(); logNote('sign-in: background renewal ok'); }
    catch (e){ logNote('sign-in: background renewal failed (' + (e.errorCode || e.message) + ')'); }
  }
  if (account){
    ls.set('todo.everSignedIn', true); if (account.username) ls.set('todo.lastUser', account.username);
    await useStore(oneDriveStore());
  } else if (ls.get('todo.everSignedIn', false)){
    S.signedOut = true; showStart('Your sign-in expired — tap Sign in to continue.');   // no automatic redirect (R2-6 C)
  } else { S.signedOut = true; showStart(); }
}
/* R2-4: the default local task folder is <root>\data, next to the build folder (<root>\html-todo-app-<build>\app\index.html).
   A page can't open a folder by path, so the app shows the path to paste into the folder dialog, then checks the pick. */
function suggestedLocalPath(href = location.href){
  let u; try { u = new URL(href); } catch { return null; }
  if (u.protocol !== 'file:') return null;
  const parts = decodeURIComponent(u.pathname).split('/').filter(Boolean); parts.pop();          // drop index.html
  if ((parts[parts.length - 1] || '').toLowerCase() === 'app') parts.pop();                       // drop app
  parts.pop();                                                                                    // drop the build folder
  if (!parts.length) return null;
  const win = /^[a-z]:$/i.test(parts[0]);
  return win ? parts.concat(LOCAL_FOLDER).join('\\') : (u.host ? '\\\\' + u.host + '\\' + parts.concat(LOCAL_FOLDER).join('\\') : '/' + parts.concat(LOCAL_FOLDER).join('/'));
}
async function folderLooks(dir){                       // what's in a picked folder (top level only)
  const r = { tasks:false, app:false };
  try { for await (const [name, h] of dir.entries()){
    if (h.kind === 'file' && isStorePath(name)) r.tasks = true;
    if ((h.kind === 'file' && /^index\.html$/i.test(name)) || (h.kind === 'directory' && /^(app|vendor)$/i.test(name))) r.app = true;
  } } catch {}
  return r;
}
function pickLocalFolder(){
  if (!window.showDirectoryPicker) return toast("This browser can't open local folders — use Chrome or Edge on desktop.");
  const path = suggestedLocalPath();
  modal(`<h3>Choose your task folder</h3>
    ${path ? `<p>Your tasks go in a folder named <b>${LOCAL_FOLDER}</b> next to the app's build folder:</p>
      <p><input type="text" id="lf-path" readonly value="${esc(path)}" style="width:100%"></p>
      <p style="font-size:13px;color:var(--muted)">In the next window, paste this into the address bar and press Enter, then click <b>Select Folder</b>. The first time, go to the folder above it and use <b>New folder</b> to create <b>${LOCAL_FOLDER}</b>.</p>`
    : `<p>Pick the folder that holds your task files (for example one named <b>${LOCAL_FOLDER}</b>).</p>`}
    <div class="btns"><button data-a="cancel">Cancel</button>${path ? '<button data-a="copy">Copy path</button>' : ''}<button class="primary" data-a="pick">Choose folder…</button></div>`,
    async a => {
      if (a === 'copy'){ const i = $('#lf-path'); i.select();
        try { await navigator.clipboard.writeText(path); toast('Path copied'); } catch { document.execCommand?.('copy'); toast('Path selected — press Ctrl+C'); } return; }
      closeModal(); if (a !== 'pick'){ if (!S.store) showStart(); return; }
      let dir;
      try { dir = await window.showDirectoryPicker({ id:'task-board', mode:'readwrite' }); }
      catch (e){ if (e.name !== 'AbortError') toast('Could not open folder: ' + e.message); else if (!S.store) showStart(); return; }
      const looks = await folderLooks(dir);
      const named = dir.name.toLowerCase() === LOCAL_FOLDER;
      if (looks.app || (!named && !looks.tasks)){
        const why = looks.app ? `“${esc(dir.name)}” looks like the app's own folder, not a task folder.`
          : `“${esc(dir.name)}” has no task files and isn't named <b>${LOCAL_FOLDER}</b>.`;
        modal(`<h3>Use this folder?</h3><p>${why}</p>
          <div class="btns"><button data-a="again">Choose another</button><button data-a="use">Use it anyway</button></div>`,
          b => { closeModal(); if (b === 'use') openLocalDir(dir); else pickLocalFolder(); }, { noDismiss:true });
        return;
      }
      openLocalDir(dir);
    }, { sheet:true });
}
async function openLocalDir(dir){
  try { await idb.set('dir', dir); } catch {}
  try { await useStore(new FsStore(dir)); } catch (e){ toast('Could not open folder: ' + e.message); if (!S.store) showStart(); }
}
const idb = {
  open(){ return new Promise((res, rej) => { const r = indexedDB.open('task-board', 1); r.onupgradeneeded = () => r.result.createObjectStore('kv'); r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); }); },
  async get(k){ const db = await this.open(); return new Promise(res => { const q = db.transaction('kv').objectStore('kv').get(k); q.onsuccess = () => res(q.result); q.onerror = () => res(undefined); }); },
  async set(k, v){ const db = await this.open(); return new Promise(res => { const tx = db.transaction('kv','readwrite'); tx.objectStore('kv').put(v, k); tx.oncomplete = res; tx.onerror = res; }); },
};
async function tryRestoreFolder(){
  let dir; try { dir = await idb.get('dir'); } catch {}
  if (!dir) return false;
  const perm = await dir.queryPermission?.({ mode:'readwrite' });
  if (perm === 'granted'){ await useStore(new FsStore(dir)); return true; }
  showStart('Chrome needs your permission again to open the folder.');
  const b = document.createElement('button'); b.className = 'primary'; b.textContent = `Reconnect “${dir.name}”`;
  b.onclick = async () => { if (await dir.requestPermission({ mode:'readwrite' }) === 'granted') await useStore(new FsStore(dir)); };
  document.querySelector('.start .btns')?.prepend(b);
  return true;
}
function offerSeed(){
  modal(`<h3>This folder has no task files</h3><p>Write the sample tasks here so you have something to try? (About 15 small <code>.md</code> files and <code>_todo.json</code>.)</p>
    <div class="btns"><button data-a="no">Start empty</button><button class="primary" data-a="yes">Add sample tasks</button></div>`,
    async a => { closeModal(); if (a !== 'yes') { await saveConfig(); return; }
      try { for (const [name, text] of Object.entries(sampleFiles())) await S.store.create(name, text); } catch (e){ storeError(e, 'sample tasks'); }
      await loadAll(); toast('Sample tasks written to the folder'); });
}

