/* ---------------- reminders (R2-22; model and grammar of data format 6: R3-1) ----------------
   One entry:  YYYY-MM-DD[ HH:MM][ silent][ due(+|-)N[@HH:MM]]
     2026-12-27                     a date only: shows in the lists, never rings
     2026-12-28 17:00               rings and is spoken (HTA Alarms) · … silent: the popup without the voice
     2026-12-29 12:00 due-2@12:00   relative: the date and time of this occurrence, then the rule (2 days before the due
                                    date at 12:00; due+0 = on the day; no @ = a date-only rule)
   The first part is always the actual date and time; only a changed due date is ever worked out from the rule.
   remind: is a plain string for one entry, a sorted YAML flow list for several, no key for none. remind_text: optional.
   t.remind = the entries as strings (file order); t.remindOrig = the value as read (written back untouched while the
   entries don't change); an entry that doesn't fit the grammar is flagged ⚠, kept and never rings.
   Everything here is pure (rule 15); HTA Alarms has the same rules (android/core, Remind.kt), tests/fixtures/frontmatter. */
const RM_RE = /^(\d{4}-\d{2}-\d{2})(?: (\d{2}):(\d{2}))?( silent)?(?: due([+-])(\d{1,3})(?:@(\d{2}):(\d{2}))?)?$/;
function rmParse(e){                                   // → { d, hm ('' = no time), silent, rel: null | { n, hm } } or null
  const m = RM_RE.exec(String(e ?? '')); if (!m || !isYmd(m[1])) return null;
  const ok = (h, mi) => h == null || (+h < 24 && +mi < 60); if (!ok(m[2], m[3]) || !ok(m[7], m[8])) return null;
  return { d:m[1], hm: m[2] ? m[2] + ':' + m[3] : '', silent: !!m[4],
    rel: m[5] ? { n: (m[5] === '-' ? -1 : 1) * +m[6] || 0, hm: m[7] ? m[7] + ':' + m[8] : '' } : null };
}
function rmFormat(o){ return o.d + (o.hm ? ' ' + o.hm : '') + (o.silent ? ' silent' : '')
  + (o.rel ? ` due${o.rel.n < 0 ? '-' : '+'}${Math.abs(o.rel.n)}${o.rel.hm ? '@' + o.rel.hm : ''}` : ''); }
const isRemind = e => !!rmParse(e);                    // a valid entry of any kind
const remindTimed = e => !!rmParse(e)?.hm;             // …that rings (has a time)
const remindPlain = e => /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$/.test(e) && isRemind(e);   // all that format 5 knows
/* The answer to a ringing reminder: to = null (Dismiss) or 'YYYY-MM-DD HH:MM' (Snooze, Reschedule). Two reminders at
   the same minute are one popup, so the answer applies to both. Relative: only this occurrence changes, the rule stays.
   Fixed: Dismiss leaves the date, or nothing when the task has another reminder that day. → the new list, or null when
   the entry isn't there any more. */
function remindAnswer(list, entry, to){
  const p0 = rmParse(entry); if (!p0 || !list.includes(entry)) return null;
  const hit = list.filter(e => { const p = rmParse(e); return p && p.d === p0.d && p.hm === p0.hm; }), out = list.filter(e => !hit.includes(e));
  const [d, hm] = to ? to.split(' ') : [p0.d, ''];
  let bare = false;
  for (const e of hit){ const p = rmParse(e); if (to || p.rel) out.push(rmFormat({ ...p, d, hm })); else bare = true; }
  if (bare && !out.some(e => rmParse(e)?.d === p0.d)) out.push(p0.d);
  return [...new Set(out)];
}
/* the date of some reminders (`which` = entries) moves: swipe, drag, arrows, the date popup. The time stays, unless it would
   already be past (then only the date is kept, so nothing rings late); a relative one moves for this occurrence only */
const remindOn = (list, d) => (list || []).filter(e => rmParse(e)?.d === d);
function remindMoveDate(list, which, d, now = Date.now()){
  return [...new Set((list || []).map(e => { const p = which.includes(e) ? rmParse(e) : null; if (!p || p.d === d) return e;
    const o = { ...p, d }; if (o.hm && remindMs(d + ' ' + o.hm) <= now){ o.hm = ''; if (!o.rel) o.silent = false; } return rmFormat(o); }))];
}
/* A change of some reminders (was → want), made again on the newest list (R4-8). One that was answered or snoozed elsewhere
   counts as the same reminder when it's on the same day. */
function remindMerge(now, was, want){
  const gone = was.filter(e => !want.includes(e)), added = want.filter(e => !was.includes(e)), out = [...(now || [])];
  for (const e of gone){ const d = rmParse(e)?.d; let i = out.indexOf(e); if (i < 0) i = out.findIndex(x => d && rmParse(x)?.d === d && !was.includes(x)); if (i >= 0) out.splice(i, 1); }
  return [...new Set([...out, ...added])];
}
/* the due date changed: relative reminders are rebuilt from their rule (one that lands in the past keeps only its date,
   so nothing rings late); without a due date they become fixed at their current dates. Fixed ones never move. */
function remindDue(list, due, now = Date.now()){
  if (due && !isYmd(due)) return [...(list || [])];
  return [...new Set((list || []).map(e => { const p = rmParse(e); if (!p?.rel) return e;
    if (!due) return rmFormat({ d:p.d, hm:p.hm, silent: p.silent && !!p.hm, rel:null });
    const o = { ...p, d: ymdAdd(due, p.rel.n), hm: p.rel.hm }; if (o.hm && remindMs(o.d + ' ' + o.hm) <= now) o.hm = '';
    return rmFormat(o); }))];
}
const remindBad = list => (list || []).filter(e => !isRemind(e));                             // ⚠ entries: only a person removes them
/* Done (R3-2): every reminder goes; on a repeating task the relative ones are rebuilt for the next due date */
const remindDone = (list, nextDue = '', now = Date.now()) => !nextDue ? remindBad(list)
  : remindDue((list || []).filter(e => { const p = rmParse(e); return !p || p.rel; }), nextDue, now);
/* R3-4: the remind date that counts = the latest one up to today, else the earliest later one ('' = none) */
function remindCount(list, day){ const ds = (list || []).map(rmParse).filter(Boolean).map(p => p.d).sort(), past = ds.filter(d => d <= day);
  return past.length ? past[past.length - 1] : ds[0] || ''; }
/* R3-4: on every save, remind dates older than the one that counts go; never relative ones on a repeating task or ⚠ entries */
function mainDate(t, day){                              // R3-4: the one date a task is listed by → { kind: 'due' | 'remind' | '', d }
  const due = isYmd(t.due) ? t.due : '', r = remindCount(t.remind, day);
  if (due && (due <= day || !r || due <= r)) return { kind:'due', d:due };
  return r ? { kind:'remind', d:r } : { kind:'', d:'' };
}
function remindTidy(list, day, repeats){ const c = remindCount(list, day);
  return (list || []).filter(e => { const p = rmParse(e); return !p || p.d >= c || (repeats && p.rel); }); }
function remindFrom(fm){
  const v = fm.remind; let list;
  if (v == null || v === '') list = [];
  else if (Array.isArray(v)) list = v.filter(x => x != null && x !== '').map(x => typeof x === 'object' ? JSON.stringify(x) : String(x));
  else list = [typeof v === 'object' ? JSON.stringify(v) : String(v)];
  return { remind: list, remindOrig: v, remindKey: JSON.stringify(list), remind_text: fm.remind_text != null ? String(fm.remind_text) : '' };
}
const remindNorm = list => [...new Set((list || []).map(String))].sort();
function remindValue(t){                               // what serializeTask writes for remind: (undefined = no key)
  const list = t.remind || [];
  if (t.remindOrig !== undefined && t.remindOrig !== null && t.remindOrig !== '' && JSON.stringify(list) === t.remindKey) return t.remindOrig;   // untouched
  const n = remindNorm(list); return !n.length ? undefined : n.length === 1 ? n[0] : n;
}
const remindParts = e => { const p = rmParse(e); return { d:p.d, hm:p.hm }; };
const remindMs = e => { const { d, hm } = remindParts(e); if (!hm) return NaN; const [y, mo, dd] = d.split('-').map(Number), [h, mi] = hm.split(':').map(Number); return new Date(y, mo - 1, dd, h, mi).getTime(); };
function remindAt(ms){ const d = new Date(ms); return fd(d) + ' ' + String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0'); }
const remindRepeats = t => !!(t.repeat && isYmd(t.due));      // a repeating task: a repeat phrase and a real due date (R3-2)
/* snooze math, shared by the popup (HTA Alarms has the same rules): 10 min / 1 hour from now; tomorrow = the entry's
   own time of day on tomorrow's date (a calendar day, so a DST change doesn't move it) */
function snoozeTo(kind, entry, now = Date.now()){
  if (kind === '10m') return remindAt(Math.floor(now / 60000) * 60000 + 10 * 60000);
  if (kind === '1h') return remindAt(Math.floor(now / 60000) * 60000 + 60 * 60000);
  if (kind === 'tomorrow') return ymdAdd(fd(new Date(now)), 1) + ' ' + (remindTimed(entry) ? remindParts(entry).hm : remindAt(now).slice(11));
  return null;
}
