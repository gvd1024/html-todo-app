/* The line-level edit of remind: (the shared contract with HTA Alarms; tests/fixtures/frontmatter). Only the remind
   line(s) change: every other byte stays (key order, unknown keys, comments, quoting, CRLF/LF, BOM, body).
   → the new text, or null when it can't be done safely (no frontmatter, two remind keys, an unreadable value). */
const RP_KEY = /^([A-Za-z_][A-Za-z0-9_-]*)[ \t]*:(?:[ \t]|$)/;
const RP_BEFORE = ['id','title','status','prefix','collections','parent','order','due'];
function fmLines(text){                                // the file's lines with their own terminators
  const out = []; let i = 0;
  while (i < text.length){ const j = text.indexOf('\n', i); if (j < 0){ out.push([text.slice(i), '']); break; }
    const line = text.slice(i, j); if (line.endsWith('\r')) out.push([line.slice(0, -1), '\r\n']); else out.push([line, '\n']); i = j + 1; }
  return out;
}
function rpScalar(s){                                  // one YAML scalar token → { value, raw } or null (not a simple scalar)
  s = s.trim(); if (!s) return null;
  if (s[0] === '"'){ let v = '', i = 1;
    for (; i < s.length; i++){ const c = s[i]; if (c === '"') break;
      if (c === '\\'){ const n = s[++i], esc1 = { n:'\n', t:'\t', r:'\r', '"':'"', '\\':'\\', '/':'/' };
        if (n === 'u'){ const h = s.slice(i + 1, i + 5); if (!/^[0-9a-fA-F]{4}$/.test(h)) return null; v += String.fromCharCode(parseInt(h, 16)); i += 4; }
        else if (n in esc1) v += esc1[n]; else return null; }
      else v += c; }
    return i === s.length - 1 ? { value:v, raw:s } : null; }
  if (s[0] === "'"){ let v = '', i = 1;
    for (; i < s.length; i++){ if (s[i] === "'"){ if (s[i + 1] === "'"){ v += "'"; i++; continue; } break; } v += s[i]; }
    return i === s.length - 1 ? { value:v, raw:s } : null; }
  if (/^[\[\]{}&*!|>%@`]/.test(s) || /: /.test(s)) return null;
  return { value:s, raw:s };
}
/* A trailing YAML comment removed: a # at the start or after a space/tab, outside quotes. A quote opens a quoted
   token only at its start (nothing before it, or [ or ,), so "Geoff's # note" is plain text with a comment. */
function rpStripComment(s){
  let q = '', last = '';
  for (let i = 0; i < s.length; i++){ const c = s[i];
    if (q){ if (q === '"' && c === '\\'){ i++; continue; } if (c === q){ if (q === "'" && s[i + 1] === "'"){ i++; continue; } q = ''; } last = c; continue; }
    if ((c === "'" || c === '"') && (last === '' || last === '[' || last === ',')){ q = c; last = c; continue; }
    if (c === '#' && (i === 0 || s[i - 1] === ' ' || s[i - 1] === '\t')) return s.slice(0, i);
    if (c !== ' ' && c !== '\t') last = c; }
  return s;
}
function rpValue(first, cont){                         // the value of a key: its line + continuation lines → [{ value, raw }] or null
  let v = rpStripComment(first).trim();
  if (!v || v === '~' || v === 'null'){
    if (!cont.length) return [];
    const out = []; for (const l of cont){ const m = /^[ \t]*-(?:[ \t]+(.*))?$/.exec(l); if (!m) return null;
      const x = rpScalar(rpStripComment(m[1] || '')); if (!x) return null; out.push(x); }
    return out;
  }
  if (cont.length) return null;                        // a value on the key line plus more lines: not ours to touch
  if (v === '[]') return [];
  if (v[0] === '['){ if (!v.endsWith(']')) return null;
    const inner = v.slice(1, -1), items = []; let cur = '', q = '';
    for (let i = 0; i < inner.length; i++){ const c = inner[i];
      if (q){ cur += c; if (c === q && !(q === '"' && inner[i - 1] === '\\')){ if (q === "'" && inner[i + 1] === "'"){ cur += inner[++i]; continue; } q = ''; } continue; }
      if (c === '"' || c === "'"){ q = c; cur += c; continue; }
      if (c === '[' || c === ']' || c === '{' || c === '}') return null;
      if (c === ','){ items.push(cur); cur = ''; continue; }
      cur += c; }
    if (q) return null; if (cur.trim() || items.length) items.push(cur);
    const out = []; for (const it of items){ if (!it.trim()) continue; const x = rpScalar(it); if (!x) return null; out.push(x); }
    return out;
  }
  const x = rpScalar(v); return x ? [x] : null;
}
const rpPlainOk = v => /^[^\s\[\]{}#&*!|>'"%@`,-][^\[\]{},#]*$/.test(v) && !/: |:$|\s$/.test(v) && !/^(null|~|true|false)$/i.test(v);
const rpQuote = v => '"' + String(v).replace(/\\/g, '\\\\').replace(/"/g, '\\"').replace(/\n/g, '\\n').replace(/\t/g, '\\t') + '"';
function remindPatch(text, entries){
  const bom = text.charCodeAt(0) === 0xFEFF ? '\uFEFF' : '', lines = fmLines(bom ? text.slice(1) : text);
  if (!lines.length || !/^---[ \t]*$/.test(lines[0][0]) || !lines[0][1]) return null;
  let close = -1; for (let i = 1; i < lines.length; i++) if (/^---[ \t]*$/.test(lines[i][0])){ close = i; break; }
  if (close < 0) return null;
  const eol = lines[0][1];
  const keys = [];                                     // top-level keys: { key, start, end (exclusive), value }
  for (let i = 1; i < close; i++){ const m = RP_KEY.exec(lines[i][0]); if (!m) continue;
    const rest = lines[i][0].slice(m[0].length), emptyVal = !rpStripComment(rest).trim();
    let j = i + 1; while (j < close && lines[j][0] !== '' && (/^[ \t]/.test(lines[j][0]) || (emptyVal && /^-([ \t]|$)/.test(lines[j][0])))) j++;
    keys.push({ key:m[1], start:i, end:j, rest }); }
  const rk = keys.filter(k => k.key === 'remind'); if (rk.length > 1) return null;
  const old = rk.length ? rpValue(rk[0].rest, lines.slice(rk[0].start + 1, rk[0].end).map(l => l[0])) : [];
  if (!old) return null;
  const rawOf = new Map(old.map(x => [x.value, x.raw]));
  const vals = remindNorm(entries), toks = vals.map(v => rawOf.get(v) ?? (rpPlainOk(v) ? v : rpQuote(v)));
  const out = !toks.length ? [] : [[`remind: ${toks.length === 1 ? toks[0] : '[' + toks.join(', ') + ']'}`, rk.length ? lines[rk[0].end - 1][1] || eol : eol]];
  let at, del = 0;
  if (rk.length){ at = rk[0].start; del = rk[0].end - rk[0].start; }
  else { if (!out.length) return bom + lines.map(l => l[0] + l[1]).join('');
    const due = keys.find(k => k.key === 'due'), before = [...keys].reverse().find(k => RP_BEFORE.includes(k.key));
    at = (due || before)?.end ?? close; }
  lines.splice(at, del, ...out);
  return bom + lines.map(l => l[0] + l[1]).join('');
}
/* R2-29/R2-30: the same kind of line-level edit for one other key (the list view's due and collections changes):
   only that key's line(s) change, every other byte stays. value: a string, a list of strings, or null/'' = remove the
   key. Unchanged list items keep their own spelling (quoting); new values are written the way serializeTask would
   (js-yaml CORE). A new key goes after the last key that comes before it in the contract's order, else at the end.
   → the new text, or null when it can't be done safely (then the caller writes the whole file as before). */
function fmSetKey(text, key, value){
  const bom = text.charCodeAt(0) === 0xFEFF ? '﻿' : '', lines = fmLines(bom ? text.slice(1) : text);
  if (!lines.length || !/^---[ \t]*$/.test(lines[0][0]) || !lines[0][1]) return null;
  let close = -1; for (let i = 1; i < lines.length; i++) if (/^---[ \t]*$/.test(lines[i][0])){ close = i; break; }
  if (close < 0) return null;
  const eol = lines[0][1], keys = [];
  for (let i = 1; i < close; i++){ const m = RP_KEY.exec(lines[i][0]); if (!m) continue;
    const rest = lines[i][0].slice(m[0].length), emptyVal = !rpStripComment(rest).trim();
    let j = i + 1; while (j < close && lines[j][0] !== '' && (/^[ \t]/.test(lines[j][0]) || (emptyVal && /^-([ \t]|$)/.test(lines[j][0])))) j++;
    keys.push({ key:m[1], start:i, end:j, rest }); }
  const ks = keys.filter(k => k.key === key); if (ks.length > 1) return null;
  const old = ks.length ? rpValue(ks[0].rest, lines.slice(ks[0].start + 1, ks[0].end).map(l => l[0])) : [];
  if (!old) return null;
  const rawOf = new Map(old.map(x => [x.value, x.raw]));
  const dump = v => jsyaml.dump(typeof v === 'number' ? v : String(v), { schema: jsyaml.CORE_SCHEMA, lineWidth: -1 }).replace(/\n$/, '');
  const flowOk = x => /^['"]/.test(x) || !/[,\[\]{}]/.test(x);          // inside [ … ] a bare , [ ] { } would split or break the list
  const tok = v => { const x = rawOf.get(v) ?? dump(v); return !Array.isArray(value) || flowOk(x) ? x : rpQuote(v); };
  const empty = value == null || value === '' || (Array.isArray(value) && !value.length);
  const line = empty ? null : `${key}: ${Array.isArray(value) ? '[' + value.map(tok).join(', ') + ']' : tok(value)}`;
  if (line && /\n/.test(line)) return null;
  const out = line ? [[line, ks.length ? lines[ks[0].end - 1][1] || eol : eol]] : [];
  let at, del = 0;
  if (ks.length){ at = ks[0].start; del = ks[0].end - ks[0].start; }
  else { if (!out.length) return bom + lines.map(l => l[0] + l[1]).join('');
    const before = KNOWN.slice(0, Math.max(0, KNOWN.indexOf(key))), prev = [...keys].reverse().find(k => before.includes(k.key));
    at = prev ? prev.end : close; }
  lines.splice(at, del, ...out);
  return bom + lines.map(l => l[0] + l[1]).join('');
}
/* The text to save for a task that has a file (pure): only the lines whose value changed are touched, in the front matter
   (fmSetKey, remindPatch) and the body, so key order, comments, quoting and unknown keys stay as they are. A state that is
   exactly the one before the last save (Undo) gives that file's own bytes back. The result is read again and must say what
   the task says; if it doesn't, or a line can't be edited safely, the whole file is written new (serializeTask). */
const TASK_FIELDS = ['title', 'status', 'prefix', 'collections', 'parent', 'order', 'due', 'remind', 'remind_text', 'repeat', 'series', 'completed', 'demoted_into'];
const remindSame = (a, b) => { const v = x => (x.remind || []).length ? remindValue(x) : null; return JSON.stringify(v(a)) === JSON.stringify(v(b)); };      // [] = no key
function sameTask(a, b){ return a.id === b.id && a.body === b.body && !a.readonly && !a.noId && remindSame(a, b) && [...TASK_FIELDS, 'extra'].every(k => k === 'remind' || JSON.stringify(a[k]) === JSON.stringify(b[k])); }
function taskText(t){
  if (t.isNew || t.raw == null) return serializeTask(t);
  const was = parseTask(t.file || 'x.md', t.raw, ''); if (sameTask(was, t)) return t.raw;
  if (t.before != null && sameTask(parseTask(t.file || 'x.md', t.before, ''), t)) return t.before;
  if (was.readonly || was.noId) return serializeTask(t);
  let out = t.raw;
  for (const k of TASK_FIELDS){
    const clear = k === 'remind' && t.status === 'done' && was.status !== 'done' && !(t.remind || []).length;      // Done also takes an empty `remind: []` out, like donePatch
    if (!clear && (k === 'remind' ? remindSame(was, t) : JSON.stringify(was[k]) === JSON.stringify(t[k]))) continue;
    out = k === 'remind' ? remindPatch(out, t.remind) : fmSetKey(out, k, t[k]); if (out == null) return serializeTask(t); }
  if (was.body !== t.body){
    const head = /^\uFEFF?---\r?\n[\s\S]*?\r?\n---[ \t]*(?:\r?\n|$)/.exec(out); if (!head) return serializeTask(t);
    out = head[0] + (/\n$/.test(head[0]) || !t.body ? '' : t.eol) + (t.eol === '\r\n' ? (t.body || '').replace(/\r?\n/g, '\r\n') : t.body || ''); }
  return sameTask(parseTask(t.file || 'x.md', out, ''), t) ? out : serializeTask(t);
}
/* Done on one plain task, line by line (HTA Alarms' donePatch, the same bytes): status, completed, and the reminders go
   (⚠ entries stay). null when it can't be done safely. */
function donePatch(text, day){
  const t = parseTask('x.md', text, ''); if (t.readonly) return null;
  let out = remindPatch(text, remindDone(t.remind)); if (out == null) return null;
  out = fmSetKey(out, 'status', 'done'); return out == null ? null : fmSetKey(out, 'completed', t.completed || day);
}
