/* ---------------- check-off (Phase 4: R1-12 #3, #8, #14) ---------------- */
const openLinesIn = body => (body || '').split('\n').filter(l => { const m = l.match(CK_RE); return m && m[2] === ' '; }).length;
function snap(t){ return { id:t.id, status:t.status, completed:t.completed, body:t.body, remind:t.remind }; }
/* The one Done, from everywhere in HTA (list, status button, reminder popup). → true when it was done, false when it was
   cancelled, refused or not saved */
async function toggleDone(t){
  const no = m => { toast(m); return false; };
  if (!STATUSES.includes(t.status)) return no('Unrecognized status — fix it in the editor first.');
  if (S.editing && isDirty()) return no('Save or close the open editor first.');
  if (t.status === 'done') return setDone([t], false, { label:`Unchecked “${t.title}”` });
  const rule = remindRepeats(t) ? parseRepeat(t.repeat) : null;   // R3-2: repeating needs a due date; without one, or with an unreadable one (T1-4), it checks off like a normal task
  if (rule && !rule.keep) return recycleTask(t, rule);                      // R2-1 Recycle: no dialog, everything resets
  const openSubs = descendants(t.id).filter(d => !d.dupOf && STATUSES.includes(d.status) && d.status !== 'done' && d.status !== 'archived');
  const openLines = openLinesIn(t.body);
  if (rule && rule.keep && !openSubs.length && !openLines) return copyTask(t, rule);
  if (!openSubs.length && !openLines) return setDone([t], true, { label:`Checked “${t.title}”` });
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
async function setDone(tasks, done, { lines = [], label = '' } = {}){
  const before = tasks.map(snap);
  for (const x of tasks){
    if (done){ x.status = 'done'; x.completed = x.completed || today(); x.remind = remindDone(x.remind); }   // R3-2: Done removes every reminder
    else { x.status = 'open'; x.completed = ''; }                 // finding 1: unchecking clears completed
    if (lines.includes(x)) x.body = (x.body || '').split('\n').map(l => l.replace(/^(\s*[-*+] )\[ \]/, '$1[x]')).join('\n');
  }
  render();
  const ok = await saveMany(tasks.filter(x => !x.isNew));
  if (!ok){ for (const s of before){ const x = get(s.id); if (x && x.status !== s.status && !x.diskChanged) Object.assign(x, s); } render(); return false; }
  render(); syncEditorStatus(tasks);
  showUndo(label || (done ? 'Checked' : 'Unchecked'), async () => {
    const back = before.map(s => { const x = get(s.id); if (x) Object.assign(x, { status:s.status, completed:s.completed, body:s.body, ...(done ? { remind:s.remind } : {}) }); return x; }).filter(Boolean);
    render(); await saveMany(back.filter(x => !x.isNew)); render(); syncEditorStatus(back);
  });
  return true;
}
/* After a check-off, Recycle, Copy or Undo changed the open task: refill a clean drawer with everything (status, due,
   notes), so a later save can't write the old notes back (T2-1). A drawer edited meanwhile keeps its text; the banner
   offers the saved version. */
function syncEditorStatus(tasks){ const t = tasks.find(x => x.id === S.editing); if (!t || get(S.editing) !== t) return;
  if (!isDirty()){ fillDrawer(t); return; }
  fillStatus(t.status); updateSnapshotField('status', t.status);
  if ((t.body || '') !== S.snapshot.body){ t.diskChanged = true; $('#d-banner').classList.add('on'); } }

