/* ---------------- OneDrive as a place to open (R4-2; see storage/shared/places.js) ----------------
   Opening the task folder, signing in and out, and everything Settings and messages say about OneDrive. What it remembers
   (the sign-in, the settings' names) is inside this function, so nothing about OneDrive is known outside this folder. */
const DEFAULT_CLIENT_ID = '18f50dc2-e8ba-4b12-8735-1cf7d6c873cd';   // Azure registration "HTML-ToDo-App PoC" (not a secret)
const DEFAULT_FOLDER = 'HTML-ToDo-App';
function oneDrivePlace(key = name => 'todo.' + name){
  let auth = null, signingIn = false, askedAbout = null;
  const user = () => auth?.user?.() || '';
  const folder = () => ls.get(key('folder'), DEFAULT_FOLDER);
  const folderField = () => $('#m-folder').value.trim().replace(/^\/+|\/+$/g, '') || DEFAULT_FOLDER;
  const signedInAs = account => { ls.set(key('everSignedIn'), true); if (account?.username) ls.set(key('lastUser'), account.username); };

  /* the store for the folder in Settings, with its remembered id (for this account and this folder only) */
  function newStore(){
    const path = folder(), k = ls.get(key('folderId'), null);
    const store = new GraphStore(auth, path, k && k.user === user() && k.folder === path ? k.id : null);
    store.onRoot = (id, path, old) => {
      ls.set(key('folderId'), { user:user(), folder:path, id });
      if (old == null) return;
      ls.set(key('folder'), path); logNote(`task folder: “${old}” is now “${path}”`);
      toast(baseName(old) === baseName(path) ? `Your task folder was moved: it's now “${path}”.` : `Your task folder is now called “${path}”.`, 9000);
    };
    return store;
  }
  const openFolder = () => useStore(newStore(), place);

  async function open(){
    auth = window.__TEST_AUTH__ || new MsalAuth(ls.get(key('clientId'), DEFAULT_CLIENT_ID), () => ls.get(key('lastUser'), ''));
    let account = null, redirectReturn = false;
    try { ({ account, redirectReturn } = await auth.init()); }
    catch (e){ showStart('Sign-in problem: ' + (e.errorCode || e.message) + (/redirect_uri|AADSTS50011/i.test(e.message) ? ` — this page's address (${REDIRECT}) must be added to the Azure app registration.` : '')); return; }
    if (redirectReturn) logDevice('back from Microsoft (redirect)');     // R2-6: does the redirect bring desktop mode with it?
    if (!account && ls.get(key('everSignedIn'), false) && auth.silent){      // R2-6 C: renew in the background first
      try { account = await auth.silent(); logNote('sign-in: background renewal ok'); }
      catch (e){ logNote('sign-in: background renewal failed (' + (e.errorCode || e.message) + ')'); }
    }
    if (account){ signedInAs(account); await openFolder(); }
    else if (ls.get(key('everSignedIn'), false)){
      S.signedOut = true; showStart('Your sign-in expired — tap Sign in to continue.');   // no automatic redirect (R2-6 C)
    } else { S.signedOut = true; showStart(); }
  }
  /* R2-6 C: sign in on a tap. A popup first (the app window stays put, so Chrome can't switch it to desktop mode);
     if the popup can't open or can't report back, the old redirect. After one failed popup this session, go straight
     to the redirect, so a phone where popups don't work isn't stuck. */
  async function signIn(){
    if (!auth || signingIn) return;
    if (auth.signInPopup && !sessionStorage.getItem('todo.popupFailed')){
      signingIn = true; let account = null, why = '';
      try { account = await auth.signInPopup(); } catch (e){ why = e.errorCode || e.message || 'error'; }
      signingIn = false;
      if (account){ logNote('sign-in: popup ok'); return afterSignIn(account); }
      logNote('sign-in: popup failed (' + why + ')'); sessionStorage.setItem('todo.popupFailed', '1');
      if (/user_cancelled/.test(why)){ toast('Sign-in window closed — tap Sign in again to retry.'); return; }
    }
    logNote('sign-in: redirect');
    stashDraft(); S.redirecting = true;
    $('#rows').innerHTML = '<div class="start"><h2>Signing in…</h2><p>Taking you to Microsoft.</p></div>';
    Promise.resolve(auth.signIn()).catch(e => { S.redirecting = false; showStart('Sign-in failed: ' + (e.errorCode || e.message)); });
  }
  async function afterSignIn(account){
    signedInAs(account); S.signedOut = false;
    if (S.store && S.place === place){ setStat(); toast('Signed in again'); poll(true); }      // mid-session: carry on where you were
    else await openFolder();
  }
  /* T1-8: signing out also removes this account's task files from the device copy (they'd otherwise stay in the browser) */
  async function signOut(){
    if (S.editing && isDirty()) return toast('Save or close the open task first.');
    clearTimeout(pollTimer); if (S.store?.cachedLayer) S.store.usable = false;        // nothing more goes into the copy
    const mine = `onedrive|${user()}|`;
    try { if (window.indexedDB) await devCache.dropScopes(s => String(s).startsWith(mine)); } catch (e){ console.warn('device copy: not cleared', e); }
    S.redirecting = true; auth.signOut();
  }
  /* the task folder was deleted: say so, change nothing. Another folder with its name is only used after asking. */
  function folderGone(e){
    if (!e.other || askedAbout === e.other) return;
    askedAbout = e.other; const path = folder();
    modal(`<h3>Use the other “${esc(path)}”?</h3><p>The task folder this device used was deleted from your OneDrive. There is another folder with the same name now, but it isn't the same one.</p>
      <div class="btns"><button data-a="cancel">Not now</button><button class="primary" data-a="ok">Use the other folder</button></div>`,
      a => { closeModal(); if (a !== 'ok') return;
        if (S.editing && isDirty()){ askedAbout = null; return toast('Close the open task first: its unsaved changes belong to the deleted folder.', 6000); }
        ls.set(key('folderId'), { user:user(), folder:path, id:e.other }); askedAbout = null; S.folderGone = false; openFolder(); });
  }

  const place = {
    id:'onedrive', name:'OneDrive', online:true, icon:'ok',
    tip: store => 'Signed in' + (user() ? ' as ' + user() : '') + ' · ' + store.name,
    open, user, canSignIn: () => !!auth, signIn, signOut, folderGone,
    startTitle:'Sign in to your OneDrive',
    startText: () => `Your tasks are plain <code>.md</code> files in the OneDrive folder <b>${esc(folder())}</b>. The same files open on your phone and PC.`,
    startButton: () => chosenPlace() === place && !window.__NETLOCK__ ? { label:'Sign in with Microsoft', primary:true, run:signIn } : null,
    settingsLabel:'OneDrive (phone + PC)', settingsOff: () => false,
    settingsFields: () => `<label style="display:block;font-size:12px;color:var(--muted);margin:4px 0 8px 24px">Folder (from the top of your OneDrive)<input type="text" id="m-folder" value="${esc(folder())}"></label>`,
    settingsChanged: () => folderField() !== folder(),
    saveSettings: () => ls.set(key('folder'), folderField()),
    restoreHint:'To get it back: OneDrive → Recycle bin (on the web or in the OneDrive app) → restore the folder. It comes back here on its own.',
    deleteNote:" OneDrive's recycle bin has it too.", renameNote:' (OneDrive keeps its history)',
    parts:{ GraphStore, MsalAuth, oneDrivePlace },                    // for the tests and the browser console (window.__todo)
  };
  return place;
}
PLACES.push(oneDrivePlace());
