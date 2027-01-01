/* ---------------- recurring tasks (round 2, R2-1) ----------------
   repeat: <schedule>[, keep copies][, catch up | after done]
   schedules: daily · every N days · weekdays · weekly · weekly on mon, thu · every N weeks [on …] ·
              monthly · monthly on day N · monthly on last day · every N months [on day N | on last day] · yearly · every N years */
const DOW = ['sun','mon','tue','wed','thu','fri','sat'];
function parseRepeat(s){
  let x = String(s || '').toLowerCase().trim(); if (!x) return null;
  const keep = /\bkeep copies\b/.test(x), catchup = /\bcatch up\b/.test(x), after = /\bafter done\b/.test(x);
  if (catchup && after) return null;
  x = x.replace(/\bkeep copies\b|\bcatch up\b|\bafter done\b/g, ' ').replace(/,|\band\b/g, ' ').replace(/\s+/g, ' ').trim();
  const days = str => { const out = []; for (const w of str.trim().split(' ')){ const i = DOW.indexOf(w.slice(0, 3)); if (i < 0 || (w.length > 3 && !(DOW[i] + ['day','day','sday','nesday','rsday','day','urday'][i]).startsWith(w))) return null; if (!out.includes(i)) out.push(i); } return out.length ? out.sort() : null; };
  const num = v => { const n = +v; return n >= 1 && n <= 999 ? n : null; };
  let r = null, m;
  if (x === 'daily' || x === 'every day') r = { freq:'day', n:1 };
  else if ((m = x.match(/^every (\d+) days?$/))) r = { freq:'day', n:num(m[1]) };
  else if (x === 'weekdays' || x === 'every weekday') r = { freq:'day', n:1, workdays:true };
  else if (x === 'weekly' || x === 'every week') r = { freq:'week', n:1 };
  else if ((m = x.match(/^(?:weekly|every week) on ([a-z ]+)$/))) r = { freq:'week', n:1, days:days(m[1]) };
  else if ((m = x.match(/^every (\d+) weeks?(?: on ([a-z ]+))?$/))) r = { freq:'week', n:num(m[1]), days: m[2] ? days(m[2]) : undefined };
  else if (x === 'monthly' || x === 'every month') r = { freq:'month', n:1 };
  else if ((m = x.match(/^(?:monthly|every month) on day (\d{1,2})$/))) r = { freq:'month', n:1, mday: +m[1] };
  else if (/^(?:monthly|every month) on (?:the )?last day$/.test(x)) r = { freq:'month', n:1, mday:'last' };
  else if ((m = x.match(/^every (\d+) months?(?: on day (\d{1,2})| on (?:the )?last day)?$/))) r = { freq:'month', n:num(m[1]), mday: m[2] ? +m[2] : / last day$/.test(x) ? 'last' : undefined };
  else if (x === 'yearly' || x === 'every year' || x === 'annually') r = { freq:'year', n:1 };
  else if ((m = x.match(/^every (\d+) years?$/))) r = { freq:'year', n:num(m[1]) };
  if (!r || !r.n || r.days === null || (typeof r.mday === 'number' && (r.mday < 1 || r.mday > 31))) return null;
  r.keep = keep; r.mode = catchup ? 'catchup' : after ? 'afterdone' : 'skip';
  return r;
}
const pd = s => { const [y, m, d] = String(s).split('-').map(Number); return new Date(y, m - 1, d, 12); };   // noon: DST-proof
const fd = d => d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
const addD = (d, k) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + k, 12);
const dim = (y, m) => new Date(y, m + 1, 0).getDate();
function stepAfter(r, d, anchor){                       // the first occurrence strictly after date d
  if (r.freq === 'day'){
    if (r.workdays){ let e = addD(d, 1); while (e.getDay() === 0 || e.getDay() === 6) e = addD(e, 1); return e; }
    return addD(d, r.n);
  }
  if (r.freq === 'week'){
    if (!r.days) return addD(d, 7 * r.n);
    const wk = x => Math.round((addD(x, -x.getDay()) - addD(anchor, -anchor.getDay())) / (7 * 864e5));
    for (let i = 1; i <= 7 * r.n + 7; i++){ const e = addD(d, i); if (r.days.includes(e.getDay()) && ((wk(e) % r.n) + r.n) % r.n === 0) return e; }
    return addD(d, 7 * r.n);
  }
  if (r.freq === 'month'){
    const want = r.mday ?? anchor.getDate();
    for (let k = 0; k <= 24 * r.n; k++){
      const y = d.getFullYear(), m0 = d.getMonth() + k, yy = y + Math.floor(m0 / 12), mm = ((m0 % 12) + 12) % 12;
      const diff = (yy - anchor.getFullYear()) * 12 + (mm - anchor.getMonth()); if (((diff % r.n) + r.n) % r.n) continue;
      const e = new Date(yy, mm, want === 'last' ? dim(yy, mm) : Math.min(want, dim(yy, mm)), 12);
      if (e > d) return e;
    }
  }
  if (r.freq === 'year'){
    for (let k = 0; k <= 4 * r.n + 4; k++){
      const yy = d.getFullYear() + k; if (((yy - anchor.getFullYear()) % r.n + r.n) % r.n) continue;
      const e = new Date(yy, anchor.getMonth(), Math.min(anchor.getDate(), dim(yy, anchor.getMonth())), 12);
      if (e > d) return e;
    }
  }
  return addD(d, 1);
}
function nextDue(r, dueStr, todayStr = today()){        // R2-1 Q3: skip missed (default) · catch up · after done
  const now = pd(todayStr), due = pd(isYmd(dueStr) ? dueStr : todayStr);     // never compute from an unreadable date
  if (r.mode === 'afterdone') return fd(stepAfter(r, now, now));
  let c = stepAfter(r, due, due);
  if (r.mode === 'catchup') return fd(c);
  for (let g = 0; c <= now && g < 5000; g++) c = stepAfter(r, c, due);        // skip missed: the next one AFTER today
  return fd(c);
}
const resetChecks = body => (body || '').replace(/^(\s*[-*+] )\[[xX]\]/gm, '$1[ ]');
const niceDate = s => pd(s).toLocaleDateString(undefined, { weekday:'short', day:'numeric', month:'short' });
const ymdCompact = s => String(s).replace(/-/g, '');

const daysBetween = (a, b) => Math.round((pd(b) - pd(a)) / 864e5);
/* R3-2, a repeating family rolls forward: the parent's due date moves to the next one, a subtask's own due date by as many
   days; fixed reminders go, relative ones are rebuilt from the new due date */
function rollDates(x, due){ x.remind = remindDone(x.remind, due); if (due) x.due = due; }
/* Recycle: the same file moves to the next date; everything unchecked (task, subtasks, notes); nothing logged */
async function recycleTask(t, r){
  const fam = [t, ...descendants(t.id).filter(d => d.status !== 'archived' && STATUSES.includes(d.status))], ids = fam.map(x => x.id);
  const next = nextDue(r, t.due), days = daysBetween(t.due, next);
  const change = x => { rollDates(x, x.id === t.id ? next : isYmd(x.due) ? ymdAdd(x.due, days) : ''); x.status = 'open'; x.completed = ''; x.body = resetChecks(x.body); };
  const steps = fam.map(x => x === t ? { id:x.id, change, stop:doneStop(x) } : { id:x.id, change, optional:true, skip:notUnder(t.id) });
  const shown = showDone(fam.map(x => doneMarkOf(x, x === t)));
  const { ok } = await saveAction(steps, { nothing:'nothing was marked done' });
  shown(ok);
  syncEditors(ids);
  if (!ok) return false;
  showUndo(`“${t.title}” — next: ${niceDate(next)}`, () => undoDone(steps));
  return true;
}
/* Copy (keep a record): the original is completed like any task and stops repeating; a copy carries the series */
function datedFile(title, ymd, taken, dir = ''){                // R2-5: in the task's own folder
  const used = new Set([...all().map(x => (x.file || '').toLowerCase()), ...taken]);
  const base = (dir ? dir + '/' : '') + slug(title) + '-' + ymdCompact(ymd); let n = 1, f = base + '.md';
  while (used.has(f.toLowerCase())) f = `${base}-${++n}.md`;
  taken.push(f.toLowerCase()); return f;
}
async function copyTask(t, r, { checkAll = false, ask = false } = {}){
  const id = t.id, next = nextDue(r, t.due), days = daysBetween(t.due, next), stamp = today(), series = t.series || t.id, repeat = t.repeat;
  const family = () => descendants(id).filter(d => d.status !== 'archived' && STATUSES.includes(d.status));
  const subs = family(), doneNow = checkAll ? [t, ...subs.filter(s => s.status !== 'done')] : [t];
  // the original: completed like any task; its repeat moves to the copy
  const change = x => { x.status = 'done'; x.completed = x.completed || stamp; x.remind = remindDone(x.remind); if (checkAll) x.body = tickLines(x.body);
    if (x.id === id){ x.repeat = ''; x.series = series; } };
  const steps = doneNow.map(x => x === t ? { id, change, stop:doneStop(x, { ask }) } : { id:x.id, change, optional:true, skip:notUnder(id) });
  // the copy (and fresh copies of its subtasks), all unchecked, made from the versions just saved as they were before Done
  const listed = new Map([t, ...subs].map(x => [x.id, doneMarkOf(x, x === t)])); let copies = [], marks = [], shown = () => {};
  const build = () => {
    marks = []; const idMap = new Map(), taken = [], was = new Map(steps.filter(s => s.was).map(s => [s.id, s.was]));
    return [get(id), ...family()].map(now => {
      const x = { ...now, ...was.get(now.id) }, main = x.id === id;
      const c = { ...x, extra:{ ...x.extra }, collections:[...x.collections], id:newId(), version:null, isNew:true, status:'open', completed:'',
        body: resetChecks(x.body), repeat: main ? repeat : '', series: main ? series : x.series || '', remind:[...(x.remind || [])], remindOrig:undefined, raw:undefined, before:undefined };
      idMap.set(x.id, c.id); if (listed.has(x.id)) marks.push({ ...listed.get(x.id), id:c.id });      // R4-12: the copy shows that Done worked
      rollDates(c, main ? next : isYmd(x.due) ? ymdAdd(x.due, days) : '');   // the copies get the relative reminders, rebuilt (R3-2)
      c.remind = c.remind.filter(isRemind);
      c.parent = main ? x.parent : (idMap.get(x.parent) || x.parent);
      c.file = datedFile(x.title, c.due || next, taken, x.list);
      c.unknown = unknownBits(c);
      return c;
    });
  };
  const dropCopies = async () => { for (const c of [...copies].reverse()){ const x = get(c.id); if (x?.isNew) S.tasks.delete(c.id); else if (x) await removeTask(x, { trash:false }); } };   // its own just-made copies: no trash
  const makeCopies = async () => {
    if (subs.length > doneNow.length - 1) await poll(true);        // R4-8: subtasks that are copied but not saved: get their newest version first
    copies = build(); for (const c of copies) S.tasks.set(c.id, c);
    shown = showDone(marks); render();
    for (const c of copies) if (!(await saveTask(c))){ await dropCopies(); return false; }
    return true;
  };
  const res = await saveAction(steps, { more:makeCopies, nothing:'nothing was marked done' });
  shown(res.ok);
  syncEditors(steps.map(s => s.id));
  if (res.ask) return toggleDone(get(id));
  if (!res.ok) return false;
  showUndo(`Done — copy for ${niceDate(next)} created`, async () => { await dropCopies(); return undoDone(steps); });
  return true;
}
