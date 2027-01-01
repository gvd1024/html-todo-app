function openDrawer(id){
  if (S.editing && S.editing !== id && isDirty()){
    return confirmDiscard(() => { discardNew(); openDrawer(id); });
  }
  if (S.editing && S.editing !== id) discardNew();      // R2-12: a blank new task isn't "dirty" any more, but mustn't linger
  const t = get(id); if (!t) return;
  const fresh = S.editing !== id || !$('#drawer').classList.contains('open');
  if (S.editing !== id) setNotesBig(false);          // another task opens with ⤢ off
  S.editing = id; ensureEditor(); fillDrawer(t);
  if (fresh) setFieldsOpen(false);                   // R3-9: the fields start folded, every time
  $('#drawer').classList.add('open');
}
function fillDrawer(t){
  $('#f-title').value = t.title; fillStatus(t.status); fillListSelect(t.list);
  $('#f-prefix').value = PREFIXES.includes(prefixOf(t)) ? prefixOf(t) : 'checkbox';
  $('#f-due').value = t.due; $('#f-coll').value = t.collections.join(', '); dueClearUI();
  rmdFill(t);
  $('#f-title').enterKeyHint = t.isNew ? 'next' : 'done';
  fillRepeat(t);
  const p = hasParent(t) ? get(t.parent) : null;
  $('#f-list').disabled = !!p;
  $('#d-parent').innerHTML = p ? `Subtask of <a href="#" data-open="${esc(p.id)}">${esc(p.title)}</a> — its folder follows the parent.` :
    (t.demoted_into ? `Archived after being demoted into <a href="#" data-open="${esc(t.demoted_into)}">${esc(get(t.demoted_into)?.title || t.demoted_into)}</a>.` : '');
  $('#d-unknown').textContent = t.unknown?.length ? '⚠ Unrecognized frontmatter (kept as is): ' + t.unknown.join(' · ') : '';
  $('#d-file').textContent = t.file ? t.file : 'not saved yet — the file name comes from the title';
  $('#d-banner').classList.toggle('on', !!t.diskChanged);
  S.snapshot = null;
  S.editor.setMarkdown((t.body || '').replace(/^\n/, ''), false);
  takeSnapshot(t);
  $('#d-demote').disabled = !!t.isNew; $('#d-delete').disabled = false;
  onDirtyCheck(); renderChecklist();
}
/* What the drawer was filled from: the fields, the editor's Markdown (the body is written back unchanged unless the
   text was edited — T1-2: the editor re-formats Markdown, e.g. - [ ] → * [ ]) and the task's due value (T1-4). */
function takeSnapshot(t){ S.snapshot = { fields: fieldState(), md: S.editor.getMarkdown(), due: t.due || '', body: t.body || '' }; S.dueTouched = false; }
$('#d-parent').addEventListener('click', e => { const a = e.target.closest('[data-open]'); if (a){ e.preventDefault(); openDrawer(a.dataset.open); } });

function readDrawerInto(t){
  const oldList = t.list;
  const wasDone = t.status === 'done';
  t.title = $('#f-title').value.trim() || 'Untitled'; t.status = $('#f-status').value;
  if (t.status === 'done' && !wasDone && !t.completed) t.completed = today();
  if (t.status !== 'done') t.completed = '';                    // finding 1
  const pv = $('#f-prefix').value; t.prefix = (pv === 'checkbox' && !t.prefix) ? '' : pv;
  if (!hasParent(t)) t.list = $('#f-list').value === '__new' ? t.list : $('#f-list').value;
  const dueIn = $('#f-due').value;
  if (!(t.due && !isYmd(t.due) && !S.dueTouched && t.due === S.snapshot.due)) t.due = dueIn;   // T1-4: an unreadable due stays unless the Due field was used (T2-2: clearing it removes it)
  if ($('#f-coll').value !== JSON.parse(S.snapshot.fields).coll) t.collections = cleanTags(asArr($('#f-coll').value));   // R2-26: a typed # is dropped; an untouched box changes nothing
  t.remind = rmdDrawerList(); t.remind_text = $('#f-rmd-text').value.trim();     // R2-22 (an untouched list writes the value back as it was)
  if (repControlsKey() !== S.repKey){ t.repeat = repPhrase(); }              // only rewrite repeat: when its controls changed
  const md = S.editor.getMarkdown();
  if (md !== S.snapshot.md) t.body = normBody(md);                          // T1-2: an untouched body is written back byte for byte
  const changed = [t];
  if (t.list !== oldList) for (const d of descendants(t.id)){ d.list = t.list; changed.push(d); }
  return changed;
}
async function saveDrawer({ quiet = false } = {}){
  const t = get(S.editing); if (!t) return false;
  const rmdKey = () => JSON.stringify([t.remind || [], t.remind_text || '', t.status, t.due]), rmdHad = (t.remind || []).length > 0, rmdBefore = rmdKey();
  const changed = readDrawerInto(t);
  const rmdChanged = (rmdHad || (t.remind || []).length > 0) && rmdKey() !== rmdBefore;
  let ok;
  if (t.diskChanged && !t.isNew){                     // T3-1: the banner is up (changed elsewhere, or by the app's own check-off) → ask, never overwrite silently
    ok = await conflictDialog(t);
    if (ok) ok = await saveMany(changed.filter(x => x !== t));
  } else ok = await saveMany(changed);
  if (ok && get(S.editing) === t){ if (JSON.stringify(rmdDrawerList()) !== JSON.stringify(t.remind)) rmdFill(t);      // tidied by the save (R3-4)
    takeSnapshot(t); dropAutoDraft(t.id); $('#d-file').textContent = t.file; $('#d-demote').disabled = false;
    $('#d-unknown').textContent = t.unknown?.length ? '⚠ Unrecognized frontmatter (kept as is): ' + t.unknown.join(' · ') : ''; if (!quiet) toast('Saved'); }
  onDirtyCheck(); syncLists(); render();
  if (ok && rmdChanged) pokeAlarms(true);             // R2-22: tell HTA Alarms (Android, if switched on in Settings)
  return ok;
}
$('#d-save').onclick = () => saveDrawer();
$('#d-saveclose').onclick = async () => { if (!isDirty()) return closeDrawer(); if (await saveDrawer()) closeDrawer(true); };   // R1-3
$('#d-close').onclick = () => closeDrawer();
function discardNew(){ const t = S.editing && get(S.editing); if (t?.isNew) S.tasks.delete(t.id); }
function closeDrawer(force){
  if (!force && isDirty()) return confirmDiscard(() => closeDrawer(true));
  if (S.editing) dropAutoDraft(S.editing);           // saved, discarded or closed unchanged → no draft (R2-8 Overwritten C)
  discardNew(); S.editing = null; S.snapshot = null; $('#drawer').classList.remove('open'); snapBack(false); render();
}
function confirmDiscard(onDiscard){
  modal(`<h3>Unsaved changes</h3><p>Save your changes to this task first?</p>
    <div class="btns"><button data-a="cancel">Keep editing</button><button data-a="discard" class="danger">Discard</button><button class="primary" data-a="save">Save</button></div>`,
    async a => { closeModal(); if (a === 'discard') onDiscard(); else if (a === 'save'){ if (await saveDrawer()) onDiscard(); } });
}
$('#d-loaddisk').onclick = async () => { const t = get(S.editing);
  try { const f = await reloadOne(t); fillDrawer(f); render(); }
  catch (e){ if (e instanceof NotFoundError){ toast('It was deleted elsewhere — Save will recreate it, or close to discard.'); t.isNew = true; } else storeError(e, 'reload'); } };
$('#d-sub').onclick = async () => { const t = get(S.editing); if (t.isNew || isDirty()){ if (!await saveDrawer()) return; } newTask({ parent: t.id }); };
$('#d-demote').onclick = async () => { const t = get(S.editing); if (isDirty() && !await saveDrawer()) return; demoteDialog(t); };
$('#d-delete').onclick = () => { const t = get(S.editing); if (t.isNew){ closeDrawer(true); return; } deleteDialog(t); };
