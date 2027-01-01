/* ---------------- trash (R2-8 Deleted A, Overwritten B) ----------------
   Before the app deletes a task file, or a conflict choice replaces one version with the other, the losing text is
   saved in the task folder's hidden .trash folder — on every store, so it's shared by all devices and Claude can read it.
   No shared index file (two devices would conflict): each entry is two files with one unique name,
     .trash/<YYYYMMDD-HHMMSS>-<random>-<slug>.md    the file's exact text
     .trash/<same>.json                             { format, path, id, title, due, parent, deletedAt, reason, by, device }
   path = the full relative path it came from (R2-5 folders restore into the right folder); reason = deleted | replaced;
   by = "this device" | "elsewhere" (whose version it is); device = Phone | PC (where it was trashed). Never emptied
   automatically. Trash files go to the source store directly (not the device copy) and are never tasks (isTaskPath). */
const rawStore = () => S.store?.src || S.store;
function trashBase(path){
  const d = new Date(), p = n => String(n).padStart(2, '0');
  const stamp = `${d.getFullYear()}${p(d.getMonth() + 1)}${p(d.getDate())}-${p(d.getHours())}${p(d.getMinutes())}${p(d.getSeconds())}`;
  return `${TRASH}/${stamp}-${Math.random().toString(36).slice(2, 8)}-${slug(baseName(path).replace(/\.md$/i, ''))}`;
}
async function trashPut(path, text, { reason = 'deleted', by = 'this device', id = '', title = '', due = '', parent = '' } = {}){
  const st = rawStore();
  const meta = { format:1, path, id, title, due, parent, deletedAt:new Date().toISOString(), reason, by, device:DEVICE };
  for (let i = 0; ; i++){
    const base = trashBase(path); let mdV;
    try { mdV = await st.create(base + '.md', text); } catch (e){ if (e instanceof ExistsError && i < 3) continue; throw e; }
    try { const jsV = await st.create(base + '.json', JSON.stringify(meta, null, 2) + '\n');
      return { base, meta, md:{ path:base + '.md', version:mdV }, json:{ path:base + '.json', version:jsV } }; }
    catch (e){ try { await st.remove(base + '.md', mdV); } catch {} throw e; }
  }
}
async function trashDrop(e){ const st = rawStore(); for (const f of [e.json, e.md]) if (f) await st.remove(f.path, f.version); }
/* Every trash entry, newest first. Copies from older builds (FsStore: "<UTC stamp> name.md", no sidecar) are read for
   their fields; sidecars from before build 2026-11-07a have no parent, so it's read from the file. */
async function trashEntries(){
  const st = rawStore(); if (!st?.trashList) return [];
  const by = new Map();
  for (const f of await st.trashList()){ const m = f.path.match(/^(.*)\.(md|json)$/i); if (!m) continue;
    const e = by.get(m[1].toLowerCase()) || { base:m[1] }; e[m[2].toLowerCase()] = f; by.set(m[1].toLowerCase(), e); }
  const out = [];
  await pool([...by.values()].filter(e => e.md), 6, async e => {
    try {
      if (e.json){ try { e.meta = JSON.parse((await st.read(e.json.path)).text); } catch {} }
      if (!e.meta || typeof e.meta !== 'object'){
        const t = parseTask(e.md.path, (await st.read(e.md.path)).text, e.md.version);
        const m = baseName(e.md.path).match(/^(\d{4})-(\d\d)-(\d\d)-(\d\d)-(\d\d)-(\d\d) (.+)$/);
        e.meta = { path: m ? m[7] : baseName(e.md.path), id:t.noId ? '' : t.id, title:t.title, due:t.due, reason:'deleted', by:'this device', device:'',
          deletedAt: m ? `${m[1]}-${m[2]}-${m[3]}T${m[4]}:${m[5]}:${m[6]}Z` : '', parent:t.parent };
      }
      if (!('parent' in e.meta) && e.meta.reason !== 'replaced') e.meta.parent = parseTask(e.md.path, (await st.read(e.md.path)).text, e.md.version).parent;
      out.push(e);
    } catch (err){ if (!(err instanceof NotFoundError)) throw err; }
  });
  return out.sort((a, b) => String(b.meta.deletedAt || '').localeCompare(String(a.meta.deletedAt || '')));
}
/* Restore: re-create the file at its original path (missing folders are created by the store); if the name is taken,
   the same unique-name rule as Undo. Then the trash entry is removed. → the path it was restored to. */
async function trashRestore(e){
  const { text } = await rawStore().read(e.md.path);
  const orig = String(e.meta.path || baseName(e.md.path)); const dir = orig.includes('/') ? orig.slice(0, orig.lastIndexOf('/') + 1) : '';
  let file = orig;
  for (let i = 0; ; i++){
    try { const v = await S.store.create(file, text); if (isTaskPath(file)) addParsed(S.tasks, parseTask(file, text, v)); break; }   // R2-5: also inside a folder
    catch (err){ if (err instanceof ExistsError && i < 5){ file = uniqueFile(baseName(orig).replace(/\.md$/i, ''), dir, [file]); continue; } throw err; }
  }
  await trashDrop(e);
  return file;
}
