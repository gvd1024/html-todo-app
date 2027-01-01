const GRAPH = 'https://graph.microsoft.com/v1.0';
/* R3-8: the task folder is remembered by its item id. Its name is used once, to find it; after that every call goes to
   items/{id}…, so a renamed or moved folder keeps working and nothing is ever created under an old name. onRoot(id, path,
   oldPath) tells the app when the folder is found or its path changed. */
class GraphStore {                            // OneDrive through Microsoft Graph (proven by the PoC, R1-10 step 1)
  constructor(auth, folder, id = null){ this._rootId = id; this._rootAt = 0; this._rootParent = null; this.onRoot = null;
     this.auth = auth; this.folder = folder.replace(/^\/+|\/+$/g, ''); this.kind = 'onedrive'; this.demo = false;
    this.name = 'OneDrive · ' + this.folder; this.items = new Map(); this.byId = new Map(); this.deltaLink = null; this.deltaOk = true;
    this.dirs = new Map(); this.dirsKnown = false;   // R2-5: folder item id → its path in the task folder ('' = the folder itself)
    this.caps = { trueConditionalWrite:true, recoverableDelete:true, watch:'delta' }; }
  fp(){ return this.folder.split('/').filter(Boolean).map(encodeURIComponent).join('/'); }
  pp(path){ return path.split('/').map(encodeURIComponent).join('/'); }
  async req(method, url, { body, headers = {}, raw = false } = {}){
    const token = await this.auth.token();
    let res;
    try { res = await fetch(url.startsWith('http') ? url : GRAPH + url, { method, headers: { Authorization:'Bearer ' + token, ...headers }, body }); }
    catch (e){ throw new OfflineError('Network: ' + e.message); }
    if (res.status === 401){ this.auth.invalidate?.(); throw new AuthError('Sign-in expired'); }
    if (raw) return res;
    if (!res.ok){ let detail = ''; try { detail = (await res.json()).error?.message || ''; } catch {}
      const err = new Error(`${res.status} ${detail}`.trim()); err.status = res.status; throw err; }
    return res.status === 204 ? null : res.json();
  }
  /* R2-8: items are keyed by their path relative to the task folder (".trash/x.md" for a trash entry), never by the
     bare name — a file in a subfolder must not be taken for a top-level task of the same name. The parent folder's id
     decides where an item is (R3-8: its path would be wrong after a rename); `asked` = the path it was asked by. */
  relOf(it, asked = null){ const d = this.dirs.get(it.parentReference?.id); return d != null ? joinPath(d, it.name) : asked; }
  remember(it, rel = this.relOf(it)){ if (!rel) return; const key = rel.toLowerCase();
    const prevKey = this.byId.get(it.id); if (prevKey && prevKey !== key) this.items.delete(prevKey);
    this.items.set(key, { id:it.id, path:rel, eTag:it.eTag, dl:it['@microsoft.graph.downloadUrl'] || null,
      modified:it.lastModifiedDateTime || null, by:it.lastModifiedBy?.user?.displayName || null }); this.byId.set(it.id, key); }   // modified/by: R2-8 Overwritten A
  forget(key){ const e = this.items.get(key); if (e){ this.byId.delete(e.id); this.items.delete(key); } }
  /* ---- the task folder itself (R3-8) ---- */
  async prepare(){ if (!this._rootId) await this.rootId(); }      // the folder's id first (by name, only when this device doesn't know it yet)
  /* the label for what this device keeps of this folder: account + the folder's id (its name while the id isn't known, offline) */
  scopeName(byName = !this._rootId){ return `onedrive|${this.auth?.user?.() || ''}|` + (byName ? this.folder.toLowerCase() : 'id:' + this._rootId); }
  async copyScope(){ const now = this.scopeName();
    if (this._rootId && !ls.get('todo.scopeIds', {})[now]) await scopeToId(this.scopeName(true), now);
    return now; }
  at(rel){ return `/me/drive/items/${this._rootId}` + (rel ? `:/${this.pp(rel)}` : ''); }      // + ':/children' or ':/content' for a path, '/children' for the folder
  setFolder(path){ this.folder = path; this.name = 'OneDrive · ' + path; }
  static pathOf(it){ let d = it.parentReference?.path || ''; try { d = decodeURIComponent(d); } catch {}
    return joinPath(d.replace(/^.*?root:\/?/, '').replace(/\/+$/, ''), it.name); }
  async byName(){ const it = await this.req('GET', `/me/drive/root:/${this.fp()}`); if (!it.folder) { const e = new Error(`“${this.folder}” isn't a folder.`); e.status = 404; throw e; } return it; }
  async rootId(){                              // found by name once, then by id; a remembered id is checked once per start
    if (!this._rootId){
      let it; try { it = await this.byName(); } catch (e){ if (e.status === 404) throw new FolderError(`The folder "${this.folder}" wasn't found in your OneDrive.`); throw e; }
      this._rootId = it.id; this._rootAt = Date.now(); this._rootParent = it.parentReference?.id || null; this.dirs.set(it.id, ''); this.onRoot?.(it.id, this.folder, null);
    } else if (!this._rootAt) await this.checkRoot();
    return this._rootId;
  }
  async checkRoot(){                           // is it still there, and what is it called now?
    let it = null; try { it = await this.req('GET', `/me/drive/items/${this._rootId}`); } catch (e){ if (e.status !== 404) throw e; }
    if (!it || it.deleted){ let other = null; try { other = (await this.byName()).id; } catch (e){ if (e.status !== 404) throw e; }
      this._rootAt = 0;
      throw new FolderGone(`Your task folder “${this.folder}” was deleted from your OneDrive. Nothing was created in its place. Restore it from OneDrive's recycle bin, or choose another folder in Settings.`, other); }
    this._rootAt = Date.now(); this._rootParent = it.parentReference?.id || null; this.dirs.set(it.id, '');
    const path = GraphStore.pathOf(it), old = this.folder;
    if (path && path !== old){ this.setFolder(path); this.onRoot?.(it.id, path, old); }
  }
  async rootly(run){                           // a call under the task folder: its own 404 means the folder may be gone
    await this.rootId();
    try { return await run(); } catch (e){ if (e.status === 404) await this.checkRoot(); throw e; }
  }
  async list(){                               // the task folder and its folders (MAX_DEPTH), by listing
    if (this._rootId && Date.now() - this._rootAt > 300000) this._rootAt = 0;      // no change feed here: look at the folder itself now and then
    const root = await this.rootId();
    const out = []; this.items.clear(); this.byId.clear(); this.dirs = new Map([[root, '']]);
    const walk = async (rel, depth) => {
      let url = this.at(rel) + (rel ? ':' : '') + '/children?$top=200';
      while (url){ const r = await this.req('GET', url);
        for (const it of r.value){
          const p = joinPath(rel, it.name);
          if (it.parentReference?.id && !this.dirs.has(it.parentReference.id)) this.dirs.set(it.parentReference.id, rel);
          if (it.folder){ if (depth < MAX_DEPTH && !hiddenSeg(it.name)){ this.dirs.set(it.id, p); await walk(p, depth + 1); } continue; }
          if (!it.file) continue;
          this.remember(it, p); if (isStorePath(p)) out.push({ path:p, version:it.eTag });
        }
        url = r['@odata.nextLink'] || null; }
    };
    await this.rootly(() => walk('', 0));
    this.dirsKnown = true; return out;
  }
  folders(){ return this.dirsKnown ? [...new Set(this.dirs.values())].filter(isFolderPath) : null; }
  dirState(){ return [...this.dirs]; }
  async folderId(rel, create = false){        // a folder's item id ('' = the task folder), created when asked
    if (!rel) return this.rootId();
    for (const [id, p] of this.dirs) if (p && p.toLowerCase() === rel.toLowerCase()) return id;
    try { const it = (await this.rootId(), await this.req('GET', this.at(rel)));
      if (!it.folder) throw new FolderError(`“${rel}” isn't a folder.`); this.dirs.set(it.id, rel); return it.id; }
    catch (e){ if (e.status === 404 && create) return this.createFolder(rel); throw e; }
  }
  async createFolder(rel){
    const parent = await this.folderId(dirOf(rel), true);
    try { const r = await this.req('POST', `/me/drive/items/${parent}/children`, { headers:{ 'Content-Type':'application/json' },
        body: JSON.stringify({ name: baseName(rel), folder: {}, '@microsoft.graph.conflictBehavior':'fail' }) });
      this.dirs.set(r.id, rel); return r.id; }
    catch (e){ if (e.status === 409) throw new ExistsError(rel); throw e; }
  }
  /* a folder rename is one request; its files get their new paths from the change feed (or the next listing) */
  async renameFolder(rel, to){
    const id = await this.folderId(rel);
    try { await this.req('PATCH', `/me/drive/items/${id}`, { headers:{ 'Content-Type':'application/json' }, body: JSON.stringify({ name: baseName(to) }) }); }
    catch (e){ if (e.status === 409) throw new ExistsError(to); throw e; }
    if (!this.deltaOk) this.dirs.set(id, to);
  }
  async removeFolder(rel){                    // only an empty folder (any file at all, task or not, keeps it)
    const id = await this.folderId(rel);
    const kids = await this.req('GET', `/me/drive/items/${id}/children?$top=1`);
    if (kids.value?.length) throw new FolderError(`“${rel}” isn't empty.`);
    const it = await this.req('GET', `/me/drive/items/${id}`);
    await this.req('DELETE', `/me/drive/items/${id}`, { headers:{ 'If-Match': it.eTag } });
    this.dirs.delete(id);
  }
  /* a move is one request that keeps the file's OneDrive identity and history; If-Match → 412 if it changed meanwhile */
  async move(from, to, expected){
    let id; try { id = await this.idOf(from); } catch (e){ if (e instanceof NotFoundError) throw new ConflictError(from); throw e; }
    const pid = await this.folderId(dirOf(to), true);
    try {
      const r = await this.req('PATCH', `/me/drive/items/${id}`, { body: JSON.stringify({ parentReference:{ id:pid }, name: baseName(to) }),
        headers:{ 'Content-Type':'application/json', ...(expected != null ? { 'If-Match':expected } : {}) } });
      this.forget(from.toLowerCase()); this.remember(r, to); return r.eTag;
    } catch (e){
      if (e.status === 412 || e.status === 404){ if (e.status === 404) this.forget(from.toLowerCase()); throw new ConflictError(from); }
      if (e.status === 409) throw new ExistsError(to);
      throw e;
    }
  }
  async item(path){                           // fresh metadata (eTag + download URL) for one file
    await this.rootId();
    try { const it = await this.req('GET', this.at(path)); const rel = this.relOf(it, path) || path;
      this.remember(it, rel); return this.items.get(rel.toLowerCase()); }
    catch (e){ if (e.status === 404){ this.forget(path.toLowerCase()); throw new NotFoundError(path); } throw e; }
  }
  async read(path, { cached = false } = {}){
    let e = this.items.get(path.toLowerCase());
    if (!cached || !e || !e.dl) e = await this.item(path);
    const out = text => ({ text, version: e.eTag, modified: e.modified ? Date.parse(e.modified) : null, by: e.by });
    if (e.dl){ try { const r = await fetch(e.dl); if (r.ok) return out(await r.text()); } catch (err){ if (!navigator.onLine) throw new OfflineError(err.message); } }
    const r = await this.req('GET', `/me/drive/items/${e.id}/content`, { raw:true });
    if (r.status === 404) throw new NotFoundError(path);
    if (!r.ok) throw new Error('read ' + r.status);
    return out(await r.text());
  }
  async trashList(){                          // R2-8 Deleted A: the files in .trash (not tasks; never in the task listing or the change feed)
    await this.rootId(); let url = this.at(TRASH) + ':/children?$top=200'; const out = [];
    try {
      while (url){ const r = await this.req('GET', url);
        for (const it of r.value){ if (!it.file) continue; const rel = TRASH + '/' + it.name; this.remember(it, rel); out.push({ path:rel, version:it.eTag }); }
        url = r['@odata.nextLink'] || null; }
    } catch (e){ if (e.status === 404) return []; throw e; }
    return out;
  }
  async idOf(path){ const e = this.items.get(path.toLowerCase()); return e ? e.id : (await this.item(path)).id; }
  async write(path, text, expected){
    let id; try { id = await this.idOf(path); } catch (e){ if (e instanceof NotFoundError) throw new ConflictError(path); throw e; }
    try {
      const r = await this.req('PUT', `/me/drive/items/${id}/content`, { body:text, headers:{ 'Content-Type':'text/plain', 'If-Match':expected } });
      this.remember(r, this.relOf(r, path)); return r.eTag;
    } catch (e){ if (e.status === 412 || e.status === 404){ if (e.status === 404) this.forget(path.toLowerCase()); throw new ConflictError(path); } throw e; }
  }
  async create(path, text){
    try {
      const r = await this.rootly(() => this.req('PUT', this.at(path) + ':/content?@microsoft.graph.conflictBehavior=fail',
        { body:text, headers:{ 'Content-Type':'text/plain' } }));
      this.remember(r, this.relOf(r, path)); return r.eTag;
    } catch (e){ if (e.status === 409) throw new ExistsError(path); throw e; }
  }
  async remove(path, expected){
    let id; try { id = await this.idOf(path); } catch (e){ if (e instanceof NotFoundError) return; throw e; }
    try { await this.req('DELETE', `/me/drive/items/${id}`, { headers: expected != null ? { 'If-Match':expected } : {} }); }   // → OneDrive recycle bin
    catch (e){ if (e.status === 404){ this.forget(path.toLowerCase()); return; } if (e.status === 412) throw new ConflictError(path); throw e; }
    this.forget(path.toLowerCase());
  }
  /* R2-7 source abilities: every file + a change bookmark (delta link), and only what changed since a bookmark */
  metaOf(path){ const e = this.items.get(path.toLowerCase()); return e ? { id:e.id } : null; }
  restore(records, dirs){ for (const r of records) if (r.meta?.id) this.remember({ id:r.meta.id, name:r.path, eTag:r.version }, r.path);
    if (Array.isArray(dirs)){ this.dirs = new Map(dirs); this.dirsKnown = true; } }
  async snapshot(){
    if (this.deltaOk){
      this.items.clear(); this.byId.clear(); this.dirs = new Map(); this.deltaLink = null; this.baselined = false;
      await this.rootly(() => this.changes());
      if (this.deltaOk) return { entries: [...this.items.values()].filter(e => isStorePath(e.path)).map(e => ({ path:e.path, version:e.eTag })), token: this.deltaLink };
    }
    return { entries: await this.list(), token: null };              // work OneDrive without folder delta: a listing
  }
  async changesSince(token){
    if (!this.deltaOk) throw new TokenExpired();
    this.deltaLink = token; this.baselined = true;
    let ch;
    try { ch = await this.changes(); }
    catch (e){ if (e.status === 410 || e.status === 404){ this.deltaLink = null; throw new TokenExpired(); } throw e; }
    if (ch.some(c => c.resync)) throw new TokenExpired();
    return { changes: ch, token: this.deltaLink };
  }
  async changes(){
    if (!this.deltaOk) return listDiff(this);       // work OneDrive: folder delta unsupported → listing (S-4)
    const root = await this.rootId(); this.dirs.set(root, '');
    let url = this.deltaLink || this.at('') + '/delta'; const first = !this.deltaLink; const out = [];
    const resync = first && this.baselined;          // the feed was reset (e.g. token expired while asleep) → reload everything
    /* R2-5: the feed has no paths (delta docs: "track items by id"), so every item's path comes from its parent folder's
       id. Folders are tracked by id too. A renamed or moved folder comes alone — its files aren't sent again — so they
       are re-pathed here. A deleted folder may come without its files, so everything under it goes. */
    const emitDel = p => { if (!first && isStorePath(p)) out.push({ path:p, deleted:true }); };
    const emitNew = (p, v) => { if (!first && isStorePath(p)) out.push({ path:p, version:v }); };
    const under = (p, d) => p.toLowerCase() === d.toLowerCase() || p.toLowerCase().startsWith(d.toLowerCase() + '/');
    const dropDir = d => {
      for (const [id, x] of [...this.dirs]) if (x && under(x, d)) this.dirs.delete(id);
      for (const [key, e] of [...this.items]) if (under(e.path, d) && e.path.toLowerCase() !== d.toLowerCase()){ this.forget(key); emitDel(e.path); }
    };
    const moveDir = (from, to) => {
      for (const [id, x] of [...this.dirs]) if (x && under(x, from)) this.dirs.set(id, to + x.slice(from.length));
      for (const [key, e] of [...this.items]) if (e.path.toLowerCase().startsWith(from.toLowerCase() + '/')){
        const np = to + e.path.slice(from.length); this.forget(key);
        this.remember({ id:e.id, name:baseName(np), eTag:e.eTag, '@microsoft.graph.downloadUrl':e.dl, lastModifiedDateTime:e.modified, lastModifiedBy:{ user:{ displayName:e.by } } }, np);
        emitDel(e.path); emitNew(np, e.eTag);
      }
    };
    const rank = it => it.deleted ? 2 : it.folder ? 0 : 1;    // per page: folders first, then files, deletions last
    try {
      while (url){
        const r = await this.req('GET', url);
        for (const it of [...r.value].sort((a, b) => rank(a) - rank(b))){
          if (it.deleted){
            if (it.id === root){ await this.checkRoot(); continue; }
            if (this.dirs.has(it.id)){ const d = this.dirs.get(it.id); this.dirs.delete(it.id); if (d) dropDir(d); continue; }
            const key = this.byId.get(it.id); if (key){ const p = this.items.get(key).path; this.forget(key); emitDel(p); } continue;
          }
          if (it.id === root){                                    // R3-8: the task folder was renamed or moved
            if (!first && ((it.name && it.name !== baseName(this.folder)) || (it.parentReference?.id && it.parentReference.id !== this._rootParent))) await this.checkRoot();
            continue; }
          const pdir = this.dirs.get(it.parentReference?.id);
          if (it.folder){
            const old = this.dirs.get(it.id);
            if (pdir == null){ if (old){ this.dirs.delete(it.id); dropDir(old); } continue; }      // moved out of the task folder
            const np = joinPath(pdir, it.name);
            if (old != null && old !== np) moveDir(old, np);
            this.dirs.set(it.id, np); continue;
          }
          if (!it.file) continue;
          const oldKey = this.byId.get(it.id); const old = oldKey && this.items.get(oldKey);
          if (pdir == null){ if (old){ this.forget(oldKey); emitDel(old.path); } continue; }       // moved out of the task folder
          const np = joinPath(pdir, it.name);
          if (old && old.path !== np) emitDel(old.path);                                         // moved or renamed elsewhere
          this.remember(it, np); emitNew(np, it.eTag);
        }
        if (r['@odata.nextLink']) url = r['@odata.nextLink']; else { this.deltaLink = r['@odata.deltaLink']; url = null; }
      }
    } catch (e){
      if ([400, 403, 501].includes(e.status)){ this.deltaOk = false; this._snap = null; await listDiff(this); return [{ resync:true }]; }
      this.deltaLink = null; throw e;
    }
    this.baselined = true; this.dirsKnown = true;
    return resync ? [{ resync:true }] : out;
  }
}

