/* ---------------- list interactions ---------------- */
$('#rows').addEventListener('keydown', e => {           // T1-11: a focused title opens with Enter or Space (keyboard on the PC)
  if ((e.key === 'Enter' || e.key === ' ') && e.target.matches?.('.ttl[data-act=open]')){ e.preventDefault(); e.target.click(); } });
$('#rows').addEventListener('click', async e => {
  const tg = e.target.closest('[data-tday]'); if (tg){ todayToggle(tg.dataset.tday); return; }
  const lv = e.target.closest('[data-g], [data-fold]');           // R2-29/R2-30: the date, tags and folder controls
  if (lv){ if (Date.now() < noClickUntil) return; const r = lv.closest('.row'), x = r && get(r.dataset.id); if (!x || x.isNew) return;
    return lv.dataset.fold ? folderPopup(x) : lv.dataset.g === 'date' ? datePopup(x, lv.dataset.k) : tagPopup(x); }
  const actEl = e.target.closest('[data-act]'); if (!actEl) return;
  if (actEl.dataset.act === 'addsub-ed') return addSubToEditor(actEl.closest('.addsub'));
  if (actEl.dataset.act === 'strays'){ const r = actEl.closest('.row'), x = r && get(r.dataset.id); if (x) straysDialog(x); return; }
  const act = actEl.dataset.act; const row = actEl.closest('.row'); const t = row && get(row.dataset.id); if (!t) return;
  if (act === 'open') openDrawer(t.id);
  else if (act === 'expand'){ S.expanded.has(t.id) ? S.expanded.delete(t.id) : S.expanded.add(t.id); persistExpanded(); render(); }
  else if (act === 'toggle'){ if (!doneMark(t)) toggleDone(t); }      // R4-12: a second click right after Done does nothing
  else if (act === 'menu') rowMenu(t, actEl);
  else if (act === 'q-dot'){ const h = dateHandle(t, mainDate(t, today()).kind); setDate(t, h.kind, today(), h.which); }
  else if (act === 'q-up') bumpDate(t, 1);
  else if (act === 'q-down') bumpDate(t, -1);
  else if (act === 'twins') twinDialog(t);
});
/* R2-11: the inline add line. Enter saves a subtask (title only) at the end of the parent's subtasks and keeps the line
   ready; Enter on an empty line stops. A failed save puts the text back. */
$('#rows').addEventListener('keydown', async e => {
  const inp = e.target; if (!inp.classList?.contains('addsub-in') || e.key !== 'Enter' || e.isComposing) return;
  e.preventDefault();
  const pid = inp.closest('.addsub')?.dataset.parent, p = get(pid); if (!p || !S.store) return;
  const title = inp.value.trim();
  if (!title){ inp.blur(); return; }
  const t = { file:'', version:null, id:newId(), title, status:'open', prefix:'', list:p.list, collections:[], parent:p.id,
    order: nextOrder(kids(p.id)), due:'', repeat:'', series:'', completed:'', demoted_into:'', body:'', extra:{}, unknown:[], isNew:true };
  S.tasks.set(t.id, t); S.expanded.add(p.id); persistExpanded(); inp.value = ''; render();
  if (!(await saveTask(t))){ S.tasks.delete(t.id); render(); const again = addSubInput(pid); if (again){ again.value = title; again.focus(); } return; }
  render();
});
$('#rows').addEventListener('focusout', e => {
  if (!e.target.classList?.contains('addsub-in')) return;
  const pid = e.target.closest('.addsub')?.dataset.parent;
  setTimeout(() => {                                   // the line under a parent with no subtasks goes away once you leave it
    if (S.addSub !== pid || document.activeElement?.classList?.contains('addsub-in')) return;
    if (addSubInput(pid)?.value.trim()) return;
    S.addSub = null; render();
  }, 150);
});
const addSubInput = pid => document.querySelector(`#rows .addsub[data-parent="${CSS.escape(pid || '')}"] .addsub-in`);
/* ⋯ → Add subtask: expand the parent (and its parents) and put the cursor in its add line; the Today view is flat, so
   there it opens the editor as before */
function addSubtask(p){
  if (S.view !== 'list') return newTask({ parent:p.id });
  for (let x = p; x; x = hasParent(x) ? get(x.parent) : null) S.expanded.add(x.id);
  persistExpanded(); S.addSub = p.id; render();
  const inp = addSubInput(p.id); if (!inp) return newTask({ parent:p.id });
  inp.scrollIntoView({ block:'nearest' }); inp.focus();
}
function addSubToEditor(line){
  const pid = line?.dataset.parent; if (!get(pid)) return;
  const inp = line.querySelector('.addsub-in'), title = inp.value.trim(); inp.value = '';
  newTask({ parent:pid });
  if (title){ $('#f-title').value = title; onDirtyCheck(); }
}
function persistExpanded(){ ls.set('todo.expanded', [...S.expanded]); }
