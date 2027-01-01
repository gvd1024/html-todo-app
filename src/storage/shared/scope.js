/* Which copy belongs to this store. OneDrive: account + folder. Local folder (T1-3): many folders share a name (every
   build root has a "data"), so each picked folder gets its own id, found again with isSameEntry(). null → no copy. */
/* R3-8: what this device keeps per folder (the device copy, unsaved-edit drafts, shown reminders) moves once from the
   folder's name to its id */
async function scopeToId(was, now){
  try { await devCache.renameScope(was, now); } catch (e){ console.warn('device copy: not moved to the folder id', e); }
  for (const k of Object.keys(localStorage)) if (k.startsWith('todo.autodraft|' + was + '|')){ localStorage.setItem('todo.autodraft|' + now + k.slice(('todo.autodraft|' + was).length), localStorage.getItem(k)); localStorage.removeItem(k); }
  const seen = ls.get('todo.remindSeen', {}); let n = 0;
  for (const k of Object.keys(seen)) if (k.startsWith(was + '|')){ seen[now + k.slice(was.length)] = seen[k]; delete seen[k]; n++; }
  if (n) ls.set('todo.remindSeen', seen);
  ls.set('todo.scopeIds', { ...ls.get('todo.scopeIds', {}), [now]: 1 });
}
/* the OneDrive store for the folder in Settings, with its remembered id (for this account and this folder only) */
function oneDriveStore(){
  const folder = ls.get('todo.folder', DEFAULT_FOLDER), user = S.auth?.user?.() || '', k = ls.get('todo.folderId', null);
  const store = new GraphStore(S.auth, folder, k && k.user === user && k.folder === folder ? k.id : null);
  store.onRoot = (id, path, old) => {
    ls.set('todo.folderId', { user, folder:path, id });
    if (old == null) return;
    ls.set('todo.folder', path); logNote(`task folder: “${old}” is now “${path}”`);
    toast(baseName(old) === baseName(path) ? `Your task folder was moved: it's now “${path}”.` : `Your task folder is now called “${path}”.`, 9000);
  };
  return store;
}
/* the task folder was deleted: say so, change nothing. Another folder with its name is only used after asking. */
function folderGoneAsk(e){
  if (!e.other || S.goneAsked === e.other) return;
  S.goneAsked = e.other; const folder = ls.get('todo.folder', DEFAULT_FOLDER);
  modal(`<h3>Use the other “${esc(folder)}”?</h3><p>The task folder this device used was deleted from your OneDrive. There is another folder with the same name now, but it isn't the same one.</p>
    <div class="btns"><button data-a="cancel">Not now</button><button class="primary" data-a="ok">Use the other folder</button></div>`,
    a => { closeModal(); if (a !== 'ok') return;
      if (S.editing && isDirty()){ S.goneAsked = null; return toast('Close the open task first: its unsaved changes belong to the deleted folder.', 6000); }
      ls.set('todo.folderId', { user:S.auth?.user?.() || '', folder, id:e.other }); S.goneAsked = null; S.folderGone = false; useStore(oneDriveStore()); });
}
async function deviceCopyScope(store){
  if (store.kind === 'onedrive'){
    const pre = `onedrive|${S.auth?.user?.() || ''}|`, was = pre + store.folder.toLowerCase();
    if (!store._rootId) return was;                                                // offline before the folder's id is known
    const now = pre + 'id:' + store._rootId;
    if (!ls.get('todo.scopeIds', {})[now]) await scopeToId(was, now);
    return now;
  }
  if (store.kind !== 'local' || !store.dir?.isSameEntry) return null;
  devCache.dropScopes(s => /^local\|[^|]*$/.test(s)).catch(() => {});          // copies from build 2026-10-23a (keyed by name only)
  try {
    const known = (await idb.get('copyIds')) || [];
    for (const k of known){ let same = false; try { same = !!(k && k.dir && await k.dir.isSameEntry(store.dir)); } catch {}
      if (same) return `local|${k.id}|${store.name}`; }
    const id = Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
    known.push({ dir:store.dir, id }); await idb.set('copyIds', known.slice(-50));
    return `local|${id}|${store.name}`;
  } catch (e){ console.warn('device copy: no folder id', e); return null; }
}

