/* ---------------- modal / toast ---------------- */
function modal(html, onAction, { sheet = false, noDismiss = false, full = false } = {}){
  const ae = document.activeElement, typing = ae && (ae.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(ae.tagName));
  if (!$('#modal-bg').classList.contains('on')) S.modalReturn = typing ? null : ae;      // T1-11: focus goes back here on close
  { const f = S.modalClosed; S.modalClosed = null; f?.(); }           // another dialog takes this one's place: that counts as cancelled
  $('#modal').dataset.lv = ''; $('#modal').onkeydown = null;          // (R2-26 popups set their own after this)
  $('#modal').innerHTML = html; $('#modal-bg').classList.add('on'); $('#modal-bg').classList.toggle('sheet', sheet); $('#modal-bg').classList.toggle('full', full);
  const h = $('#modal h3'); if (h){ h.id = 'modal-title'; $('#modal').setAttribute('aria-labelledby', 'modal-title'); } else $('#modal').removeAttribute('aria-labelledby');
  if (!typing && !$('#modal').contains(document.activeElement)) $('#modal').focus({ preventScroll:true });   // (never while typing: no keyboard jumps on phones)
  S.modalNoDismiss = noDismiss;
  $('#modal').onclick = e => { const b = e.target.closest('[data-a]'); if (b) onAction(b.dataset.a); };
}
function closeModal(){ $('#modal-bg').classList.remove('on'); $('#modal').innerHTML = ''; $('#modal').dataset.lv = ''; $('#modal').onkeydown = null; S.modalNoDismiss = false;
  const f = S.modalClosed; S.modalClosed = null; f?.(); const r = S.modalReturn; S.modalReturn = null; if (r && r.isConnected && r !== document.body) try { r.focus({ preventScroll:true }); } catch {} }
$('#modal-bg').addEventListener('mousedown', e => { if (e.target.id === 'modal-bg' && !S.modalNoDismiss) closeModal(); });
let toastTimer; function toast(msg, ms = 2800){ const el = $('#toast'); el.textContent = msg; el.classList.add('on'); clearTimeout(toastTimer); toastTimer = setTimeout(() => el.classList.remove('on'), ms); }
/* R2-35: swipe the Undo bar or a message sideways (finger or mouse, over 40 px) to dismiss it at once. Swiping away the
   Undo bar keeps the change; the click that ends a swipe is swallowed, so it can't press Undo. */
function swipeAway(el, hide){
  let s = null, swallow = false;
  const reset = (anim) => { el.style.transition = anim ? 'translate .15s, opacity .15s' : ''; el.style.translate = ''; el.style.opacity = ''; };
  el.addEventListener('pointerdown', e => { s = { x: e.clientX, id: e.pointerId, dx: 0 }; });
  document.addEventListener('pointermove', e => { if (!s || e.pointerId !== s.id) return; s.dx = e.clientX - s.x;
    if (Math.abs(s.dx) > 8){ try { el.setPointerCapture(s.id); } catch {} el.style.transition = 'none'; el.style.translate = s.dx + 'px 0'; el.style.opacity = String(Math.max(.2, 1 - Math.abs(s.dx) / 220)); } });
  const up = e => { if (!s || e.pointerId !== s.id) return; const dx = s.dx; s = null;
    if (Math.abs(dx) <= 40 || e.type === 'pointercancel'){ reset(true); return; }
    swallow = true; setTimeout(() => { swallow = false; }, 400);
    el.style.transition = 'translate .15s ease-out, opacity .15s'; el.style.translate = (dx > 0 ? 420 : -420) + 'px 0'; el.style.opacity = '0';
    setTimeout(() => { hide(); reset(false); }, 160); };
  document.addEventListener('pointerup', up); document.addEventListener('pointercancel', up);       // R3-11: on the document, so hiding or redrawing the bar mid-swipe can't leave it off to the side
  gestureResets.push(() => { swallow = false; if (!s) return ''; const was = Math.abs(s.dx) > 8; s = null; reset(false); return was ? 'swipe' : ''; });
  el.addEventListener('click', e => { if (swallow){ e.stopPropagation(); e.preventDefault(); } }, true);
  for (const ev of ['touchstart', 'touchmove', 'touchend']) el.addEventListener(ev, e => e.stopPropagation(), { passive:true });   // never reaches the list's gestures
}
swipeAway($('#undo'), () => hideUndo());
swipeAway($('#toast'), () => { clearTimeout(toastTimer); $('#toast').classList.remove('on'); });

