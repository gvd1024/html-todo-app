/* ---------------- rendering: the list view (R1-12) ---------------- */
function matches(t){ return !S.q || matchesQ(t, S.q.toLowerCase()) || twinsOf(t).some(x => matchesQ(x, S.q.toLowerCase())); }
function matchesQ(t, q){
  return t.title.toLowerCase().includes(q) || (t.body||'').toLowerCase().includes(q) || t.collections.some(c => c.toLowerCase().includes(q)); }
const statusShown = t => !(t.status === 'archived' && !S.showArchived) && !(t.status === 'done' && !S.showDone);
function visibleSelf(t){ return !(t.dupOf && S.tasks.has(t.dupOf)) && (statusShown(t) || twinsOf(t).some(statusShown)); }   // R3-4: two copies share one row, shown when either would be
function visible(t){ if (!visibleSelf(t)) return false; return matches(t) || descendants(t.id).some(d => visibleSelf(d) && matches(d)); }
function subtasksOf(t){ return kids(t.id).filter(k => k.status !== 'archived' && !k.dupOf); }

function prefixHTML(t){
  const p = prefixOf(t);
  if (p === 'bullet') return '<span class="bullet">•</span>';
  if (p === 'none') return '';
  const unk = !STATUSES.includes(t.status);
  if (unk) return `<button class="ck unknown" disabled title="Unrecognized status “${esc(t.status)}” — fix it in the editor"><span class="box"></span></button>`;
  if (doneMark(t)?.main) return '<button class="ck ck-rolled" data-act="toggle" aria-label="Done. It repeats on the new date"><span class="box">✓</span></button>';
  const done = t.status === 'done';
  return `<button class="ck ${done?'done':''}" data-act="toggle" aria-label="${done?'Mark not done':'Mark done'}"><span class="box">${done?'✓':''}</span>${t.status==='active'?'<span class="dot"></span>':''}</button>`;
}
/* R2-26 … R2-28: the view's sort (Manual / By tags, per view, this device), the filter (tags + folders, this device)
   and the Details line. rowShown = visible() plus the filter: a parent shows when it or any subtask matches. */
const UNTAGGED = '(untagged)';
const sortKey = () => S.view === 'due' ? 'todo.sort|today' : 'todo.sort|folder:' + (S.list || '');
function sortMode(){ const v = ls.get(sortKey(), S.view === 'due' ? 'tags' : 'manual');   // R2-37: Date only in folder views
  return v === 'tags' ? 'tags' : v === 'date' && S.view !== 'due' ? 'date' : 'manual'; }
const byTags = (a, b) => tagCmpL(a.collections, b.collections) || byOrder(a, b);
/* R2-37 / R3-4: by the main date, earliest first (overdue, today, later), then a due that isn't a real date, then no date;
   same date = manual order */
const dateRank = t => listDate(t, today()) ? 0 : t.due ? 1 : 2;
const byDate = (a, b) => dateRank(a) - dateRank(b) || listDate(a, today()).localeCompare(listDate(b, today())) || byOrder(a, b);
function viewCmp(){ const m = sortMode(); return m === 'tags' ? byTags : m === 'date' ? byDate : byOrder; }
function fltLoad(){ const f = ls.get('todo.filter', null) || {}; return { tags: Array.isArray(f.tags) ? f.tags.map(String) : [], folders: Array.isArray(f.folders) ? f.folders.map(String) : [] }; }
function fltSave(){ ls.set('todo.filter', S.flt); }
const fltFolderOn = () => S.view === 'due' && S.flt.folders.length > 0;
const fltOn = () => S.flt.tags.length > 0 || fltFolderOn();
function fltSelf(t){
  const tg = S.flt.tags;
  if (tg.length && !((t.collections || []).some(g => tg.includes(g.toLowerCase())) || (tg.includes(UNTAGGED) && !(t.collections || []).length))) return false;
  return !fltFolderOn() || S.flt.folders.includes(t.list);
}
const rowOk = t => visibleSelf(t) && matches(t) && fltSelf(t);
function rowShown(t){ if (!visibleSelf(t)) return false; return rowOk(t) || descendants(t.id).some(rowOk); }
/* the date column (R2-29): M/D, with the year when it's another year */
function dueShort(d){ if (!isYmd(d)) return ''; const [y, m, dd] = d.split('-').map(Number); return m + '/' + dd + (y !== new Date().getFullYear() ? '/' + String(y).slice(2) : ''); }
function dateCls(t, d){ if (t.status === 'done' || t.status === 'archived') return 'due-done'; const n = today(); return d > n ? 'due-later' : d === n ? 'due-today' : 'due-over'; }
const CAL_SVG = '<svg viewBox="0 0 16 16" aria-hidden="true"><rect x="2" y="3.5" width="12" height="10.5" rx="2"/><path d="M2 7h12M5.5 2v3M10.5 2v3"/></svg>';
const BELL_SVG = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 2.2a4 4 0 0 0-4 4v2.6L2.8 11.4h10.4L12 8.8V6.2a4 4 0 0 0-4-4zM6.6 13.6a1.6 1.6 0 0 0 2.8 0"/></svg>';
/* R3-4: the dates on a row: the main date; on the PC both, when there are two. 🔔 = remind, 📅 = due, a red ! = due today */
function rowDates(t, how){
  const day = today(), m = mainDate(t, day), r = remindCount(t.remind, day), out = [];
  const btn = (kind, d) => {
    const lbl = kind === 'remind' ? 'Remind ' + remindOn(t.remind, d).map(remindWords).join('; ') : 'Due ' + niceDate(d), now = kind === 'due' && d === day && dateCls(t, d) === 'due-today';
    return `<button class="row-date ${dateCls(t, d)}" data-g="date" data-k="${kind}" title="${esc(lbl + (now ? ' (today)' : ''))}. ${how}" aria-label="${esc(lbl)}">${now ? '<span class="row-duenow" aria-hidden="true">!</span>' : ''}${kind === 'due' ? CAL_SVG : BELL_SVG}<span class="row-md">${dueShort(d)}</span></button>`; };
  if (!IS_PHONE && r && isYmd(t.due)) out.push(btn('remind', r), btn('due', t.due));
  else if (m.d) out.push(btn(m.kind, m.d));
  if (t.due && !isYmd(t.due) && (!IS_PHONE || !m.d)) out.push(`<button class="row-date due-bad" data-g="date" data-k="due" title="Due “${esc(t.due)}” (not a real date). ${how}" aria-label="Due “${esc(t.due)}” (not a real date)">⚠</button>`);
  return out.join('') || `<button class="row-date due-nodue" data-g="date" data-k="remind" title="No date. ${how}" aria-label="No date">${BELL_SVG}</button>`;
}
function rowHTML(t, depth, opts = {}){
  const subs = subtasksOf(t); const doneN = subs.filter(k => k.status === 'done').length; const open = subs.length - doneN;
  const strays = opts.flat ? 0 : strayCount(t);
  const par = depth && !opts.flat && hasParent(t) ? get(t.parent) : null, away = par && par.list !== t.list ? t.list : null;   // R2-5: this subtask's file is in another folder
  const kidsShown = opts.flat ? [] : subs.filter(rowShown).sort(opts.cmp || byOrder);
  const forced = !opts.flat && fltOn() && !rowOk(t) && kidsShown.length > 0;              // R2-27: shown for a matching subtask → open it
  const expanded = (S.expanded.has(t.id) || forced) && !opts.flat;
  const warn = t.unknown?.length || t.readonly, twins = twinsOf(t);
  const warnTip = t.readonly ? 'Unreadable frontmatter' : 'Unrecognized frontmatter: ' + (t.unknown || []).join(', ');
  const inToday = !!opts.arrows, tags = t.collections || [];
  const l2 = S.details;                                                                     // R2-28 (+2026-12-21): every row, "＋ tag" when untagged
  const cls = ['row', depth ? 'sub' : '', t.status === 'done' ? 'done' : '', t.isNew ? 'new-unsaved' : '', l2 ? 'has-l2' : '', doneMark(t) ? 'row-rolled' : ''].join(' ');
  const how = IS_PHONE ? 'Tap: choices · hold, then slide up/down' : 'Click: choices · drag up/down';
  const l2html = !l2 ? '' : `<div class="row-l2" data-act="open"><button class="row-tags" data-g="tags" title="Tags. ${how}: the number" aria-label="Tags: ${esc(tags.join(', ') || 'none')}">${tags.map(g => `<span class="row-pill">${esc(g)}</span>`).join('') || '<span class="row-addtag">＋ tag</span>'}</button></div>`;
  const md = mainDate(t, today()).d;
  const arrows = !IS_PHONE && md ? `<span class="row-arr"><button class="qbtn qarrow" data-act="q-up" title="A day later" aria-label="A day later">↑</button><button class="qbtn qarrow qdot${md === today() ? ' qhide' : ''}" data-act="q-dot" title="Today" aria-label="Today"${md === today() ? ' tabindex="-1" aria-hidden="true"' : ''}>●</button><button class="qbtn qarrow" data-act="q-down" title="A day earlier" aria-label="A day earlier">↓</button></span>` : '';
  const date = rowDates(t, how);
  const folder = l2 && inToday ? `<div class="act-l2"><button class="row-folder" data-fold="1" title="Folder “${esc(fname(t.list))}”: open it or move the task">${esc(fname(t.list))}</button></div>` : '';
  let html = `<div class="${cls}" data-id="${esc(t.id)}" data-depth="${depth}"${opts.sec ? ` data-sec="${opts.sec}"` : ''}${opts.band ? ` style="--rowbg:${opts.band}"` : ''}>
    ${depth ? `<div class="ind" style="width:calc(${depth*22}px*var(--z))"></div>` : ''}<div class="pfx"${depth ? ` style="left:calc(${depth*22}px*var(--z))"` : ''}>${prefixHTML(t)}</div>
    <div class="row-mid"><div class="ttl" data-act="open" tabindex="0" role="button" style="padding-left:4px">${esc(t.title)}${t.repeat && parseRepeat(t.repeat) ? `<span class="rep-ico" title="Repeats: ${esc(t.repeat)}">↻</span>` : ''}${twins.length ? `<button class="row-dup" data-act="twins" title="${twins.length + 1} files have this task's id, often a conflict copy. ${IS_PHONE ? 'Tap' : 'Click'} to compare them and keep one">⚠ ${twins.length + 1} copies</button>` : ''}${warn ? `<span class="wflag" title="${esc(warnTip)}">⚠</span>` : ''}${away != null ? `<span class="stray-chip" title="This subtask's file is in “${esc(fname(away))}”, not in its parent's folder — ⚠ on the parent moves it">⚠ in ${esc(fname(away))}</span>` : ''}</div>${l2html}</div>
    <div class="act"><div class="act-l1">${subs.length && !opts.flat ? `<button class="badge ${open?'open':''}" data-act="expand" title="${doneN} of ${subs.length} subtasks done — tap to ${expanded?'collapse':'expand'}">${doneN}/${subs.length}</button>` : ''}${strays ? `<button class="stray-btn" data-act="strays" title="${strays} subtask${strays > 1 ? 's are' : ' is'} in another folder — tap to move ${strays > 1 ? 'them' : 'it'} here">⚠ ${strays}</button>` : ''}${arrows}${date}</div>${folder}<button class="row-more" data-act="menu" title="More" aria-label="More">⋮</button></div>
  </div>`;
  if (expanded){
    for (const c of kidsShown) html += rowHTML(c, depth + 1, opts);
    const hid = fltOn() ? subs.filter(k => visible(k) && !rowShown(k)).length : 0;
    if (hid) html += `<div class="flt-hid" style="padding-left:calc(${(depth + 1) * 22 + 12}px*var(--z))">+${hid} subtask${hid > 1 ? 's' : ''} hidden by the filter</div>`;
  }
  if (!opts.flat && S.view === 'list' && ((expanded && subs.length && S.details) || S.addSub === t.id)) html += addSubHTML(t, depth + 1);   // Details off hides it (2026-12-22)
  return html;
}
/* R2-5 decision 6: a family must share one folder. Subtasks moved elsewhere outside the app (e.g. the parent dragged in
   Explorer without them) are shown under the parent with ⚠; one tap moves them (and their own subtasks) here. */
function strayCount(t){ return descendants(t.id).filter(d => d.list !== t.list && d.status !== 'archived').length; }
function straysDialog(t){
  const st = descendants(t.id).filter(d => d.list !== t.list);
  const from = [...new Set(st.map(d => fname(d.list)))].join(', ');
  modal(`<h3>Subtasks in another folder</h3><p>${st.length} subtask${st.length > 1 ? 's' : ''} of <b>${esc(t.title)}</b> ${st.length > 1 ? 'are' : 'is'} in <b>${esc(from)}</b>, not in <b>${esc(fname(t.list))}</b> — a task and its subtasks share one folder.</p>
    <ul class="dl-subs">${st.slice(0, 10).map(d => `<li>${esc(d.title)}</li>`).join('')}${st.length > 10 ? `<li class="dl-more">and ${st.length - 10} more</li>` : ''}</ul>
    <div class="btns"><button data-a="cancel">Not now</button><button class="primary" data-a="ok">Move ${st.length > 1 ? 'them' : 'it'} to ${esc(fname(t.list))}</button></div>`,
    async a => { closeModal(); if (a !== 'ok') return; st.forEach(d => d.list = t.list); await saveMany(st.filter(d => !d.isNew)); syncLists(); render(); toast(`Moved ${st.length} to ${fname(t.list)}`); });
}
/* R2-11: "+ Add subtask…" — type, Enter, type, Enter; ⤢ continues in the full editor */
function addSubHTML(t, depth){
  return `<div class="addsub" data-parent="${esc(t.id)}"><div class="ind" style="width:calc(${depth*22}px*var(--z))"></div><span class="addsub-plus">+</span>
    <input class="addsub-in" type="text" placeholder="Add subtask…" enterkeyhint="next" autocomplete="off" aria-label="Add a subtask to ${esc(t.title)}">
    <button class="addsub-ed" data-act="addsub-ed" title="Continue in the editor (date, notes)" aria-label="Continue in the editor">⤢</button></div>`;
}
function render(){
  if (S.gesture?.held || S.dragging){ S.renderLater = true; return; }     // R2-29 / R2-36: never redraw the rows under a finger that's sliding or dragging
  S.renderDay = today(); S.twins = twinIndex();
  syncListsQuiet();
  $('#list-label').textContent = S.view === 'due' ? 'Today' : fname(S.list);
  $('#ver').textContent = BUILD;                     // R2-10: the build in the header; the version is in Settings
  fitListName();
  $('#qa').placeholder = !S.store ? 'Open a folder first' : S.view === 'due' ? 'Add a task…' : `Add a task to ${fname(S.list)}…`;
  qaChips();
  $('#qa').disabled = !S.store || !!S.firstFill || !!S.tooNew;
  setStat();
  const sb = $('#srch-bar'); sb.hidden = !(S.store && S.q); $('#srch-text').textContent = S.q ? `Filtering: “${S.q}”` : '';   // R2-8 Hidden C
  const od = S.store && !S.firstFill ? overdueCount() : 0, oh = $('#od-head');                                             // R2-8 Hidden D
  oh.hidden = !od; oh.textContent = od ? String(od) : ''; oh.title = od ? `${od} overdue — open Today` : '';
  const rows = $('#rows');
  $('#lv-bar').hidden = !S.store || !!S.firstFill;
  if (!S.store){ $('#flt-bar').hidden = true; return; }
  if (S.firstFill){ const f = S.firstFill; $('#flt-bar').hidden = true;
    rows.innerHTML = `<div class="empty-hint" id="first-fill">Downloading your tasks to this device…${f.total ? ` ${f.n} / ${f.total}` : ''}</div>`; return; }
  if (S.lists.length && S.flt.folders.some(f => !S.lists.includes(f))){ S.flt.folders = S.flt.folders.filter(f => S.lists.includes(f)); fltSave(); }   // a folder renamed or deleted
  if (S.view === 'due') return renderToday(rows);
  const cmp = viewCmp(), scope = all().filter(t => t.list === S.list);
  const top = scope.filter(t => !hasParent(t)).sort(cmp).filter(rowShown);
  lvBar(fltOn() ? scope.filter(t => visible(t) && !rowShown(t)).length : 0);
  const ae = document.activeElement, keep = ae?.classList?.contains('addsub-in') ? { parent: ae.closest('.addsub')?.dataset.parent, value: ae.value, at: ae.selectionStart } : null;
  rows.innerHTML = top.map(t => rowHTML(t, 0, { cmp })).join('') || (fltOn() && scope.some(visible) ? '<div class="empty-hint">No tasks match the filter.</div>' :
    `<div class="empty-hint">No ${S.showDone ? '' : 'open '}tasks in “${esc(fname(S.list))}”. Add one below.</div>`);
  if (keep){ const inp = rows.querySelector(`.addsub[data-parent="${CSS.escape(keep.parent || '')}"] .addsub-in`);     // R2-11: a redraw keeps the typing line
    if (inp){ inp.value = keep.value; inp.focus({ preventScroll:true }); try { inp.setSelectionRange(keep.at, keep.at); } catch {} } }
  updateSnapBtn();
}
/* R1-4 follow-up: the list name uses the biggest size that fits (from the text-size setting down to 18 px) */
function fitListName(){
  const el = $('#list-name'); const max = 22 * (parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--z')) || 1);
  let size = max; el.style.fontSize = size + 'px';
  while (el.scrollWidth > el.clientWidth + 1 && size > 18){ size -= 1; el.style.fontSize = size + 'px'; }
}
window.addEventListener('resize', () => fitListName());
function syncListsQuiet(){ if (S.list && S.lists.length && !S.lists.includes(S.list)) S.list = ''; }   // (not before anything has loaded)
/* R2-2 Today view: time runs upward. Upcoming (collapsed; furthest first, "+ N later" on top) · Today (always open) ·
   Overdue (collapsed; most recent first). Collapse state lasts for this app session only. */
const TODAY_OPEN = { up:false, over:false, later:false };
/* R2-8 Hidden D: open tasks (not done, not archived) whose main date (R3-4) is before today — the Today view's Overdue,
   whatever Show done or the search say */
function overdueCount(){ const now = today(); return all().filter(t => !t.dupOf && mainDate(t, now).d && mainDate(t, now).d < now && t.status !== 'done' && t.status !== 'archived' && !t.isNew).length; }
const odBadge = n => n ? ` <span class="od-badge" title="${n} overdue">${n}</span>` : '';
function renderToday(rows){
  const now = today(), wk = addDays(7);
  const dOf = new Map(all().map(t => [t, listDate(t, now)])), D = t => dOf.get(t);       // R3-4: every task with a remind or due date, once, under its main date
  const all0 = all().filter(t => D(t) && visibleSelf(t) && matches(t));
  const pool = all0.filter(fltSelf), cmp = viewCmp();                               // R2-27 filter; R2-26 order inside each day
  lvBar(all0.length - pool.length);
  const desc = (a, b) => D(b).localeCompare(D(a)) || cmp(a, b);
  const soon = pool.filter(t => D(t) > now && D(t) <= wk).sort(desc), later = pool.filter(t => D(t) > wk).sort(desc);
  const tod = pool.filter(t => D(t) === now).sort(sortMode() === 'manual' ? todayCmp(now) : cmp), over = pool.filter(t => D(t) < now).sort(desc);
  /* R2-29: day backgrounds — today faint green; other days alternate per date, so one day's tasks share a background */
  let bandN = 0, bandDay = null;
  const band = d => { if (d === now) return 'var(--band-today)'; if (d !== bandDay){ bandDay = d; bandN++; } return bandN % 2 ? 'var(--band-a)' : 'var(--band-b)'; };
  const rowsOf = (list, sec) => list.map(t => rowHTML(t, 0, { flat:true, arrows:true, band: band(D(t)), sec })).join('');
  const head = (key, name, n, extra = '') => `<div class="group-head tday-group"><button class="tday-head" data-tday="${key}" aria-expanded="${TODAY_OPEN[key]}">${TODAY_OPEN[key] ? '▾' : '▸'} ${name} · ${n}${extra}</button></div>`;
  let html = head('up', 'Upcoming', soon.length + later.length);
  if (TODAY_OPEN.up){
    if (later.length) html += TODAY_OPEN.later ? rowsOf(later)
      : `<button class="tday-later" data-tday="later">+ ${later.length} later (after ${esc(niceDate(wk))})</button>`;
    html += rowsOf(soon);
  }
  html += `<div class="group-head tday-group" id="tday-today"><span class="tday-head tday-fixed">Today · ${tod.length}</span></div>`;
  html += rowsOf(tod, 'tod') || `<div class="empty-hint">${fltOn() && all0.some(t => D(t) === now) ? 'Nothing for today matches the filter.' : 'Nothing for today.'}</div>`;
  html += head('over', 'Overdue', over.length, odBadge(overdueCount()));          // stays collapsed (R2-8 Hidden D)
  if (TODAY_OPEN.over) html += rowsOf(over);
  rows.innerHTML = html;
  updateSnapBtn();
}
/* expanding/collapsing keeps the Today header where it was on screen */
function todayToggle(key){
  const sc = $('#scroller'), y0 = $('#tday-today')?.getBoundingClientRect().top;
  if (key === 'later') TODAY_OPEN.later = true; else TODAY_OPEN[key] = !TODAY_OPEN[key];
  render();
  const y1 = $('#tday-today')?.getBoundingClientRect().top;
  if (y0 != null && y1 != null) sc.scrollTop += (y1 - y0) / PAGE_ZOOM;
}
/* quick reschedule (Today view ↑ ↓ ●, ⋯ → Change due date…): only due: changes; a recurring task moves just this occurrence.
   R2-13: an empty date clears it ("No date"). */
/* every change of a due date goes through this: its relative reminders follow (R3-1) */
function applyDue(t, due, from = t.remind){ if (due !== t.due || from !== t.remind) t.remind = remindDue(from, due); t.due = due; }
/* A date changes from the list (popup, swipe, drag, arrows): one write of the due: and remind: lines, then Undo, which names
   the date it moved (R3-4: the row may switch from 🔔 to 📅). kind = 'due' | 'remind'; `which` = the reminders that move
   (none = add a remind date); to = '' removes it. `old` = the dates before (the arrows' quick taps). */
const mdText = d => pd(d).toLocaleDateString('en-US', { month:'short', day:'numeric', ...(d.slice(0, 4) === today().slice(0, 4) ? {} : { year:'numeric' }) });
function datesTo(t, kind, to, which, old){
  if (kind === 'due'){ applyDue(t, to, old.remind); return; }
  t.remind = !to ? old.remind.filter(e => !which.includes(e)) : which.length ? remindMoveDate(old.remind, which, to) : [...new Set([...old.remind, to])];
}
async function setDate(t, kind, to, which = []){
  const old = { due:t.due, remind:[...(t.remind || [])] }, want = { ...t }, sync = () => syncEditorDue(get(t.id) || t);
  datesTo(want, kind, to, which, old);
  if (want.due === old.due && JSON.stringify(want.remind) === JSON.stringify(old.remind)){ render(); return sync(); }
  const steps = [{ id:t.id, change: x => { if (kind === 'due') applyDue(x, to); else x.remind = remindMerge(x.remind, old.remind, want.remind); } }];
  const saving = saveAction(steps); sync();                   // R2-29: only the due: and remind: lines change
  const { ok } = await saving; sync();
  if (!ok) return;
  const what = kind === 'due' ? 'Due date' : 'Remind date';
  showUndo((to ? `${what} → ${mdText(to)}` : `${what} removed`) + ` · “${t.title}”`, async () => { const back = await undoAction(steps); sync(); return back; });
}
const setDue = (t, due) => setDate(t, 'due', due);
/* what a swipe, drag or arrow on the shown date moves: the due date, or every reminder on the shown remind date */
function dateHandle(t, kind){
  if (kind === 'due') return { kind, d: isYmd(t.due) ? t.due : '', which:[] };
  const d = remindCount(t.remind, today()); return { kind:'remind', d, which: remindOn(t.remind, d) };
}
/* R2-14: ↑ / ↓ move the main date a day later / earlier. Quick taps add up and are saved once, after a short pause;
   Undo goes back to the date before the first tap. */
const BUMPS = new Map();
function ymdAdd(d, n){ const [y, m, dd] = d.split('-').map(Number); const x = new Date(y, m - 1, dd + n);
  return x.getFullYear() + '-' + String(x.getMonth() + 1).padStart(2, '0') + '-' + String(x.getDate()).padStart(2, '0'); }
function bumpDate(t, n){
  let b = BUMPS.get(t.id);
  if (!b){ const m = mainDate(t, today()); if (!m.d) return; b = { ...dateHandle(t, m.kind), n:0, old:{ due:t.due, remind:t.remind || [] } }; BUMPS.set(t.id, b); }
  b.n += n; datesTo(t, b.kind, ymdAdd(b.d, b.n), b.which, b.old); render(); syncEditorDue(t);
  clearTimeout(b.timer);
  b.timer = setTimeout(() => { BUMPS.delete(t.id); t.due = b.old.due; t.remind = b.old.remind; if (b.n) setDate(t, b.kind, ymdAdd(b.d, b.n), b.which); else { render(); syncEditorDue(t); } }, 700);
}
