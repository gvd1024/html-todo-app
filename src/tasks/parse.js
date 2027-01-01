/* ---------------- parse / serialize ---------------- */
function titleFromName(n){ return baseName(n).replace(/\.md$/,'').replace(/[-_]+/g,' ').replace(/^\w/, c=>c.toUpperCase()); }
function asArr(v){ return v == null || v === '' ? [] : Array.isArray(v) ? v.map(String) : String(v).split(',').map(s=>s.trim()).filter(Boolean); }
function parseTask(path, text, version){
  const raw = text, eol = /\r\n/.test(text) ? '\r\n' : '\n';   // T1-5: CRLF files (Notepad, OneDrive web) are read as LF, written back as CRLF
  const bom = text.charCodeAt(0) === 0xFEFF; if (bom) text = text.slice(1);   // R2-22: a BOM (Notepad's "UTF-8 with BOM") is kept, not read as part of the frontmatter
  text = text.replace(/\r\n/g, '\n');
  let fm = {}, body = text, bad = false;
  const m = text.match(/^---\r?\n([\s\S]*?)\r?\n---[ \t]*(?:\r?\n|$)([\s\S]*)$/);
  if (m){ try { fm = jsyaml.load(m[1], { schema: jsyaml.CORE_SCHEMA }) || {}; if (typeof fm !== 'object' || Array.isArray(fm)) { fm = {}; bad = true; } }
          catch(e){ bad = true; fm = {}; } body = m[2]; }
  const t = {
    file: path, version, raw, eol, bom, readonly: bad,
    id: String(fm.id ?? ('f-' + path.replace(/\.md$/,''))),
    title: fm.title != null ? String(fm.title) : titleFromName(path),
    status: String(fm.status || 'open'), prefix: fm.prefix != null ? String(fm.prefix) : '',
    list: dirOf(path), collections: asArr(fm.collections), parent: fm.parent ? String(fm.parent) : '',      // R2-5: t.list is the folder ('' = root)
    order: Number.isFinite(+fm.order) && fm.order !== null && fm.order !== '' ? +fm.order : null,
    due: fm.due ? String(fm.due) : '', repeat: fm.repeat ? String(fm.repeat) : '', series: fm.series ? String(fm.series) : '',
    completed: fm.completed ? String(fm.completed) : '',
    demoted_into: fm.demoted_into ? String(fm.demoted_into) : '',
    ...remindFrom(fm),
    body, extra: {}, noId: fm.id == null,
  };
  for (const k of Object.keys(fm)) if (!KNOWN.includes(k)) t.extra[k] = fm[k];
  t.unknown = unknownBits(t);
  return t;
}
function unknownBits(t){            // R1-12: flag (never change) frontmatter the app doesn't recognize
  const u = Object.keys(t.extra).map(k => `${k}: ${JSON.stringify(t.extra[k])}`);
  if (!STATUSES.includes(t.status)) u.unshift(`status: ${t.status}`);
  if (t.prefix && !PREFIXES.includes(t.prefix)) u.unshift(`prefix: ${t.prefix}`);
  if (t.repeat && !parseRepeat(t.repeat)) u.unshift(`repeat: ${t.repeat}`);
  if (t.due && !isYmd(t.due)) u.unshift(`due: ${t.due}`);      // T1-4: not a real YYYY-MM-DD date
  const badR = (t.remind || []).filter(e => !isRemind(e)); if (badR.length) u.push(`remind: ${badR.join(', ')}`);   // R2-22: never rings, kept as is
  return u;
}
function isYmd(s){ const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(s || '')); if (!m) return false;
  const d = new Date(+m[1], +m[2] - 1, +m[3], 12); return d.getFullYear() === +m[1] && d.getMonth() === +m[2] - 1 && d.getDate() === +m[3]; }
function serializeTask(t){
  const fm = { id:t.id, title:t.title, status:t.status };
  if (t.prefix) fm.prefix = t.prefix;
  if (t.collections.length) fm.collections = t.collections;
  if (t.parent) fm.parent = t.parent;
  fm.order = t.order ?? 1;
  if (t.due) fm.due = t.due;
  const rv = remindValue(t); if (rv !== undefined) fm.remind = rv;
  if (t.remind_text) fm.remind_text = t.remind_text;
  if (t.repeat) fm.repeat = t.repeat;
  if (t.series) fm.series = t.series;
  if (t.completed) fm.completed = t.completed;
  if (t.demoted_into) fm.demoted_into = t.demoted_into;
  Object.assign(fm, t.extra);
  const y = jsyaml.dump(fm, { schema: jsyaml.CORE_SCHEMA, lineWidth: -1, flowLevel: 1 });
  const out = (t.bom ? '\uFEFF' : '') + '---\n' + y + '---\n' + (t.body || '');
  return t.eol === '\r\n' ? out.replace(/\r?\n/g, '\r\n') : out;   // keep the file's own line endings
}
