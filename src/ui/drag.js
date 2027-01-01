/* ---------------- long-press move (Phase 5, R1-12 #13; R2-36 gap preview; R2-38 Today order) ----------------
   Long-press a row (~400 ms; a mouse just presses and drags) → it lifts, and the task itself moves through the list
   with the finger: the other rows slide out of the way, so it always sits where it will land, looking as it will.
   Folder views (Manual): drag right = a subtask of the task above, drag left = out a level; the faded copy indents to
   show the level, and the task's subtasks travel with it (their parent: links don't change). Today view (Manual): only
   the Today section, flat; the order goes into _todo.json ("today", R2-38). Dragging is off in Date and Tags. The list
   auto-scrolls near its edges. Undo afterwards. */
(() => {
  const LONG_MS = 400, SLOP = 16, MOUSE_START = 6, INDENT = 40, EDGE = 56;   // touch: hold still ~0.4 s; mouse: press and drag
  const sc = $('#scroller'), rowsEl = $('#rows'), hint = $('#drag-hint');
  let timer = null, start = null, drag = null, suppressClick = false, raf = null, onLift = null, unfollow = null, mouseRow = null;
  const pt = e => e.touches ? e.touches[0] : e;
  const shown = n => n && n.style.display !== 'none';
  const isRow = n => n && n.classList.contains('row') && shown(n) && !(drag && n === drag.ph);
  const depthOf = n => +n.dataset.depth || 0;
  function told(msg){
    if (!S.dragTold){ S.dragTold = true; toast(msg); setTimeout(() => { S.dragTold = false; }, 1500); }
    suppressClick = true; const clear = () => setTimeout(() => { suppressClick = false; }, 350);
    onLift = clear;
  }
  /* the rows the gap can move between: every shown task row (folder) or the Today section's rows (Today) */
  const cands = () => [...rowsEl.children].filter(n => isRow(n) && (!drag.today || n.dataset.sec === 'tod'));
  function prevRow(n){ for (let p = n.previousElementSibling; p; p = p.previousElementSibling) if (isRow(p)) return (!drag.today || p.dataset.sec === 'tod') ? p : null; return null; }
  function nextRow(n){ for (let p = n.nextElementSibling; p; p = p.nextElementSibling) if (isRow(p)) return (!drag.today || p.dataset.sec === 'tod') ? p : null; return null; }
  /* where an element sits without the slide animation (its transform taken out) */
  function spot(n){ const r = n.getBoundingClientRect(), tf = getComputedStyle(n).transform;
    const ty = tf && tf !== 'none' ? new DOMMatrixReadOnly(tf).m42 * PAGE_ZOOM : 0; return { top: r.top - ty, h: r.height }; }
  /* move something in the list, then slide every row from where it was to where it is now (FLIP) */
  function slide(change){
    const els = [...rowsEl.children].filter(n => shown(n) && n !== drag.ph);
    const before = new Map(els.map(n => [n, n.getBoundingClientRect().top]));
    change();
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    for (const n of els){ n.style.transition = 'none'; n.style.transform = 'none'; }
    const dys = els.map(n => (before.get(n) - n.getBoundingClientRect().top) / PAGE_ZOOM);
    els.forEach((n, i) => { n.style.transform = Math.abs(dys[i]) > 0.5 ? `translateY(${dys[i]}px)` : ''; });
    void rowsEl.offsetHeight;
    els.forEach((n, i) => { if (Math.abs(dys[i]) > 0.5){ n.style.transition = 'transform .14s ease-out'; n.style.transform = ''; } });
  }
  function begin(rowEl, p){
    if (!rowEl.isConnected) rowEl = rowsEl.querySelector(`.row[data-id="${CSS.escape(rowEl.dataset.id)}"]`);       // redrawn since the touch
    if (!rowEl || !get(rowEl.dataset.id)){ suppressClick = true; onLift = () => setTimeout(() => { suppressClick = false; }, 350); return; }   // its task is gone: lifting the finger must not open the one that moved up
    try { lift(rowEl, p); } catch (e){ logNote('gesture: drag failed to start: ' + e.message); abort(); }
  }
  function lift(rowEl, p){
    const t = get(rowEl.dataset.id); if (!t || t.isNew) return;
    const today = S.view === 'due';
    if (today && rowEl.dataset.sec !== 'tod') return;                                  // Upcoming / Overdue don't drag
    const m = sortMode();
    if (m !== 'manual') return told(`Sorted by ${m === 'tags' ? 'tags' : 'date'}: switch to Manual to drag.`);
    if (S.editing && isDirty()){ toast('Save or close the open editor first.'); return; }
    S.moving = true; S.dragging = true; navigator.vibrate?.(25);
    const depth0 = depthOf(rowEl);
    // the task and its subtasks' rows step out; the add-subtask and "hidden by the filter" lines hide while dragging
    const fam = new Set([t.id, ...(today ? [] : descendants(t.id).map(x => x.id))]);
    const hidden = [...rowsEl.children].filter(n => n === rowEl || (n.classList.contains('row') && fam.has(n.dataset.id)) || n.classList.contains('addsub') || n.classList.contains('flt-hid'));
    const ph = rowEl.cloneNode(true); ph.classList.add('drag-ph'); ph.removeAttribute('data-id');
    drag = { t, rowEl, ph, hidden, today, depth0, depth: depth0, x0: p.clientX, y0: p.clientY, moved: false };
    rowsEl.classList.add('dragging');
    slide(() => { rowEl.before(ph); hidden.forEach(n => { n.style.display = 'none'; }); });
    level(0); label();
    hint.classList.add('on');
    autoScroll();
  }
  /* the gap: over the faded copy → stays; over a row's upper half → before it; lower half → after it */
  function regap(y){
    const d = drag, list = cands(); if (!list.length) return;
    const P = spot(d.ph); if (y >= P.top && y < P.top + P.h) return;
    let target = null, after = false;
    if (y < spot(list[0]).top){ target = list[0]; after = false; }
    else { for (const n of list){ const s = spot(n); if (y < s.top + s.h){ target = n; after = y >= s.top + s.h / 2; break; } }
      if (!target){ target = list[list.length - 1]; after = true; } }
    if (after ? nextRowOrPh(target) === d.ph : prevRowOrPh(target) === d.ph) return;   // already there
    d.moved = true;
    slide(() => { if (after) target.after(d.ph); else target.before(d.ph); });
  }
  const prevRowOrPh = n => { for (let p = n.previousElementSibling; p; p = p.previousElementSibling) if (p === drag.ph || isRow(p)) return p; return null; };
  const nextRowOrPh = n => { for (let p = n.nextElementSibling; p; p = p.nextElementSibling) if (p === drag.ph || isRow(p)) return p; return null; };
  /* the level (folder views): from the level of the row below the gap up to one deeper than the row above. Default:
     the row below's level, but never shallower than the task's own level allows next to the row above. Each INDENT
     px dragged right/left = one level deeper/shallower. */
  function level(dx){
    const d = drag; if (d.today) return;
    const A = prevRow(d.ph), B = nextRow(d.ph), dA = A ? depthOf(A) : -1, dB = B ? depthOf(B) : 0;
    const max = dA + 1, min = Math.min(dB, max);
    const base = Math.max(dB, Math.min(d.depth0, Math.max(dA, 0)));
    const steps = Math.sign(dx) * Math.floor(Math.abs(dx) / (INDENT * PAGE_ZOOM));
    const lv = Math.max(min, Math.min(max, base + steps));
    if (lv !== depthOf(d.ph)){
      const tmp = document.createElement('div'); tmp.innerHTML = rowHTML(d.t, lv, { flat:true });
      const nph = tmp.firstElementChild; nph.classList.add('drag-ph'); nph.removeAttribute('data-id');
      d.ph.replaceWith(nph); d.ph = nph; d.moved = d.moved || lv !== d.depth0;
    }
    d.depth = lv;
  }
  /* what a drop here would do (folder views): the new parent and the siblings just above and below */
  function folderPlan(){
    const d = drag, lv = d.depth; let parentRow = null, prev = null, next = null;
    for (let n = prevRow(d.ph); n; n = prevRow(n)){ const dn = depthOf(n); if (dn < lv){ parentRow = n; break; } if (dn === lv && !prev) prev = n; }
    for (let n = nextRow(d.ph); n; n = nextRow(n)){ const dn = depthOf(n); if (dn < lv) break; if (dn === lv){ next = n; break; } }
    if (lv === 0) parentRow = null;
    const parent = parentRow ? get(parentRow.dataset.id) : null;
    return { parent, prev: prev && get(prev.dataset.id), next: next && get(next.dataset.id) };
  }
  function label(){
    const d = drag;
    if (d.today){ hint.textContent = 'Place here in today\'s order'; return; }
    const { parent } = folderPlan();
    const short = s => s.length > 28 ? s.slice(0, 27) + '…' : s;
    hint.textContent = parent ? `Subtask of “${short(parent.title)}” · ← out a level` : prevRow(d.ph) ? 'Place here · → subtask' : 'Place here';
  }
  function move(p){
    if (!drag) return;
    drag.cx = p.clientX; drag.cy = p.clientY;
    const dx = p.clientX - drag.x0;
    regap(p.clientY); level(dx); label();
  }
  function autoScroll(){
    cancelAnimationFrame(raf);
    const step = () => { if (!drag) return;
      const r = sc.getBoundingClientRect(), y = drag.cy ?? drag.y0;
      const before = sc.scrollTop;
      if (y < r.top + EDGE) sc.scrollTop -= 8; else if (y > r.bottom - EDGE) sc.scrollTop += 8;
      if (sc.scrollTop !== before && drag.cy != null){ regap(drag.cy); level(drag.cx - drag.x0); label(); }
      raf = requestAnimationFrame(step); };
    raf = requestAnimationFrame(step);
  }
  async function end(){
    clearTimeout(timer); timer = null; onLift?.(); onLift = null;
    if (!drag) return;
    const d = drag; let act = null;
    try {
      if (d.today){ const A = prevRow(d.ph), B = nextRow(d.ph); act = () => moveToday(d.t, A ? A.dataset.id : null, B ? B.dataset.id : null); }
      else if (d.ph.isConnected){ const plan = folderPlan(); act = () => placeAt(d.t, plan); }
      if (!d.rowEl.isConnected || !get(d.t.id)) act = null;                                // the task or its row went away meanwhile: nothing to place
    } catch (e){ console.warn('drag end', e); act = null; }
    drop();
    suppressClick = true; setTimeout(() => { suppressClick = false; S.moving = false; }, 350);
    try { await act?.(); } finally { if (S.renderLater || !act){ S.renderLater = false; render(); } }
  }
  /* put the screen back as it was (end, or a drag that's given up) */
  function drop(){
    const d = drag; drag = null; cancelAnimationFrame(raf); S.dragging = false; if (!d) return;
    d.ph.remove(); d.hidden.forEach(n => { n.style.display = ''; });
    for (const n of rowsEl.children){ n.style.transform = ''; n.style.transition = ''; }
    rowsEl.classList.remove('dragging'); hint.classList.remove('on');
  }
  function abort(){ cancel(); mouseRow = null; unfollow?.(); unfollow = null; onLift = null; suppressClick = false; const was = !!drag || S.dragging; drop(); if (was){ S.moving = false; S.renderLater = true; } return was; }
  gestureResets.push(() => abort() ? 'drag' : '');
  function cancel(){ clearTimeout(timer); timer = null; }

  // touch
  rowsEl.addEventListener('touchstart', e => {
    if (e.touches.length !== 1) return cancel();
    const row = e.target.closest('.row'); if (!row || e.target.closest('button')) return;
    const p = pt(e); start = { x:p.clientX, y:p.clientY };
    unfollow?.(); unfollow = followTouch(e, touchMove, () => { unfollow = null; end(); });
    timer = setTimeout(() => { timer = null; begin(row, { clientX:start.x, clientY:start.y }); }, LONG_MS);
  }, { passive:true });
  const touchMove = e => {
    const p = pt(e);
    if (timer && start && Math.hypot(p.clientX - start.x, p.clientY - start.y) > SLOP) return cancel();   // it's a scroll
    if (drag){ if (e.cancelable) e.preventDefault(); move(p); }
  };
  rowsEl.addEventListener('touchmove', () => {}, { passive:false });      // (keeps preventDefault possible for the followed element)
  // mouse (PC): press and drag starts at once; a press held still also lifts it
  rowsEl.addEventListener('mousedown', e => {
    if (e.button !== 0) return; const row = e.target.closest('.row'); if (!row || e.target.closest('button')) return;
    start = { x:e.clientX, y:e.clientY }; mouseRow = row;
    timer = setTimeout(() => { timer = null; mouseRow = null; begin(row, { clientX:start.x, clientY:start.y }); }, LONG_MS);
  });
  document.addEventListener('mousemove', e => {
    if (mouseRow && !drag && start && Math.hypot(e.clientX - start.x, e.clientY - start.y) > MOUSE_START){
      const row = mouseRow; mouseRow = null; clearTimeout(timer); timer = null; begin(row, { clientX:start.x, clientY:start.y });
    }
    if (drag){ e.preventDefault(); move(e); }
  });
  document.addEventListener('mouseup', () => { mouseRow = null; end(); });
  rowsEl.addEventListener('contextmenu', e => { if (e.target.closest('.row')) e.preventDefault(); });   // Android long-press menu
  rowsEl.addEventListener('click', e => { if (suppressClick){ e.stopPropagation(); e.preventDefault(); } }, true);
})();

function orderBetween(prev, next){
  const a = prev ? (prev.order ?? 0) : null, b = next ? (next.order ?? 0) : null;
  if (a != null && b != null) return (a + b) / 2;
  if (a != null) return a + 1;
  if (b != null) return b - 1;
  return 1;
}
/* R2-36: put a task (and its family) under `parent` (null = top level) between `prev` and `next` (shown siblings;
   both null = the end of parent's subtasks). Nothing happens when that's where it already is. */
async function placeAt(t, { parent, prev, next }){
  const newParent = parent ? parent.id : '', oldParent = hasParent(t) ? t.parent : '';
  const siblingsOf = pid => (pid ? kids(pid) : all().filter(x => x.list === t.list && !hasParent(x))).filter(x => x.id !== t.id).sort(byOrder);
  const sibs0 = siblingsOf(newParent);
  const order = !prev && !next ? nextOrder(sibs0) : orderBetween(prev, next);
  if (newParent === oldParent){                                                 // same parent: did its place among the siblings change?
    const seq = o => sibs0.concat({ ...t, order:o }).sort(byOrder).map(x => x.id).join();
    if (seq(order) === seq(t.order)) return;
  }
  const label = parent ? (newParent === oldParent ? `Moved “${t.title}”` : `“${t.title}” is now a subtask of “${parent.title}”`)
    : oldParent ? `Moved “${t.title}” out to the top level` : `Moved “${t.title}”`;
  const before = [t, ...descendants(t.id)].map(x => ({ id:x.id, parent:x.parent, order:x.order, list:x.list }));
  const changed = [t];
  t.parent = newParent; t.order = order;
  const newList = parent ? parent.list : t.list;
  if (t.list !== newList){ t.list = newList; for (const d of descendants(t.id)){ d.list = newList; changed.push(d); } }
  const sibs = siblingsOf(newParent).concat(t).sort(byOrder);                   // renumber if fractions got too close
  for (let i = 1; i < sibs.length; i++) if (Math.abs((sibs[i].order ?? 0) - (sibs[i-1].order ?? 0)) < 1e-6){
    sibs.forEach((s, k) => { if (s.order !== k + 1){ s.order = k + 1; if (!changed.includes(s)) changed.push(s); } }); break; }
  if (parent){ S.expanded.add(parent.id); persistExpanded(); }
  render();
  if (parent){ const b = document.querySelector(`.row[data-id="${CSS.escape(parent.id)}"] .badge`); if (b){ b.classList.add('pulse'); setTimeout(() => b.classList.remove('pulse'), 900); } }
  const ok = await saveMany(changed.filter(x => !x.isNew));
  render();
  if (!ok) return;
  showUndo(label, async () => {
    const back = before.map(s => { const x = get(s.id); if (x) Object.assign(x, { parent:s.parent, order:s.order, list:s.list }); return x; }).filter(Boolean);
    render(); await saveMany(back.filter(x => !x.isNew)); render();
  });
}

/* ---- R2-38: Today's own order, kept in _todo.json as "today": { date, order: [ids] } (counted only on that date) ---- */
/* pure: the rank of each id on `day`; a comparator that puts ranked tasks first in that order, the rest after (fallback) */
function dayRank(v, day){ const m = new Map(); if (v && typeof v === 'object' && v.date === day && Array.isArray(v.order)) v.order.forEach((id, i) => { id = String(id); if (!m.has(id)) m.set(id, i); }); return m; }
function dayCmp(rank, fallback){ return (a, b) => { const ra = rank.get(a.id), rb = rank.get(b.id);
  if (ra != null && rb != null) return ra - rb; if (ra != null) return -1; if (rb != null) return 1; return fallback(a, b); }; }
/* pure: `ids` with `id` moved just after `afterId` (or else just before `beforeId`; neither = the top) */
function moveId(ids, id, afterId, beforeId){
  const out = ids.filter(x => x !== id), a = afterId == null ? -1 : out.indexOf(afterId), b = beforeId == null ? -1 : out.indexOf(beforeId);
  out.splice(a >= 0 ? a + 1 : b >= 0 ? b : afterId == null ? 0 : out.length, 0, id); return out; }
const todayCmp = day => dayCmp(dayRank(S.cfgExtra?.today, day), byOrder);
const todayIds = day => all().filter(x => mainDate(x, day).d === day && !x.isNew && !x.dupOf).sort(todayCmp(day)).map(x => x.id);
async function moveToday(t, afterId, beforeId){
  const day = today(), cur = todayIds(day), next = moveId(cur, t.id, afterId, beforeId);
  if (next.join() === cur.join()) return;
  const had = Object.prototype.hasOwnProperty.call(S.cfgExtra || {}, 'today'), prev = S.cfgExtra?.today;
  const apply = () => { S.cfgExtra = { ...S.cfgExtra, today: { date: day, order: moveId(todayIds(day), t.id, afterId, beforeId) } }; };
  apply(); render();
  const ok = await saveConfig(apply);
  render();
  if (!ok) return;
  showUndo(`Moved “${t.title}” in today's order`, async () => {
    if (had) S.cfgExtra = { ...S.cfgExtra, today: prev }; else { const { today: _, ...rest } = S.cfgExtra; S.cfgExtra = rest; }
    render(); await saveConfig(); render();
  });
}

/* sideways scroll: ⇤ button + snap back on list switch, editor close or 3 s idle (R1-12 7a = B + C) */
let snapTimer = null;
function updateSnapBtn(){ $('#snap').hidden = $('#scroller').scrollLeft < 8; }
function snapBack(smooth = true){ const s = $('#scroller'); if (s.scrollLeft > 0) s.scrollTo({ left:0, behavior: smooth ? 'smooth' : 'auto' }); }
$('#scroller').addEventListener('scroll', () => { updateSnapBtn(); clearTimeout(snapTimer); if ($('#scroller').scrollLeft > 0) snapTimer = setTimeout(() => snapBack(), 3000); }, { passive:true });
$('#snap').onclick = () => snapBack();

