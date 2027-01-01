class MemStore {
  constructor(files){ this.name = 'Demo data'; this.kind = 'demo'; this.demo = true; this.tick = 1; this.files = new Map();
    this.caps = { trueConditionalWrite:true, recoverableDelete:true, trash:TRASH, watch:'list' };
    for (const [n, t] of Object.entries(files)) this.files.set(n, { text:t, version:'m' + this.tick++ }); }
  scopeName(){ return 'demo'; }
  async list(){ return [...this.files].filter(([p]) => isStorePath(p)).map(([path, f]) => ({ path, version:f.version })); }
  allDirs(){ const s = new Set(this.dirs || []); for (const p of this.files.keys()){ let d = dirOf(p); while (d){ s.add(d); d = dirOf(d); } } return s; }
  hasDir(d){ const l = d.toLowerCase(); return [...this.allDirs()].some(x => x.toLowerCase() === l); }
  folders(){ return [...this.allDirs()].filter(isFolderPath); }
  async move(from, to, expected){ const f = this.files.get(from);
    if (!f || (expected != null && f.version !== expected)) throw new ConflictError(from);
    if ([...this.files.keys()].some(k => k.toLowerCase() === to.toLowerCase())) throw new ExistsError(to);
    const version = 'm' + this.tick++; this.files.delete(from); this.files.set(to, { text:f.text, version }); return version; }
  async createFolder(d){ if (this.hasDir(d)) throw new ExistsError(d); (this.dirs ||= new Set()).add(d); }
  async renameFolder(d, n){ if (this.hasDir(n)) throw new ExistsError(n);
    for (const [k, f] of [...this.files]) if (k.startsWith(d + '/')){ this.files.delete(k); this.files.set(n + k.slice(d.length), f); }
    this.dirs?.delete(d); (this.dirs ||= new Set()).add(n); }
  async removeFolder(d){ if ([...this.files.keys()].some(k => k.startsWith(d + '/'))) throw new FolderError(`“${d}” isn't empty.`); this.dirs?.delete(d); }
  async trashList(){ return [...this.files].filter(([p]) => p.startsWith(TRASH + '/') && !p.slice(TRASH.length + 1).includes('/')).map(([path, f]) => ({ path, version:f.version })); }
  async read(path){ const f = this.files.get(path); if (!f) throw new NotFoundError(path); return { text:f.text, version:f.version }; }
  async write(path, text, expected){ const f = this.files.get(path);
    if (!f || f.version !== expected) throw new ConflictError(path);
    const version = 'm' + this.tick++; this.files.set(path, { text, version }); return version; }
  async create(path, text){ if (this.files.has(path)) throw new ExistsError(path);
    const version = 'm' + this.tick++; this.files.set(path, { text, version }); return version; }
  async remove(path, expected){ const f = this.files.get(path); if (!f) return;
    if (expected != null && f.version !== expected) throw new ConflictError(path); this.files.delete(path); }
  changes(){ return listDiff(this); }
}

