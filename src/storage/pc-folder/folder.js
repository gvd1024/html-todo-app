class FsStore {                               // a local folder (desktop Chrome/Edge, File System Access API)
  constructor(dir){ this.dir = dir; this.name = dir.name; this.kind = 'local'; this.demo = false;
    this.caps = { trueConditionalWrite:false, recoverableDelete:true, trash:'.trash', watch:'list' }; }
  scopeName(){ return `local|${this.name}`; }
  /* T1-3: many folders share a name (every build root has a "data"), so each picked folder gets its own id for the device
     copy, found again with isSameEntry(). null → no copy. */
  async copyScope(){
    if (!this.dir?.isSameEntry) return null;
    devCache.dropScopes(s => /^local\|[^|]*$/.test(s)).catch(() => {});          // copies from build 2026-10-23a (keyed by name only)
    try {
      const known = (await idb.get('copyIds')) || [];
      for (const k of known){ let same = false; try { same = !!(k && k.dir && await k.dir.isSameEntry(this.dir)); } catch {}
        if (same) return `local|${k.id}|${this.name}`; }
      const id = Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
      known.push({ dir:this.dir, id }); await idb.set('copyIds', known.slice(-50));
      return `local|${id}|${this.name}`;
    } catch (e){ console.warn('device copy: no folder id', e); return null; }
  }
  static ver(f){ return f.lastModified + ':' + f.size; }
  async _dir(path, create){ let d = this.dir; const parts = path.split('/'); parts.pop();
    for (const p of parts) d = await d.getDirectoryHandle(p, { create }); return d; }
  async _handle(path){ try { return await (await this._dir(path, false)).getFileHandle(baseName(path)); } catch { return null; } }
  async list(){ const out = [], dirs = [];
    const walk = async (d, prefix, depth) => {
      for await (const [name, h] of d.entries()){
        const rel = joinPath(prefix, name);
        if (h.kind === 'directory'){ if (depth < MAX_DEPTH && !hiddenSeg(name)){ dirs.push(rel); await walk(h, rel, depth + 1); } continue; }
        if (!isStorePath(rel)) continue;
        try { out.push({ path:rel, version:FsStore.ver(await h.getFile()) }); } catch {}
      } };
    await walk(this.dir, '', 0); this._folders = dirs; return out; }
  folders(){ return this._folders ? [...this._folders] : null; }
  async _dirHandle(d){ let h = this.dir; for (const s of d.split('/').filter(Boolean)) h = await h.getDirectoryHandle(s); return h; }
  async _hasDir(d){                                   // ignoring case, as Windows does (folder names are unique ignoring case)
    let h = this.dir;
    for (const seg of d.split('/').filter(Boolean)){ let next = null;
      for await (const [name, x] of h.entries()) if (x.kind === 'directory' && name.toLowerCase() === seg.toLowerCase()){ next = x; break; }
      if (!next) return false; h = next; }
    return true; }
  /* a move: the file system's own move() when this browser has it for picked folders (feature-detected, then checked),
     otherwise copy, then delete — an interruption can leave a duplicate (same id, flagged ⚠), never a loss */
  async move(from, to, expected){
    const h = await this._handle(from); if (!h) throw new ConflictError(from);
    const f = await h.getFile(); if (expected != null && FsStore.ver(f) !== expected) throw new ConflictError(from);
    if (await this._handle(to)) throw new ExistsError(to);
    const dest = await this._dir(to, true);
    if (typeof h.move === 'function'){
      try { await h.move(dest, baseName(to)); const nh = await this._handle(to);
        if (nh && !(await this._handle(from))) return FsStore.ver(await nh.getFile()); } catch {}
    }
    const v = await this.create(to, await f.text());
    await this.remove(from, FsStore.ver(f));
    return v;
  }
  async createFolder(d){ if (await this._hasDir(d)) throw new ExistsError(d); await this._dir(d + '/x', true); }
  async removeFolder(d){ const h = await this._dirHandle(d);
    for await (const _ of h.entries()) throw new FolderError(`“${d}” isn't empty.`);
    await (await this._dirHandle(dirOf(d))).removeEntry(baseName(d)); }
  async renameFolder(d, n){
    if (await this._hasDir(n)) throw new ExistsError(n);
    const h = await this._dirHandle(d);
    if (typeof h.move === 'function'){ try { await h.move(baseName(n)); if (await this._hasDir(n) && !(await this._hasDir(d))) return; } catch {} }
    for await (const [, x] of h.entries()) if (x.kind === 'directory') throw new FolderError(`“${d}” has folders inside — rename it in Explorer.`);
    for await (const [name, x] of h.entries()){ const f = await x.getFile(); await this.create(n + '/' + name, await f.text()); }
    for (const [name] of [...await (async () => { const a = []; for await (const e of h.entries()) a.push(e); return a; })()]) await h.removeEntry(name);
    await (await this._dirHandle(dirOf(d))).removeEntry(baseName(d));
  }
  async read(path){ const h = await this._handle(path); if (!h) throw new NotFoundError(path);
    const f = await h.getFile(); return { text: await f.text(), version: FsStore.ver(f), modified: f.lastModified }; }   // modified: R2-8 Overwritten A
  async trashList(){ let d; try { d = await this.dir.getDirectoryHandle(TRASH); } catch { return []; }
    const out = []; for await (const [name, h] of d.entries()){ if (h.kind !== 'file') continue;
      try { out.push({ path:TRASH + '/' + name, version:FsStore.ver(await h.getFile()) }); } catch {} }
    return out; }
  async _put(h, text){ const w = await h.createWritable(); await w.write(text); await w.close(); return FsStore.ver(await h.getFile()); }
  async write(path, text, expected){ const h = await this._handle(path); if (!h) throw new ConflictError(path);
    if (FsStore.ver(await h.getFile()) !== expected) throw new ConflictError(path);   // check, then write (small race window)
    return this._put(h, text); }
  async create(path, text){ if (await this._handle(path)) throw new ExistsError(path);
    const h = await (await this._dir(path, true)).getFileHandle(baseName(path), { create:true }); return this._put(h, text); }
  async remove(path, expected){ const h = await this._handle(path); if (!h) return;
    const f = await h.getFile();
    if (expected != null && FsStore.ver(f) !== expected) throw new ConflictError(path);
    // R2-8 Deleted A: the app now saves the copy in .trash itself, for every store, before it deletes (trashPut).
    // Copies made by older builds ("<UTC stamp> name.md", no sidecar) still show in Recently deleted.
    await (await this._dir(path, false)).removeEntry(baseName(path)); }
  changes(){ return listDiff(this); }
  async snapshot(){ return { entries: await this.list(), token: null }; }    // R2-7: a folder has no change feed
}

