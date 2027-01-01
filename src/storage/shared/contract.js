/* ---------------- storage connectors (storage-spec S-2) ----------------
   Every store: list() → [{path, version}], read(path) → {text, version},
   write(path, text, expected) → version (ConflictError if the file moved on or vanished),
   create(path, text) → version (ExistsError if taken), remove(path, expected),
   changes() → [{path, version?, deleted?}] since the previous call (first call = baseline).
   `path` is relative to the location's folder; `version` is opaque (compare for equality only).
   R2-5 folders: move(from, to, expected) → version (ConflictError / ExistsError), folders() → folder paths known from
   the last listing or check (null = not known yet), createFolder(path), renameFolder(path, newPath), removeFolder(path)
   (only when empty).
   For what this device keeps: scopeName() → the label for this folder; copyScope() → the same, when a device copy can be
   kept (see cache.js), or null. prepare() (optional) runs once before the first load.
   `caps` says what this storage can do. What people read about it comes from its place (places.js). */
function baseName(p){ return String(p).split('/').pop(); }
const TRASH = '.trash';                       // R2-8 Deleted A: the hidden trash folder inside the task folder (every store)
/* R2-5 folders: a task's folder is the folder its file is in ('' = the task folder itself, shown as "/ (root)").
   Paths use '/', so a tree of folders only needs MAX_DEPTH raised; one level for now. Names starting with . or _ are
   hidden/system (e.g. .trash) and never folders of tasks. */
const MAX_DEPTH = 1;
function dirOf(p){ const s = String(p), i = s.lastIndexOf('/'); return i < 0 ? '' : s.slice(0, i); }
const joinPath = (dir, name) => dir ? dir + '/' + name : name;
const hiddenSeg = s => /^[._]/.test(s);
function isFolderPath(d){ const segs = String(d).split('/'); return !!d && segs.length <= MAX_DEPTH && !segs.some(s => !s || hiddenSeg(s)); }
/* A task file: .md, not _/. named, not README, at most MAX_DEPTH folders down, and never inside a hidden folder such as
   .trash (checked per path segment) */
function isTaskPath(p){ const segs = String(p).split('/'), n = segs.pop();
  return /\.md$/i.test(n) && !/^[_.]/.test(n) && !/^readme\.md$/i.test(n) && segs.length <= MAX_DEPTH && !segs.some(s => !s || hiddenSeg(s)); }
function isStorePath(p){ return p === CONFIG_FILE || isTaskPath(p); }
async function listDiff(store){             // changes() for stores without a native change feed
  const now = new Map((await store.list()).map(e => [e.path, e.version]));
  const prev = store._snap; store._snap = now; if (!prev) return [];
  const out = [];
  for (const [p, v] of now) if (prev.get(p) !== v) out.push({ path:p, version:v });
  for (const p of prev.keys()) if (!now.has(p)) out.push({ path:p, deleted:true });
  return out;
}

