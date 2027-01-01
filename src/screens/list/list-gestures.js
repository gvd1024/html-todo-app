/* ---- R2-29 / R2-30: hold and slide (phone) or drag (PC) on the date or the tags ----
   Phone: hold ~450 ms (it flashes and buzzes), then slide: one step per 26 px, up = later date / smaller number (higher
   in the day), a short buzz per step; let go to save, back at the start = no change. The list doesn't scroll while
   holding. PC (a mouse): press and drag up/down, starting after a 6 px dead zone; a plain click opens the popup.
   After a slide, the click that follows the lift-off is swallowed. */
/* R3-11: a gesture must always end. A touch belongs to the element it started on: when that row is redrawn or removed, its
   touchmove/touchend no longer reach the list or the document, only the old element. So the element itself is followed
   (followTouch). And whatever is still going on when a new press starts, or when the app goes to the background or comes
   back, is stuck: gestureReset ends it, changes nothing, and writes a line to the Diagnostics log. */
function followTouch(e, move, end){
  const n = e.target, off = () => { n.removeEventListener('touchmove', move); n.removeEventListener('touchend', up); n.removeEventListener('touchcancel', up); };
  const up = ev => { off(); end(ev); };
  n.addEventListener('touchmove', move, { passive:false }); n.addEventListener('touchend', up); n.addEventListener('touchcancel', up);
  return off;
}
const gestureResets = [];                       // each: () => what was stuck ('' = nothing)
function gestureReset(why){
  const stuck = gestureResets.map(f => { try { return f(); } catch (e){ console.warn('gesture reset', e); return 'error'; } }).filter(Boolean);
  if (S.dragging || S.gesture){ stuck.push('leftover flag'); S.dragging = false; S.moving = false; S.gesture = null; }
  if (!stuck.length) return;
  logNote(`gesture reset (${why}): ${stuck.join(', ')}`);
  if (S.renderLater){ S.renderLater = false; render(); }
}
document.addEventListener('pointerdown', e => { if (e.isPrimary) gestureReset('new press'); }, true);
document.addEventListener('visibilitychange', () => gestureReset(document.visibilityState === 'visible' ? 'app back' : 'app left'));
window.addEventListener('pagehide', () => gestureReset('app left'));
window.addEventListener('blur', () => gestureReset('window left'));
const HOLD_MS = 450, STEP = 26, DEAD = 6, G_SLOP = 10;
let noClickUntil = 0;
/* the tasks a row is sorted with: the same due date (Today view), or the same folder and parent (a folder view) */
function peersOf(t){
  if (S.view === 'due') { const d = mainDate(t, today()).d; return all().filter(x => !x.isNew && mainDate(x, today()).d === d && visibleSelf(x)); }
  const p = hasParent(t) ? t.parent : '';
  return all().filter(x => !x.isNew && x.list === t.list && (hasParent(x) ? x.parent : '') === p && visibleSelf(x));
}
/* the number a slide of `steps` lands on (up = positive = smaller). A task without a number gets `base` (the next after
   its peers' highest) on the first step either way, then counts on from there (Geoff 2026-12-22: below a 1, one step = 2). */
function numAt(g){ if (g.num != null || !g.steps) return Math.max(1, g.base - g.steps);
  return Math.max(1, g.steps < 0 ? g.base - g.steps - 1 : g.base - g.steps + 1); }
function numStart(t){ const i = (t.collections || []).findIndex(isNumTag); if (i >= 0) return { num: +t.collections[i], base: +t.collections[i] };
  const nums = peersOf(t).filter(x => x.id !== t.id).flatMap(x => (x.collections || []).filter(isNumTag).map(Number));
  return { num: null, base: (nums.length ? Math.max(...nums) : 0) + 1 }; }
function withNum(tags, n){ const out = [...(tags || [])], i = out.findIndex(isNumTag); if (i >= 0) out[i] = String(n); else out.unshift(String(n)); return out; }
function rankInfo(t, n){
  const mine = withNum(t.collections, n);
  const list = peersOf(t).filter(x => x.id !== t.id).map(x => ({ x, tags: x.collections })).concat({ x: t, tags: mine })
    .sort((a, b) => tagCmpL(a.tags, b.tags) || byOrder(a.x, b.x));
  const i = list.findIndex(o => o.x === t);
  return i <= 0 ? (S.view === 'due' ? 'top of the day' : 'at the top') : 'below “' + list[i - 1].x.title + '”';
}
async function setNumTag(t, n){ return setTags(t, withNum(t.collections, n), `number ${n}`); }
(() => {
  const rowsEl = $('#rows'), bub = $('#lv-bubble');
  let G = null;
  const refind = () => rowsEl.querySelector(`.row[data-id="${CSS.escape(G.id)}"] [data-g="${G.kind}"]${G.dk ? `[data-k="${G.dk}"]` : ''}`);
  function bubble(){
    const t = get(G.id); if (!t) return;
    const Z = PAGE_ZOOM, r = G.b.getBoundingClientRect();
    if (G.kind === 'date'){
      const to = ymdAdd(G.base, G.steps), s = G.steps;
      bub.innerHTML = `${G.dk === 'due' ? 'Due' : 'Remind'} ${esc(niceDate(to))}<small>${s ? (s > 0 ? '+' : '−') + Math.abs(s) + ' day' + (Math.abs(s) === 1 ? '' : 's') : 'up: later · down: earlier'}</small>`;
      bub.classList.remove('lv-bubble-r'); bub.style.left = (r.left / Z - 8) + 'px'; bub.style.top = ((r.top + r.height / 2) / Z) + 'px';
    } else {
      const n = numAt(G);
      bub.innerHTML = (G.steps || G.num != null ? `Number ${n}` : 'Number') + `<small>${G.steps ? esc(rankInfo(t, n)) : 'up: higher in the day · down: lower'}</small>`;
      bub.classList.add('lv-bubble-r'); bub.style.left = Math.max(8, Math.min(r.left / Z, innerWidth / Z - 260)) + 'px'; bub.style.top = (r.top / Z - 26) + 'px';
    }
    bub.hidden = false;
  }
  function startHold(){
    if (!G.b.isConnected){ const b = refind(); if (!b){ G = null; return; } G.b = b; }
    G.held = true; S.gesture = G; G.b.classList.add('row-hold'); navigator.vibrate?.(30); bubble();
  }
  rowsEl.addEventListener('pointerdown', e => {
    const b = e.target.closest('[data-g]'); if (!b || (e.pointerType === 'mouse' && e.button !== 0)) return;
    const row = b.closest('.row'), t = row && get(row.dataset.id); if (!t || t.isNew) return;
    if (G) end(null, false);
    G = { b, kind: b.dataset.g, id: t.id, y0: e.clientY, x0: e.clientX, held: false, steps: 0, pid: e.pointerId, mouse: e.pointerType === 'mouse' };
    if (G.kind === 'date'){ G.dk = b.dataset.k; G.h = dateHandle(t, G.dk); G.base = G.h.d || today(); }
    else Object.assign(G, numStart(t));
    if (G.mouse){ try { b.setPointerCapture(e.pointerId); } catch {} }
    else G.timer = setTimeout(() => { if (G && !G.cancelled && !G.held) startHold(); }, HOLD_MS);
  });
  document.addEventListener('pointermove', e => {
    if (!G || e.pointerId !== G.pid) return;
    const dy = e.clientY - G.y0, dx = e.clientX - G.x0;
    if (!G.held){
      if (G.mouse){ if (Math.abs(dy) > DEAD){ G.y0 = e.clientY - Math.sign(dy) * DEAD; startHold(); } return; }   // PC: a drag starts at once
      if (Math.abs(dy) > G_SLOP || Math.abs(dx) > G_SLOP){ clearTimeout(G.timer); G.cancelled = true; }          // phone: moved before the hold = a scroll
      return;
    }
    if (e.cancelable) e.preventDefault();
    const steps = Math.trunc((G.y0 - e.clientY) / STEP);
    if (steps !== G.steps){ G.steps = steps; navigator.vibrate?.(8); bubble(); }
  });
  /* while holding, the list doesn't scroll (and pull to refresh stays out of it) */
  $('#scroller').addEventListener('touchmove', e => { if (G && G.held && e.cancelable) e.preventDefault(); }, { passive:false });
  function end(e, apply){
    if (!G || (e && e.pointerId !== G.pid)) return;
    const g = G; G = null; S.gesture = null; clearTimeout(g.timer); g.b.classList.remove('row-hold'); bub.hidden = true;
    if (g.held || g.cancelled) noClickUntil = Date.now() + 500;
    if (S.renderLater){ S.renderLater = false; render(); }
    if (!apply || !g.held) return;
    const t = get(g.id); if (!t) return;
    if (!g.steps) return toast('No change');
    if (g.kind === 'date') setDate(t, g.dk, ymdAdd(g.base, g.steps), g.h.which);
    else setNumTag(t, numAt(g));
  }
  document.addEventListener('pointerup', e => end(e, true));
  document.addEventListener('pointercancel', e => end(e, false));
  gestureResets.push(() => { if (!G) return ''; const held = G.held, k = G.kind; end(null, false); return held ? k + ' slide' : ''; });
  window.__lvGesture = () => G;      // tests
})();

/* pull to refresh: at the top of the list, pull down and let go → re-read everything from the store */
async function refreshAll(){
  if (!S.store) return false;
  if (isDirty()){ toast('Save or close the open task first.'); return false; }
  try { await loadAll(); toast('Up to date'); return true; } catch (e){ storeError(e, 'refresh'); return false; }
}
(() => {
  const sc = $('#scroller'), ptr = $('#ptr'), txt = $('#ptr-text'); const READY = 70, MAX = 90;
  let y0 = null, x0 = 0, pull = 0, busyRefresh = false;
  const set = h => { ptr.style.height = h + 'px'; };
  sc.addEventListener('touchstart', e => { if (busyRefresh || S.moving || sc.scrollTop > 0 || e.touches.length !== 1) { y0 = null; return; }
    y0 = e.touches[0].clientY; x0 = e.touches[0].clientX; pull = 0; followTouch(e, onMove, end); }, { passive:true });
  const onMove = e => { if (y0 == null) return; if (S.moving || S.gesture?.held){ y0 = null; pull = 0; ptr.classList.remove('pulling','ready'); set(0); return; }   // R2-29: not during a date/number slide
    const dy = e.touches[0].clientY - y0, dx = Math.abs(e.touches[0].clientX - x0);
    if (dy <= 0 || dx > dy || sc.scrollTop > 0){ if (pull){ pull = 0; ptr.classList.remove('pulling','ready'); set(0); } return; }
    pull = Math.min(MAX, dy * 0.5); ptr.classList.add('pulling'); set(pull);
    const ready = pull >= READY; ptr.classList.toggle('ready', ready); txt.textContent = ready ? 'Release to refresh' : 'Pull to refresh';
    if (e.cancelable) e.preventDefault(); };
  sc.addEventListener('touchmove', () => {}, { passive:false });          // (keeps preventDefault possible for the followed element)
  const end = async () => { if (y0 == null) return; y0 = null; ptr.classList.remove('pulling');
    if (pull >= READY && S.store){ busyRefresh = true; txt.textContent = 'Refreshing…'; set(44); await refreshAll(); busyRefresh = false; }
    pull = 0; ptr.classList.remove('ready'); set(0); txt.textContent = 'Pull to refresh'; };
  gestureResets.push(() => { if (y0 == null) return ''; const was = pull; y0 = null; pull = 0; ptr.classList.remove('pulling', 'ready'); set(0); return was ? 'pull to refresh' : ''; });
})();

