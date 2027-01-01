/* ---------------- device copy (R2-7 A) ----------------
   Layers:  app  ⇄  CachedStore (a copy of every file on this device)  ⇄  source store
   A source is anything with the store interface plus snapshot() [every file + a change bookmark] and, optionally,
   changesSince(bookmark) [only what changed]. Today: GraphStore (OneDrive) and FsStore (local folder). Later sources
   (an index file in OneDrive, a backend) plug in the same way; drawing speed-ups (R2-7 B) don't touch this layer.
   Rules: writes always go to the source first, with the same conditional writes as before. A cached file is used only
   when its version equals the version the source reports. Files and the bookmark are saved in one transaction, so the
   bookmark never runs ahead of the files. If the copy can't be used, everything works as before, just slower. */
class TokenExpired extends Error {}
const CACHE_FORMAT = 2;                 // 2 (R2-5): the bookmark is saved with the folder ids it needs
const devCache = {
  db: null,
  open(){
    if (!this.db) this.db = new Promise((res, rej) => { const r = indexedDB.open('hta-device-copy', 1);
      r.onupgradeneeded = () => { const d = r.result; d.createObjectStore('files', { keyPath:['scope', 'path'] }).createIndex('scope', 'scope'); d.createObjectStore('state', { keyPath:'scope' }); };
      r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); });
    return this.db;
  },
  async load(scope){ const db = await this.open(); return new Promise((res, rej) => {
    const tx = db.transaction(['files', 'state']); const out = { files:[], state:null };
    tx.objectStore('files').index('scope').getAll(scope).onsuccess = e => { out.files = e.target.result; };
    tx.objectStore('state').get(scope).onsuccess = e => { out.state = e.target.result || null; };
    tx.oncomplete = () => res(out); tx.onerror = () => rej(tx.error); }); },
  async commit(scope, puts, dels, state){ const db = await this.open(); return new Promise((res, rej) => {
    const tx = db.transaction(['files', 'state'], 'readwrite'); const f = tx.objectStore('files');
    for (const r of puts) f.put({ scope, path:r.path, text:r.text, version:r.version, meta:r.meta ?? null });
    for (const path of dels) f.delete([scope, path]);
    if (state) tx.objectStore('state').put({ scope, ...state });
    tx.oncomplete = () => res(); tx.onerror = () => rej(tx.error); tx.onabort = () => rej(tx.error); }); },
  async dropScopes(pred){ const db = await this.open(); return new Promise((res, rej) => {      // remove every copy whose scope matches
    const tx = db.transaction(['files', 'state'], 'readwrite');
    for (const name of ['files', 'state']) tx.objectStore(name).openCursor().onsuccess = e => { const c = e.target.result; if (!c) return;
      if (pred(c.value.scope)) c.delete(); c.continue(); };
    tx.oncomplete = () => res(); tx.onerror = () => rej(tx.error); }); },
  async renameScope(from, to){                                                  // R3-8: folder name → folder id. The files stay; the old bookmark goes (it was made by name), so the next check lists the folder once without downloading it again
    const { files, state } = await this.load(from); if (!state) return false;
    if (!(await this.load(to)).state) { const { scope:_, ...st } = state; await this.commit(to, files, [], { ...st, token:null }); }
    await this.dropScopes(s => s === from); return true; },
  async clear(){ const db = await this.open(); return new Promise((res, rej) => {
    const tx = db.transaction(['files', 'state'], 'readwrite'); tx.objectStore('files').clear(); tx.objectStore('state').clear();
    tx.oncomplete = () => res(); tx.onerror = () => rej(tx.error); }); },
};
class CachedStore {
  constructor(src, scope){ this.src = src; this.scope = scope; this.cachedLayer = true;
    this.mem = new Map();        // lower-case path → { path, text, version, meta }: the copy
    this.known = new Map();      // path → the version the source last reported
    this.token = null; this.ready = false; this.usable = true; this.stats = { warm:0, fetched:0 }; }
  get kind(){ return this.src.kind; } get name(){ return this.src.name; } get demo(){ return this.src.demo; } get caps(){ return this.src.caps; }
  rec(path, f){ return { path, text:f.text, version:f.version, meta:this.src.metaOf?.(path) ?? null }; }
  async save(puts, dels, token){                       // token === undefined → leave the bookmark alone
    if (!this.usable) return;
    try { await devCache.commit(this.scope, puts, dels, token === undefined ? null : { format:CACHE_FORMAT, token, savedAt:Date.now(), dirs:this.src.dirState?.() ?? null }); }
    catch (e){ console.warn('device copy: write failed, continuing without it', e); this.usable = false; }
  }
  async warm(){                                        // the saved copy, for drawing at once (not yet checked)
    try {
      const { files, state } = await devCache.load(this.scope);
      /* a copy from another version (or a half-saved one) is thrown away, not just skipped: its files would otherwise
         come back on the next start (e.g. a task folder from before R2-5 folders showing every task twice) */
      if (!state || state.format !== CACHE_FORMAT){ if (files.length) await devCache.dropScopes(s => s === this.scope); return []; }
      for (const r of files) this.mem.set(r.path.toLowerCase(), r);
      this.token = state.token || null; this.src.restore?.(files, state.dirs); this.stats.warm = files.length;
      return files;
    } catch (e){ console.warn('device copy unavailable', e); this.usable = false; return []; }
  }
  async list(){                                        // check the copy against the source; download only what differs
    let entries = null, token;
    if (this.token && this.src.changesSince){
      try {
        const r = await this.src.changesSince(this.token); token = r.token;
        const v = new Map([...this.mem.values()].map(x => [x.path, x.version]));
        for (const c of r.changes){ if (c.deleted) v.delete(c.path); else v.set(c.path, c.version); }
        entries = [...v].map(([path, version]) => ({ path, version }));
      } catch (e){ if (!(e instanceof TokenExpired)) throw e; }
    }
    if (!entries){ const s = await this.src.snapshot(); entries = s.entries; token = s.token; }
    const want = new Set(entries.map(e => e.path.toLowerCase()));
    const stale = entries.filter(e => this.mem.get(e.path.toLowerCase())?.version !== e.version);
    const dels = [...this.mem.values()].filter(r => !want.has(r.path.toLowerCase())).map(r => r.path);
    const puts = [];
    this.known = new Map(entries.map(e => [e.path, e.version]));
    let done = 0; const tell = () => { try { this.onProgress?.(done, stale.length); } catch {} };   // T2-4: first fill progress
    if (stale.length) tell();
    try {
      await pool(stale, 6, async e => {
        try { const f = await this.src.read(e.path, { cached:true }); const r = this.rec(e.path, f);
          this.mem.set(e.path.toLowerCase(), r); this.known.set(e.path, f.version); puts.push(r); this.stats.fetched++; }
        catch (err){ if (err instanceof NotFoundError){ this.known.delete(e.path); return; } throw err; }
        finally { done++; tell(); }
      });
    } catch (err){ await this.save(puts, [], undefined); throw err; }   // keep what arrived; the bookmark stays behind
    for (const path of dels) this.mem.delete(path.toLowerCase());
    this.token = token; this.ready = true;
    await this.save(puts, dels, token);
    return entries.filter(e => this.known.has(e.path)).map(e => ({ path:e.path, version:this.known.get(e.path) }));
  }
  async read(path, { cached = false } = {}){
    const r = this.mem.get(path.toLowerCase());
    if (cached && r && this.known.get(r.path) === r.version) return { text:r.text, version:r.version };
    try { const f = await this.src.read(path, { cached }); this.keep(path, f); return f; }
    catch (e){ if (e instanceof NotFoundError) this.drop(path); throw e; }
  }
  keep(path, f){ const r = this.rec(path, f); this.mem.set(path.toLowerCase(), r); this.known.set(path, f.version); this.save([r], [], undefined); }
  drop(path){ const r = this.mem.get(path.toLowerCase()); this.mem.delete(path.toLowerCase()); this.known.delete(path);
    this.save([], [r ? r.path : path], undefined); }
  async write(path, text, expected){ const version = await this.src.write(path, text, expected); this.keep(path, { text, version }); return version; }
  async create(path, text){ const version = await this.src.create(path, text); this.keep(path, { text, version }); return version; }
  async remove(path, expected){ await this.src.remove(path, expected); this.drop(path); }
  async move(from, to, expected){ const version = await this.src.move(from, to, expected); const r = this.mem.get(from.toLowerCase());
    this.drop(from); if (r) this.keep(to, { text:r.text, version }); return version; }
  folders(){ return this.src.folders?.() ?? null; }
  createFolder(d){ return this.src.createFolder(d); }
  renameFolder(d, n){ return this.src.renameFolder(d, n); }
  removeFolder(d){ return this.src.removeFolder(d); }
  async changes(){                                     // the background check
    if (!this.ready) return [{ resync:true }];         // never checked yet (e.g. opened offline)
    if (this.token && this.src.changesSince){
      let r; try { r = await this.src.changesSince(this.token); } catch (e){ if (e instanceof TokenExpired) return [{ resync:true }]; throw e; }
      const last = new Map(); for (const c of r.changes) last.set(c.path.toLowerCase(), c);
      const puts = [], dels = [];
      await pool([...last.values()], 6, async c => {
        if (c.deleted){ const old = this.mem.get(c.path.toLowerCase()); this.mem.delete(c.path.toLowerCase()); this.known.delete(c.path); dels.push(old ? old.path : c.path); return; }
        this.known.set(c.path, c.version);
        if (this.mem.get(c.path.toLowerCase())?.version === c.version) return;      // e.g. our own save
        try { const f = await this.src.read(c.path, { cached:true }); const rec = this.rec(c.path, f);
          this.mem.set(c.path.toLowerCase(), rec); this.known.set(c.path, f.version); puts.push(rec); this.stats.fetched++; }
        catch (e){ if (!(e instanceof NotFoundError)) throw e; }
      });
      this.token = r.token; await this.save(puts, dels, r.token);
      return r.changes;
    }
    const prev = new Map(this.known); const entries = await this.list();        // no change feed: compare listings
    const out = []; for (const e of entries) if (prev.get(e.path) !== e.version) out.push({ path:e.path, version:e.version });
    for (const path of prev.keys()) if (!this.known.has(path)) out.push({ path, deleted:true });
    return out;
  }
  info(){ return { scope:this.scope, files:this.mem.size, bookmark:!!this.token, usable:this.usable, fromCopyAtStart:this.stats.warm, downloaded:this.stats.fetched }; }
}
