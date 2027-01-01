/* ---------------- load / save ---------------- */
async function pool(items, n, fn){ const out = new Array(items.length); let i = 0;
  await Promise.all(Array.from({ length: Math.min(n, items.length) }, async () => { while (i < items.length){ const k = i++; out[k] = await fn(items[k], k); } }));
  return out; }
async function loadAll(){
  busy(1);
  try {
    if (!S.store.cachedLayer){ try { await S.store.changes(); } catch {} }   // baseline the change feed before reading (S-4)
    const entries = await S.store.list();             // with the device copy: checks the copy, downloads only what changed
    const recs = [];
    await pool(entries, 6, async e => {               // S-8 C: parallel reads, ~6 at a time
      try { const { text, version } = await S.store.read(e.path, { cached:true }); recs.push({ path:e.path, text, version }); }
      catch (err){ console.warn('read failed', e.path, err); }
    });
    const prev = new Map(S.tasks);
    buildFrom(recs); S.firstFill = null;                 // a finished load ends the first fill
    keepOpenEdit(prev);
    S.offline = false;
    syncLists(); render();
    setTimeout(() => { rmdPrune(); remindTick().catch(() => {}); openLinked(); }, 300);   // R2-22: reminders due while the app was closed
  } finally { busy(-1); }
}
/* T1-1: a full load replaces every task object. The open drawer must not end up holding a newer version than the text
   it shows (e.g. the device copy is drawn, the task is opened, then the check brings the other device's edit): that
   save would pass If-Match and silently drop the other edit. Same rules as applyChanges: refill an untouched drawer;
   for an edited one keep the version the edit started from (so Save gets the conflict dialog) and show the banner. */
function keepOpenEdit(prev){
  for (const [id, t] of prev) if (t.isNew && !S.tasks.has(id)) S.tasks.set(id, t);      // unsaved new tasks stay
  if (!S.editing) return;
  const old = prev.get(S.editing); if (!old || old.isNew) return;
  const fresh = get(S.editing) || byFile(old.file);
  if (fresh && fresh.id !== old.id){ S.tasks.delete(fresh.id); fresh.id = old.id; S.tasks.set(old.id, fresh); }
  if (fresh && fresh.version === old.version) return;
  if (isDirty()){
    if (fresh){ fresh.version = old.version; fresh.diskChanged = true; } else { old.diskChanged = true; S.tasks.set(old.id, old); }
    $('#d-banner').classList.add('on');
  } else if (fresh) fillDrawer(fresh);
  else { closeDrawer(true); toast(`“${old.title}” was deleted elsewhere.`); }
}
function buildFrom(recs){                           // task map + lists from file records (a full load or the device copy)
  const map = new Map(); S.cfgVersion = null; S.cfgExtra = {}; let cfg = null;
  for (const r of recs){
    if (r.path === CONFIG_FILE){ try { cfg = JSON.parse(r.text); } catch {} S.cfgVersion = r.version; continue; }
    if (!isTaskPath(r.path)) continue;
    addParsed(map, parseTask(r.path, r.text, r.version));
  }
  S.tasks = map;
  if (cfg && typeof cfg === 'object'){ const { lists, folders, ...rest } = cfg; S.cfgExtra = rest; S.lists = ['', ...cfgFolders(folders)]; }
  else S.lists = [''];
  checkFormat(cfg);
}
/* R2-5 step 0: _todo.json says which data format the folder uses. A folder from a newer format (e.g. 4 = folders) is
   opened read-only: every write, create and delete is refused, so this build can't damage what it doesn't understand. */
function checkFormat(cfg){
  const c = cfg && typeof cfg === 'object' ? cfg : null, f = Number(c ? c.format : 0) || 0;
  const old = c && ((f && f < 4) || (!f && Array.isArray(c.lists) && !c.folders));       // R2-5 decision 14: the flat list layout
  const was = S.tooNew; S.tooNew = f > DATA_FORMAT ? f : old ? -(f || 3) : 0;
  $('#ro-bar').hidden = !S.tooNew; $('#ro-reload').hidden = S.tooNew < 0;
  $('#ro-text').textContent = S.tooNew > 0 ? `Read-only: this folder was updated by a newer version of HTML-ToDo-App (data format ${S.tooNew}; this one knows ${DATA_FORMAT}). Reload to update the app.`
    : S.tooNew < 0 ? `Read-only: this folder still uses the old list layout (data format ${-S.tooNew}). It has to be converted to folders first (Claude does this).` : '';
  if (S.tooNew && !was) logDevice(S.tooNew > 0 ? `folder data format ${S.tooNew} is newer than ${DATA_FORMAT}: read-only` : `folder in the old list layout (format ${-S.tooNew}): read-only`);
}
/* R2-5: folders are named by path; _todo.json keeps only their order ("folders"). The root ('') is always first. */
const fname = l => l ? l : '/ (root)';
function cfgFolders(v){ return Array.isArray(v) ? [...new Set(v.map(String).filter(isFolderPath))] : []; }
/* folder names: Windows-safe and never mistaken for a path, a hidden folder or the root */
function folderNameError(n, except = null){
  if (!n) return 'Give it a name.';
  if (/[\/\\:*?"<>|]/.test(n)) return 'A folder name can\'t contain / \\ : * ? " < > |';
  if (/^[._]/.test(n)) return 'A folder name can\'t start with . or _';
  if (/[ .]$/.test(n)) return 'A folder name can\'t end with a space or a dot.';
  if (/^(con|prn|aux|nul|com[0-9]|lpt[0-9])(\..*)?$/i.test(n)) return `“${n}” is reserved by Windows.`;
  if (n.length > 100) return 'That name is too long.';
  if (S.lists.some(l => l && l !== except && l.toLowerCase() === n.toLowerCase())) return 'A folder with that name exists.';
  return '';
}
function guardWrites(store){                       // R2-5 step 0: no writes while the folder is from a newer format
  for (const st of [store, store?.src]) if (st && !st.roGuard){
    st.roGuard = true;
    for (const m of ['write', 'create', 'remove', 'move', 'createFolder', 'renameFolder', 'removeFolder']) if (typeof st[m] === 'function'){
      const f = st[m].bind(st); st[m] = async (...a) => { if (S.tooNew) throw new ReadOnlyError(); return f(...a); };
    }
  }
}
/* Two files with the same id (a sync program's conflict copy, or Keep both): the one with the shorter name holds the id, the
   other gets `<id>~<file>` and dupOf. The lists show one row for them, with ⚠ "2 copies" (R3-4). */
function addParsed(map, t){
  const x = map.get(t.id);
  if (x && x.file !== t.file && !t.noId){
    const loser = !x.isNew && S.editing !== x.id && (t.file.length - x.file.length || (t.file < x.file ? -1 : 1)) < 0 ? x : t;
    if (loser === x) map.set(t.id, t);
    loser.dupOf = loser.id; loser.id = loser.id + '~' + loser.file; map.set(loser.id, loser);
    return;
  }
  map.set(t.id, t);
}
function twinIndex(){ const m = new Map(); for (const x of all()) if (x.dupOf && S.tasks.has(x.dupOf)) (m.get(x.dupOf) || m.set(x.dupOf, []).get(x.dupOf)).push(x); return m; }
const twinsOf = t => S.twins?.get(t.id) || [];
function healTwin(id){                             // the file that held this id is gone: a same-id twin (⚠) takes the id back
  const twin = [...S.tasks.values()].find(x => x.dupOf === id); if (!twin || S.tasks.has(id)) return;
  S.tasks.delete(twin.id); if (S.editing === twin.id) S.editing = id;
  twin.id = id; delete twin.dupOf; S.tasks.set(id, twin);
}
function syncLists(){                               // R2-5: the root, the folders in _todo.json's order, then any others that exist
  const live = S.store?.folders?.() || null;
  const known = new Set(all().map(t => t.list));
  let ls2 = S.lists.filter(l => !l || known.has(l) || (live ? live.some(x => x.toLowerCase() === l.toLowerCase()) : true));
  for (const l of [...(live || []), ...known]) if (l && !ls2.some(x => x.toLowerCase() === l.toLowerCase())) ls2.push(l);
  S.lists = ['', ...ls2.filter(Boolean)];
  if (!S.lists.includes(S.list)) S.list = ''; }

/* _todo.json: version-checked, merged on conflict (S-3) */
/* The folder's format goes up only when something needs it, so older builds stay usable: 4, then 5 with the first
   reminder (R2-22), then 6 with the first entry that isn't a plain date and time (R3-1). It never goes down. */
function cfgFormat(){ const want = S.formatWant && S.formatWant.store === S.store ? S.formatWant.f : 0;
  return Math.min(DATA_FORMAT, Math.max(BASE_FORMAT, Number(S.cfgExtra?.format) || 0, want)); }
function cfgText(){ return JSON.stringify({ ...S.cfgExtra, format: cfgFormat(), folders: S.lists.filter(Boolean) }, null, 2) + '\n'; }
const needsFormat = t => (t.remind || []).some(e => isRemind(e) && !remindPlain(e)) ? 6 : (t.remind || []).length || t.remind_text ? 5 : 0;
async function ensureFormat(f){                     // before a file with format-f keys is written: say so in _todo.json first
  if ((Number(S.cfgExtra?.format) || 0) >= f) return true;
  S.formatWant = { store:S.store, f };
  const ok = await saveConfig();
  if (ok){ S.cfgExtra = { ...S.cfgExtra, format:f }; logNote(`folder data format → ${f} (${f === 6 ? 'first format-6 reminder' : 'first reminder'})`); }
  return ok;
}
async function mergeConfigFromDisk(){
  const r = await S.store.read(CONFIG_FILE); let remote = {};
  try { remote = JSON.parse(r.text) || {}; } catch {}
  const { lists, folders, ...rest } = remote; const rl = cfgFolders(folders);
  S.lists = ['', ...rl, ...S.lists.filter(l => l && !rl.includes(l))];      // their order wins; keep folders only we have
  S.cfgExtra = rest; S.cfgVersion = r.version;
  checkFormat(remote);
}
async function saveConfig(reapply = null){            // reapply: re-apply this change after a conflict re-read (R2-38)
  if (!S.store) return false;
  busy(1);
  try {
    for (let attempt = 0; attempt < 3; attempt++){
      try {
        if (S.cfgVersion == null) S.cfgVersion = await S.store.create(CONFIG_FILE, cfgText());
        else S.cfgVersion = await S.store.write(CONFIG_FILE, cfgText(), S.cfgVersion);
        return true;
      } catch (e){
        if (e instanceof ConflictError || e instanceof ExistsError){
          try { await mergeConfigFromDisk(); } catch (e2){ if (e2 instanceof NotFoundError){ S.cfgVersion = null; reapply?.(); continue; } throw e2; }
          reapply?.(); continue;
        }
        throw e;
      }
    }
    toast('The order is changing on another device — try again.'); return false;
  } catch (e){ storeError(e, 'folder order'); return false; }
  finally { busy(-1); }
}

/* R2-5: put a task's file into folder `dir` with the store's own move (a cloud service can then keep its identity and history).
   The name stays when it's free there, otherwise the unique-name rule. */
async function moveFile(t, dir, name = null){              // R2-32: name = a new file name (without .md) in that folder
  const pre = dir ? dir + '/' : '', stem = name ?? baseName(t.file).replace(/\.md$/i, ''); const tried = [];
  let to = pre + (name != null ? name + '.md' : baseName(t.file));
  if (all().some(x => x !== t && (x.file || '').toLowerCase() === to.toLowerCase())) to = uniqueFile(stem, pre);
  for (let i = 0; ; i++){
    try { t.version = await S.store.move(t.file, to, t.version); t.file = to; return; }
    catch (e){ if (e instanceof ExistsError && i < 5){ tried.push(to); to = uniqueFile(stem, pre, tried); continue; } throw e; }
  }
}
async function saveTask(t, { force = false, text: given = null, conflict = 'ask', tidy = true } = {}){
  if (t.readonly){ toast(`"${t.title}" has unreadable frontmatter — fix the file by hand first.`); return false; }
  const kept = tidy ? remindTidy(t.remind, today(), remindRepeats(t)) : t.remind || [];      // R3-4: the one place that tidies old remind dates
  if (kept.length !== (t.remind || []).length){ t.remind = kept; if (given != null) given = remindPatch(given, kept) ?? given; }
  const text = given ?? taskText(t);              // R2-22: a reminder action passes its line-level edit (remindPatch)
  busy(1);
  try {
    const nf = needsFormat(t); if (nf && !S.tooNew && !(await ensureFormat(nf))){ toast(`Could not update the folder to data format ${nf} — the reminder was not saved.`); return false; }
    const dir = t.list || '', pre = dir ? dir + '/' : '';
    if (t.isNew || !t.file){
      if (t.file && dirOf(t.file) !== dir) t.file = pre + baseName(t.file);
      for (let i = 0; ; i++){
        t.file = t.file || uniqueFile(t.title, pre);
        try { t.version = await S.store.create(t.file, text); break; }
        catch (e){ if (e instanceof ExistsError && i < 5){ t.file = uniqueFile(t.title, pre, [t.file]); continue; } throw e; }
      }
    } else {
      let expected = t.version;
      if (force){ try { expected = (await S.store.read(t.file)).version; } catch (e){ if (!(e instanceof NotFoundError)) throw e; t.version = await S.store.create(t.file, text); expected = undefined; } }
      if (expected !== undefined && (force || text !== t.raw)) t.version = await S.store.write(t.file, text, expected);   // a pure move writes nothing
      if (dirOf(t.file) !== dir) await moveFile(t, dir);
    }
    if (text !== t.raw) t.before = t.raw;
    t.raw = text; t.isNew = false; t.diskChanged = false; t.unknown = unknownBits(t);
    S.offline = false; return true;
  } catch (e){
    if (e instanceof ConflictError){ if (conflict === 'throw') throw e; return await conflictDialog(t); }
    storeError(e, 'save'); return false;
  } finally { busy(-1); }
}
async function saveMany(list){ let ok = true; for (const t of list) ok = (await saveTask(t)) && ok; return ok; }
/* Delete a task file. R2-8 Deleted A: its exact text goes to the trash first; if that fails, nothing is deleted.
   trash:false only for undoing the app's own just-created recurring copy. → false, or { trash: entry | null } */
async function removeTask(t, { trash = true } = {}){
  busy(1); let entry = null;
  try {
    if (!t.isNew){
      if (trash) entry = await trashPut(t.file, t.raw ?? serializeTask(t), { id:t.id, title:t.title, due:t.due, parent:t.parent });
      try { await S.store.remove(t.file, t.version); }
      catch (e){ if (entry) await trashDrop(entry).catch(() => {}); throw e; }     // not deleted → no trash entry either
    }
    S.tasks.delete(t.id); healTwin(t.id); return { trash: entry };
  }
  catch(e){ if (e instanceof ConflictError){ toast(`"${t.title}" changed elsewhere — not deleted. Reload and try again.`); return false; } storeError(e, 'delete'); return false; }
  finally { busy(-1); }
}

