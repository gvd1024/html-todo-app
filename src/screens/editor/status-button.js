/* ---- R3-5: the status button. Tap = done exactly like the list's checkbox (edits saved first, then the editor closes);
   hold = Active on/off, saved with the other edits (also in the editor's ⋯). Done or archived: a tap reopens the task. ---- */
function fillStatus(cur){
  $('#f-status').value = cur;
  const b = $('#d-status'), known = STATUSES.includes(cur), done = cur === 'done';
  b.className = 'sts-btn' + (done ? ' sts-done' : known ? '' : ' sts-unk');
  b.innerHTML = `<span class="sts-ico"><span class="sts-box">${done ? '✓' : ''}</span>${cur === 'active' ? '<span class="sts-dot"></span>' : ''}</span>` +
    ({ open:'', active:'<span>Active</span>', done:'<span>Done</span>', archived:'<span>Archived</span>' }[cur] ?? `<span>⚠ ${esc(cur || 'no status')}</span>`);
  const tip = !known ? 'Status not recognized: choose one' : done || cur === 'archived' ? 'Reopen the task' : 'Mark done: saves your edits, then closes. Hold: Active on/off';
  b.title = tip; b.setAttribute('aria-label', (known ? cur[0].toUpperCase() + cur.slice(1) : 'Unrecognized status') + '. ' + tip);
  $('#d-stshint').textContent = !known ? 'Tap to choose a status' : done || cur === 'archived' ? 'Tap to reopen' : IS_PHONE ? 'Tap = done · hold = active' : 'Click = done · hold = active';
}
function statusSet(v){ fillStatus(v); onDirtyCheck(); }
const statusToggleActive = () => { const c = $('#f-status').value;
  if (c === 'open' || c === 'active') statusSet(c === 'active' ? 'open' : 'active');
  else if (STATUSES.includes(c)) toast('Reopen the task first.'); else statusAsk(); };
function statusAsk(){
  modal(`<h3>Which status?</h3><p>This task's file says “${esc($('#f-status').value)}”, which HTA doesn't know.</p>
    <div class="btns"><button data-a="cancel">Cancel</button><button data-a="open">Open</button><button data-a="active">Active</button><button data-a="done">Done</button></div>`,
    a => { closeModal(); if (a === 'cancel') return; statusSet(a === 'done' ? 'open' : a); if (a === 'done') statusTap(); });
}
let statusBusy = false;
async function statusTap(){
  const t = get(S.editing); if (!t || statusBusy) return;
  const cur = $('#f-status').value;
  if (!STATUSES.includes(cur)) return statusAsk();
  if (t.isNew && !$('#f-title').value.trim()){ $('#f-title').focus(); return toast('Give the task a title first.'); }
  statusBusy = true;
  try {
    if ((t.isNew || isDirty()) && !(await saveDrawer({ quiet:true }))) return;     // not saved: the editor stays, nothing is marked done
    const x = get(t.id); if (!x || S.editing !== x.id) return;
    if (cur === 'done' || cur === 'archived'){ await setDone([x], false, { label:`Reopened “${x.title}”` }); return; }
    if (await toggleDone(x) && S.editing === x.id && !isDirty()) closeDrawer(true);
  } finally { statusBusy = false; }
}
$('#d-status').onclick = statusTap;
/* a hold on a control (finger or mouse): fn runs after HOLD_MS, and the click that follows the lift-off does nothing.
   The end is watched on the document, so redrawing the row under the finger can't leave it stuck. */
function onHold(root, sel, fn){
  let h = null, swallow = false;
  const stop = () => { if (h){ clearTimeout(h.timer); h = null; } };
  root.addEventListener('pointerdown', e => {
    const b = e.target.closest(sel); if (!b || b.disabled || (e.pointerType === 'mouse' && e.button !== 0) || e.isPrimary === false) return;
    h = { x:e.clientX, y:e.clientY, pid:e.pointerId, timer:setTimeout(() => { h = null; swallow = true; navigator.vibrate?.(30); fn(b); }, HOLD_MS) };
  });
  document.addEventListener('pointermove', e => { if (h && e.pointerId === h.pid && Math.hypot(e.clientX - h.x, e.clientY - h.y) > 10) stop(); });
  for (const ev of ['pointerup', 'pointercancel']) document.addEventListener(ev, () => { stop(); if (swallow) setTimeout(() => { swallow = false; }, 400); });
  gestureResets.push(() => { stop(); swallow = false; return ''; });
  root.addEventListener('click', e => { if (swallow){ swallow = false; e.preventDefault(); e.stopPropagation(); } }, true);
  root.addEventListener('contextmenu', e => { if ((h || swallow) && e.target.closest(sel)) e.preventDefault(); });
}
onHold($('#d-stsbar'), '#d-status', statusToggleActive);
/* the list: hold the checkbox = Active on/off, one write of the status: line */
async function toggleActive(t){
  if (t.status !== 'open' && t.status !== 'active') return toast('Reopen the task first.');
  if (S.editing === t.id && isDirty()) return toast('Save or close the open editor first.');
  const on = t.status !== 'active', steps = [{ id:t.id, change: x => { x.status = on ? 'active' : 'open'; },
    stop: x => x.status === 'open' || x.status === 'active' ? '' : `“${x.title}” was set to “${x.status}” elsewhere` }];
  const { ok } = await saveAction(steps); syncEditors([t.id]);
  if (ok) showUndo(`“${t.title}” ${on ? 'is active' : 'is no longer active'}`, () => undoDone(steps));
}
onHold($('#rows'), '.ck[data-act=toggle]', b => { const r = b.closest('.row'), t = r && get(r.dataset.id); if (t && !t.isNew) toggleActive(t); });
/* a phone's on-screen keyboard: the visible part of the page is much lower than the most it has been at this width */
(() => { const vv = window.visualViewport; if (!IS_PHONE || !vv) return; let w = 0, max = 0;
  const upd = () => { const h = vv.height * vv.scale, ae = document.activeElement; if (innerWidth !== w){ w = innerWidth; max = 0; } max = Math.max(max, h);
    document.documentElement.classList.toggle('kb-up', h < max * 0.78 && !!ae && (ae.isContentEditable || /^(INPUT|TEXTAREA)$/.test(ae.tagName))); };
  vv.addEventListener('resize', upd); document.addEventListener('focusin', upd); document.addEventListener('focusout', () => setTimeout(upd, 50)); upd(); })();

