/* ---------------- check-off (Phase 4: R1-12 #3, #8, #14) ---------------- */
const openLinesIn = body => (body || '').split('\n').filter(l => { const m = l.match(CK_RE); return m && m[2] === ' '; }).length;
const tickLines = body => (body || '').replace(/^(\s*[-*+] )\[ \]/gm, '$1[x]');
const openSubsOf = t => descendants(t.id).filter(d => !d.dupOf && STATUSES.includes(d.status) && d.status !== 'done' && d.status !== 'archived');
/* R4-8: the newest version of the task turns out to be different. Done goes on only if it still is what the person saw:
   → '' = go on, a message = someone else got there first, ASK = there are now open subtasks or lines they haven't seen */
function doneStop(t, { ask = false } = {}){
  const { title, status, due, repeat } = t;
  return x => {
    const what = x.status !== status ? (x.status === 'done' ? 'was already done elsewhere' : status === 'done' ? 'was already reopened elsewhere' : `was set to “${x.status}” elsewhere`)
      : status === 'done' ? '' : x.due !== due ? (x.due ? `was moved to ${isYmd(x.due) ? niceDate(x.due) : x.due} elsewhere` : 'lost its due date elsewhere')
      : x.repeat !== repeat ? 'got a different repeat elsewhere' : '';
    return what ? `“${title}” ${what}` : ask && (openLinesIn(x.body) || openSubsOf(x).length) ? ASK : '';
  };
}
/* a subtask's step leaves it alone when it was archived or moved out of the family elsewhere */
const notUnder = id => x => !STATUSES.includes(x.status) || x.status === 'archived' || !descendants(id).includes(x);
/* The one Done, from everywhere in HTA (list, status button, reminder popup). → true when it was done, false when it was
   cancelled, refused or not saved */
async function toggleDone(t){
  const no = m => { toast(m); return false; };
  if (!STATUSES.includes(t.status)) return no('Unrecognized status — fix it in the editor first.');
  if (S.editing && isDirty()) return no('Save or close the open editor first.');
  if (t.status === 'done') return setDone([t], false, { label:`Unchecked “${t.title}”` });
  const rule = remindRepeats(t) ? parseRepeat(t.repeat) : null;   // R3-2: repeating needs a due date; without one, or with an unreadable one (T1-4), it checks off like a normal task
  if (rule && isSaving(t.id)) return no('Still saving this task. Try again in a moment.');      // R4-8: a second tap must not move it two dates
  if (rule && !rule.keep) return recycleTask(t, rule);                      // R2-1 Recycle: no dialog, everything resets
  const openSubs = openSubsOf(t);
  const openLines = openLinesIn(t.body);
  if (rule && rule.keep && !openSubs.length && !openLines) return copyTask(t, rule, { ask:true });
  if (!openSubs.length && !openLines) return setDone([t], true, { label:`Checked “${t.title}”`, ask:true });
  const what = [openSubs.length ? `${openSubs.length} open subtask${openSubs.length>1?'s':''}` : '', openLines ? `${openLines} unchecked checklist item${openLines>1?'s':''} in its notes` : ''].filter(Boolean).join(' and ');
  /* R2-8 Checked off D: "Check all" needs a second, deliberate tap (≥ 300 ms later, within 4 s); the button says what it will tick */
  const plural = (n, w) => `${n} ${w}${n > 1 ? 's' : ''}`;
  const armText = 'Tap again to check all ' + [openSubs.length ? plural(openSubs.length, 'subtask') : '', openLines ? plural(openLines, 'item') : ''].filter(Boolean).join(' and ');
  let armedAt = 0, armTimer = null, busyNow = false;
  return new Promise(resolve => {
  modal(`<h3>Check off “${esc(t.title)}”?</h3><p>It still has ${esc(what)}.</p>
    <div class="btns"><button data-a="cancel">Cancel</button><button data-a="one">Check only this</button><button class="primary" data-a="all">Check all</button></div>`,
    async a => {
      if (a === 'all'){ const b = $('#modal [data-a=all]');
        if (!armedAt){ armedAt = Date.now(); b.textContent = armText; b.classList.add('ck-armed');
          armTimer = setTimeout(() => { armedAt = 0; if (b.isConnected){ b.textContent = 'Check all'; b.classList.remove('ck-armed'); } }, 4000); return; }
        if (Date.now() - armedAt < 300) return;        // a double-tap bounce doesn't count
      }
      clearTimeout(armTimer); busyNow = true; closeModal();
      if (a !== 'all' && a !== 'one') return resolve(false);
      if (rule && rule.keep) return resolve(await copyTask(t, rule, { checkAll: a === 'all' }));   // R2-1 Copy: original handled like a regular task
      if (a === 'all') return resolve(await setDone([t, ...openSubs], true, { lines:[t, ...openSubs], label:`Checked “${t.title}” and everything under it` }));
      resolve(await setDone([t], true, { label:`Checked “${t.title}”` + (openSubs.length && !S.showDone ? ` — its ${openSubs.length} open subtask${openSubs.length>1?'s are':' is'} hidden with it` : '') }));
    });
  S.modalClosed = () => { if (!busyNow) resolve(false); };       // Escape or a tap outside
  });
}
/* Check off or uncheck: the first task is the one that was tapped, the others are under it. ask = nothing open under it was
   shown; if the newest version has something, the usual question comes up */
async function setDone(tasks, done, { lines = [], label = '', ask = false } = {}){
  const [main] = tasks, ticked = new Set(lines.map(x => x.id)), ids = tasks.map(x => x.id);
  const change = x => {
    if (done){ x.status = 'done'; x.completed = x.completed || today(); x.remind = remindDone(x.remind); }   // R3-2: Done removes every reminder
    else { x.status = 'open'; x.completed = ''; }                 // finding 1: unchecking clears completed
    if (ticked.has(x.id)) x.body = tickLines(x.body);
  };
  const steps = tasks.map(x => x === main ? { id:x.id, change, stop:doneStop(x, { ask }) } : { id:x.id, change, optional:true, skip:notUnder(main.id) });
  const r = await saveAction(steps, { nothing: done ? 'nothing was marked done' : 'nothing was changed' });
  syncEditors(ids);
  if (r.ask) return toggleDone(get(main.id));
  if (!r.ok) return false;
  showUndo(label || (done ? 'Checked' : 'Unchecked'), () => undoDone(steps));
  return true;
}
async function undoDone(steps){ for (const s of steps) DONE_MARKS.delete(s.id); const ok = await undoAction(steps); syncEditors(steps.map(s => s.id)); return ok; }
const syncEditors = ids => syncEditorStatus(ids.map(get).filter(Boolean));
/* After a check-off, Recycle, Copy or Undo changed the open task: refill a clean drawer with everything (status, due,
   notes), so a later save can't write the old notes back (T2-1). A drawer edited meanwhile keeps its text; the banner
   offers the saved version. */
function syncEditorStatus(tasks){ const t = tasks.find(x => x.id === S.editing); if (!t || get(S.editing) !== t) return;
  if (!isDirty()){ fillDrawer(t); return; }
  fillStatus(t.status); updateSnapshotField('status', t.status);
  if ((t.body || '') !== S.snapshot.body){ t.diskChanged = true; $('#d-banner').classList.add('on'); } }

