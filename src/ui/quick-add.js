/* ---------------- quick-add (R1-12 #4; R2-3 list and date chips in the Today view) ----------------
   List chip: remembers the last choice per device. Date chip: Today by default; a change sticks while you stay
   in the Today view and resets when you leave it or restart. */
const QA = { date: null, inToday: false };                     // date: null = today, '' = no date, else YYYY-MM-DD
function qaList(){ const l = ls.get('todo.qaList', ''); return S.lists.includes(l) ? l : ''; }   // R2-5 decision 9: the root by default
function qaDate(){ return QA.date === null ? today() : QA.date; }
function shortDate(d){ if (!d) return 'No date'; if (d === today()) return 'Today'; if (d === addDays(1)) return 'Tmrw';
  return pd(d).toLocaleDateString(undefined, { weekday:'short', day:'numeric' }); }
function qaChips(){
  const on = !!S.store && S.view === 'due';
  if (!on && QA.inToday) QA.date = null;                        // left the Today view → back to the default
  QA.inToday = on;
  $('#qa-list').hidden = $('#qa-date').hidden = !on; if (!on) return;
  $('#qa-list').textContent = fname(qaList()); $('#qa-date').textContent = shortDate(qaDate());
}
$('#qa-list').onclick = () => {
  const cur = qaList();
  modal(`<h3>Add new tasks to</h3>${S.lists.map(l => `<div class="pick ${l===cur?'on':''}"><button class="go" data-a="l:${esc(l)}">${esc(fname(l))}</button></div>`).join('')}
    <div class="btns"><button data-a="cancel">Cancel</button></div>`,
    a => { closeModal(); if (a.startsWith('l:')){ ls.set('todo.qaList', a.slice(2)); qaChips(); } }, { sheet:true });
};
$('#qa-date').onclick = () => {
  const cur = qaDate();
  modal(`<h3>Remind date for new tasks</h3>
    ${[[today(), 'Today'], [addDays(1), 'Tomorrow'], [addDays(7), `In a week (${esc(niceDate(addDays(7)))})`], ['', 'No date']].map(([d, l]) =>
      `<div class="pick ${d===cur?'on':''}"><button class="go" data-a="d:${d}">${l}</button></div>`).join('')}
    <p><input type="date" id="qa-pick" value="${esc(cur)}" style="width:100%"></p>
    <div class="btns"><button data-a="cancel">Cancel</button><button class="btn-green" data-a="set">Set</button></div>`,
    a => { if (a === 'cancel') return closeModal();
      if (a === 'set'){ const d = $('#qa-pick').value; if (!d) return; QA.date = d; }
      else if (a.startsWith('d:')) QA.date = a.slice(2);
      closeModal(); qaChips(); }, { sheet:true });
};
$('#qa').addEventListener('keydown', async e => {
  if (e.key !== 'Enter' || e.isComposing) return;
  const title = $('#qa').value.trim(); if (!title || !S.store || S.firstFill) return;
  e.preventDefault();
  const inToday = S.view === 'due';
  const list = inToday ? qaList() : S.list, on = inToday ? qaDate() : '';       // R3-4: a remind date without a time
  const t = { file:'', version:null, id:newId(), title, status:'open', prefix:'', list, collections:[], parent:'',
    order: nextOrder(all().filter(x => x.list === list && !hasParent(x))), due:'', remind: on ? [on] : [], repeat:'', series:'', completed:'', demoted_into:'', body:'', extra:{}, unknown:[], isNew:true };
  S.tasks.set(t.id, t); $('#qa').value = ''; render();
  const row = document.querySelector(`.row[data-id="${CSS.escape(t.id)}"]`); row?.scrollIntoView({ block:'nearest' });
  if (!(await saveTask(t))){ S.tasks.delete(t.id); $('#qa').value = title; }
  else if (inToday && on !== today())                          // it landed out of sight: say where
    toast(!on ? `Added to ${fname(list)}, no date` : `Added to ${fname(list)} — ${niceDate(on)}, in ${on > today() ? 'Upcoming' : 'Overdue'}`);
  render();
  $('#qa').focus();
});

/* ---------------- new task (from menus) ---------------- */
function newTask({ list, parent } = {}){
  const p = parent ? get(parent) : null;
  const l = p ? p.list : (list != null ? list : S.view === 'list' ? S.list : '');
  const siblings = p ? kids(p.id) : all().filter(x => x.list === l && !hasParent(x));
  const t = { file:'', version:null, id:newId(), title:'', status:'open', prefix:'', list:l, collections:[], parent: p ? p.id : '',
    order: nextOrder(siblings), due:'', completed:'', demoted_into:'', body:'', extra:{}, unknown:[], isNew:true };
  S.tasks.set(t.id, t);
  if (p && !S.expanded.has(p.id)){ S.expanded.add(p.id); persistExpanded(); }
  render(); openDrawer(t.id); setTimeout(() => $('#f-title').focus(), 50);
}

