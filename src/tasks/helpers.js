/* ---------------- task helpers ---------------- */
const all = () => [...S.tasks.values()];
const get = id => S.tasks.get(id);
const byFile = p => p && all().find(t => t.file && t.file.toLowerCase() === p.toLowerCase());
const kids = id => all().filter(t => t.parent === id).sort(byOrder);
function byOrder(a,b){ return (a.order ?? 1e9) - (b.order ?? 1e9) || a.title.localeCompare(b.title); }
function descendants(id){ const out = []; for (const c of kids(id)){ out.push(c, ...descendants(c.id)); } return out; }
function isAncestor(a, b){ let cur = get(b), guard = 0; while (cur && cur.parent && guard++ < 100){ if (cur.parent === a) return true; cur = get(cur.parent); } return false; }
function hasParent(t){ return t.parent && S.tasks.has(t.parent) && t.parent !== t.id; }
function nextOrder(siblings){ return siblings.length ? Math.max(...siblings.map(s => s.order ?? 0)) + 1 : 1; }
function today(){ const d = new Date(); return d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0'); }
function addDays(n){ const d = new Date(); d.setDate(d.getDate()+n); return d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0'); }
function newId(){ return 't-' + today().replace(/-/g,'') + '-' + Math.random().toString(36).slice(2,6); }
/* S-11 naming rules: one-way slug with dashes; safe on Windows and in cloud storage; the exact title lives in frontmatter. */
const RESERVED = /^(con|prn|aux|nul|com[1-9]|lpt[1-9])$/i;
function slug(s){
  let x = String(s || '').normalize('NFKC').toLowerCase()
    .replace(/[<>:"/\\|?*\u0000-\u001f]/g, ' ')
    .replace(/[^\p{L}\p{N}]+/gu, '-').replace(/^-+|-+$/g, '');
  x = x.slice(0, 40).replace(/-+$/, '');
  if (!x) x = 'task';
  if (RESERVED.test(x)) x += '-task';
  return x;
}
function uniqueFile(title, dir = '', taken = []){
  const used = new Set([...all().map(t => (t.file || '').toLowerCase()), ...taken.map(s => s.toLowerCase())]);
  const base = slug(title); let n = 1, f = dir + base + '.md';
  while (used.has(f.toLowerCase())) f = `${dir}${base}-${++n}.md`;
  return f;
}
const CK_RE = /^(\s*)[-*+] \[( |x|X)\] ?(.*)$/;
function checklistStats(body){ let done = 0, total = 0; for (const l of (body||'').split('\n')){ const m = l.match(CK_RE); if (m){ total++; if (m[2] !== ' ') done++; } } return { done, total }; }
function prefixOf(t){ return t.prefix || 'checkbox'; }

