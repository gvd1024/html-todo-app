/* ---------------- saving one action (R4-8) ----------------
   Done, a new date, tags, and their Undo each change a few fields of one or more tasks. If a file was changed elsewhere in
   the meantime, HTA reads the newest version, applies only that change to it and saves once more, without a question.

   An action is a list of steps, one per task file, saved in order:
     { id,
       change(task)     sets the new values; it may run again, on a newer version of the task
       stop(task)       optional, asked about a newer version: a message when the action no longer fits it, or ASK
       skip(task)       optional: true = leave this task alone
       optional: true   fine if the file was deleted elsewhere
       back: true       takes a change back, so the file gets its old text again, old remind dates included }
   Either every step is saved, or the files already saved are put back. */
const ASK = 'ask';                                     // stop() → the person has to answer something first
const ACTION_FIELDS = ['status', 'completed', 'body', 'due', 'remind', 'repeat', 'series', 'collections'];
const fieldsOf = t => Object.fromEntries(ACTION_FIELDS.map(k => [k, Array.isArray(t[k]) ? [...t[k]] : t[k]]));
const sameValue = (a, b) => JSON.stringify(a ?? '') === JSON.stringify(b ?? '');

/* Take a change back (pure, on `t`): was = before it, did = after it. A field that has changed again since stays. */
function putBack(t, was, did){
  const mine = k => !sameValue(was[k], did[k]), still = k => sameValue(t[k], did[k]);
  const dueBack = mine('due') && still('due'), remindLater = !still('remind');
  for (const k of ACTION_FIELDS){
    if (!mine(k)) continue;
    if (still(k)) t[k] = Array.isArray(was[k]) ? [...was[k]] : was[k];
    else if (k === 'body') t.body = checksBack(was.body, did.body, t.body);
  }
  if (dueBack && remindLater) t.remind = remindDue(t.remind, t.due);      // reminders from elsewhere follow the date that came back
}
/* Notes that were edited since (pure): only the lines the change ticked or unticked go back */
function checksBack(was, did, now){
  const a = (was || '').split('\n'), b = (did || '').split('\n'), out = (now || '').split('\n');
  if (a.length !== b.length) return now;
  let from = 0;
  b.forEach((line, i) => { if (line === a[i]) return; const at = out.indexOf(line, from); if (at >= 0){ out[at] = a[i]; from = at + 1; } });
  return out.join('\n');
}

/* A task takes over another version of its file. It stays the same object, so everything that holds it sees the new one;
   `loads` tells a step that what it applied is gone. */
function takeVersion(t, p){
  const keep = { id:t.id, dupOf:t.dupOf, loads:(t.loads || 0) + 1 };
  for (const k of Object.keys(t)) delete t[k];
  Object.assign(t, p, keep);
}
async function readNewest(t){ const { text, version } = await S.store.read(t.file); takeVersion(t, parseTask(t.file, text, version)); }

/* → { ok } when everything is saved; { ok:false } when nothing is (the person was told why); { ok:false, ask:true } after ASK.
   more() = optional further work that belongs to the action (the copies of a "keep copies" task); false = it failed. */
const SAVEQ = new Map();                               // task id → its latest action: actions on the same task wait for each other
const isSaving = id => SAVEQ.has(id);
function saveAction(steps, { more = null, nothing = 'nothing was changed' } = {}){
  for (const s of steps) applyStep(s);                 // on screen at once
  render();
  const ids = steps.map(s => s.id), run = Promise.all(ids.map(id => SAVEQ.get(id))).then(() => runAction(steps, more, nothing));
  const settled = run.catch(() => {}).then(() => { for (const id of ids) if (SAVEQ.get(id) === settled) SAVEQ.delete(id); });
  for (const id of ids) SAVEQ.set(id, settled);
  return run;
}
/* Undo of an action that was saved → true when it's taken back */
async function undoAction(steps){
  const back = steps.filter(s => s.did).map(s => ({ id:s.id, optional:s.optional, back:true, change: t => putBack(t, s.was, s.did) }));
  return (await saveAction(back, { nothing:'nothing was undone' })).ok;
}

function applyStep(s){
  const t = get(s.id); s.task = t; s.loads = t?.loads; s.was = s.did = null;
  if (!t || s.skip?.(t)) return;
  s.was = fieldsOf(t); s.change(t);
  if (!t.isNew && !s.back) t.remind = remindTidy(t.remind, today(), remindRepeats(t));      // what saveTask would tidy, so `did` is what gets saved
  s.did = fieldsOf(t);
}
const stillApplied = s => { const t = get(s.id); return !!t && t === s.task && t.loads === s.loads; };

const TOLD = 'told';                                   // saveTask or storeError has already shown the reason
/* one step → '' when it's saved (or there is nothing to save), else why not */
async function saveStep(s){
  for (let attempt = 0; ; attempt++){
    const t = get(s.id);
    if (!t) return s.optional ? '' : `“${s.title}” was deleted elsewhere`;
    if (!stillApplied(s)){                             // a newer version: does the action still fit it?
      s.reread = true;
      const no = s.stop?.(t); if (no) return no;
      applyStep(s); render();
    }
    if (!s.did || t.isNew) return '';
    try { if (!(await saveTask(t, { conflict:'throw', tidy:!s.back }))) return TOLD; s.saved = true; return ''; }
    catch (e){ if (!(e instanceof ConflictError)) throw e; }
    try { await readNewest(t); if (!s.optional && s.stop) await poll(true); }        // poll: new subtasks count too
    catch (e){ if (!(e instanceof NotFoundError)){ storeError(e, 'change'); return TOLD; }
      await poll(true); if (get(s.id) === t) dropTask(t); }                          // moved to another folder (poll found it there), or deleted
    if (attempt) return `“${s.title}” keeps changing elsewhere`;
  }
}
function dropTask(t){ if (S.editing === t.id && !isDirty()) closeDrawer(true); S.tasks.delete(t.id); healTwin(t.id); }

async function runAction(steps, more, nothing){
  for (const s of steps) s.title = s.task?.title || '';
  busy(1);                                             // the regular check for changes waits until the action is complete
  try {
    let why = '';
    for (const s of steps){ why = await saveStep(s); if (why) break; }
    if (!why && more && !(await more())) why = TOLD;
    if (!why) return { ok:true };
    const stuck = await takeBack(steps);
    if (why === ASK) return { ok:false, ask:true };
    if (stuck.length) toast(`Only partly saved: ${stuck.map(x => `“${x}”`).join(', ')} could not be put back. Please check ${stuck.length > 1 ? 'them' : 'it'}.`, 12000);
    else if (why !== TOLD) toast(`${why}: ${nothing}.`, 7000);
    else if (steps.some(s => s.saved)) toast(`Not everything could be saved, so ${nothing}.`, 7000);
    return { ok:false };
  } finally { busy(-1); render(); for (const s of steps) if (s.reread) showNewest(s.id); }
}
/* the action failed: what wasn't saved goes back in memory, what was saved goes back in its file → the titles that couldn't */
async function takeBack(steps){
  for (const s of steps) if (!s.saved && s.did && stillApplied(s)) asSaved(s);
  const stuck = [];
  for (const s of steps.filter(x => x.saved).reverse()){
    const back = { id:s.id, title:s.title, optional:true, back:true, change: t => putBack(t, s.was, s.did) };
    applyStep(back);
    if (await saveStep(back)){ asSaved(back); stuck.push(s.title); }
  }
  return stuck;
}
function asSaved(s){ const t = get(s.id); if (!t) return;
  if (t.isNew || t.raw == null) Object.assign(t, s.was); else { const { before, diskChanged } = t; takeVersion(t, parseTask(t.file, t.raw, t.version)); Object.assign(t, { before, diskChanged }); } }
/* the open editor after a newer version was read: refilled when it has no unsaved changes, else the banner (Save then asks) */
function showNewest(id){ const t = get(id); if (!t || S.editing !== id) return;
  if (!isDirty()) return fillDrawer(t);
  t.diskChanged = true; $('#d-banner').classList.add('on'); }
