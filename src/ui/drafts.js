/* drafts survive a sign-in redirect (S-5) */
function stashDraft(){
  if (!S.editing || !isDirty()) return;
  const t = get(S.editing);
  ls.set('todo.draft', { id:t.id, file:t.file, isNew:!!t.isNew, version:t.version, list:t.list, parent:t.parent, order:t.order,
    fields: JSON.parse(fieldState()), md: S.editor.getMarkdown(), at: Date.now() });
}
function restoreDraft(){
  const d = ls.get('todo.draft', null); if (!d) return; ls.del('todo.draft');
  let t = d.file ? byFile(d.file) : null;
  if (!t){ t = { file:d.isNew ? '' : d.file, version:d.isNew ? null : d.version, id:d.id, title:'', status:'open', prefix:'', list:d.list, collections:[], parent:d.parent,
      order:d.order, due:'', repeat:'', series:'', completed:'', demoted_into:'', body:'', extra:{}, unknown:[], isNew:true }; S.tasks.set(t.id, t); }
  else t.version = d.version;                         // keep the version the edit started from → a changed file still conflicts
  openDrawer(t.id);
  fillFromDraft(d.fields, d.md);
  toast('Restored your unsaved edit from before sign-in');
}
function fillFromDraft(f, md){                        // put a saved draft's fields and notes into the open editor (dirty)
  $('#f-title').value = f.title; fillStatus(f.status); $('#f-prefix').value = f.prefix; $('#f-due').value = f.due; $('#f-coll').value = f.coll;
  if (!$('#f-list').disabled && S.lists.includes(f.list)) $('#f-list').value = f.list;
  if (f.due !== S.snapshot?.due) S.dueTouched = true;
  if (f.rep){ try { const [a, b, c, e] = JSON.parse(f.rep); $('#f-rep').value = a; $('#f-rep-custom').value = b; $('#f-rep-mode').value = c; $('#f-rep-next').value = e; repUI(); } catch {} }
  if (Array.isArray(f.rmd)){ S.rmdList = [...f.rmd]; S.rmdDue = $('#f-due').value; rmdRender(); } if (typeof f.rmdText === 'string') $('#f-rmd-text').value = f.rmdText;
  S.editor.setMarkdown(md, false); onDirtyCheck();
}

/* R2-8 Overwritten C: unsaved editor changes are saved on this device (~2 s after typing stops, and at once when the
   app goes to the background), so a closed app, a dead battery or Android ending the app loses nothing.
   localStorage key: todo.autodraft|<store scope>|<task id> — the scope is the device copy's (OneDrive account + folder,
   local folder id) or "demo" — value { id, file, version, isNew, list, parent, order, fields, body, title, due, savedAt }.
   Cleared on a successful save, Discard, or closing with no changes. The sign-in stash (todo.draft) is separate. */
const DRAFT_PFX = 'todo.autodraft|';
let draftTimer = null;
const draftKey = id => DRAFT_PFX + S.draftScope + '|' + id;
function scheduleAutoDraft(){ clearTimeout(draftTimer); draftTimer = setTimeout(autoDraft, 2000); }
function dropAutoDraft(id){ if (S.draftScope) ls.del(draftKey(id)); }
function autoDraft(){
  clearTimeout(draftTimer);
  if (!S.editing || !S.snapshot || !S.editor || !S.draftScope) return;
  const t = get(S.editing); if (!t) return;
  if (!isDirty()) return dropAutoDraft(t.id);
  const fields = JSON.parse(fieldState()), body = S.editor.getMarkdown();
  if (t.isNew && !fields.title.trim() && !body.trim()) return;           // an untouched new task isn't worth keeping
  ls.set(draftKey(t.id), { id:t.id, file:t.file, version:t.version, isNew:!!t.isNew, list:t.list, parent:t.parent, order:t.order,
    fields, body, title:fields.title.trim() || t.title, due:fields.due, savedAt:new Date().toISOString() });
}
document.addEventListener('visibilitychange', () => { if (document.hidden) autoDraft(); });
window.addEventListener('pagehide', () => autoDraft());
function pendingDrafts(){
  const pre = DRAFT_PFX + S.draftScope + '|', out = [];
  try { for (let i = 0; i < localStorage.length; i++){ const k = localStorage.key(i);
    if (k && k.startsWith(pre)){ const d = ls.get(k, null); if (d && d.id && d.fields) out.push({ k, d }); else ls.del(k); } } } catch {}
  return out.sort((a, b) => String(b.d.savedAt).localeCompare(String(a.d.savedAt)));
}
/* On start (after the tasks load): offer each draft, newest first. Restore opens the editor with the draft applied;
   if the file changed since, the "changed elsewhere" banner is up, so Save asks (never overwrites silently). */
function offerDrafts(){
  if (!S.store || !S.draftScope || S.editing || $('#modal-bg').classList.contains('on')) return;
  const next = pendingDrafts()[0]; if (!next) return;
  const { k, d } = next, t = get(d.id) || (d.file && !d.isNew ? byFile(d.file) : null);
  const exists = !!t && !t.isNew;
  modal(`<h3>Unsaved changes</h3><p>You had unsaved changes to <b>${esc(d.title || 'Untitled')}</b>${d.due ? ` (due ${esc(dueText(d.due))})` : ''}${d.savedAt ? `, from ${esc(whenText(Date.parse(d.savedAt)))}` : ''}.</p>
    ${exists ? '' : `<p class="dl-due">${d.isNew ? 'It was a new task that was never saved.' : 'That task no longer exists here (deleted or renamed elsewhere).'}</p>`}
    <div class="btns"><button class="danger" data-a="discard">Discard</button><button class="primary" data-a="restore">${exists ? 'Restore' : 'Restore as new task'}</button></div>`,
    a => { closeModal(); ls.del(k);
      if (a === 'discard'){ offerDrafts(); return; }
      let x = exists ? t : null;
      if (!x){ const list = S.lists.includes(d.fields.list) ? d.fields.list : (S.list || ''), parent = d.parent && get(d.parent) ? d.parent : '';
        x = { file:'', version:null, id:newId(), title:'', status:'open', prefix:'', list, collections:[], parent, order: nextOrder(parent ? kids(parent) : all().filter(y => y.list === list && !hasParent(y))),
          due:'', repeat:'', series:'', completed:'', demoted_into:'', body:'', extra:{}, unknown:[], isNew:true };
        S.tasks.set(x.id, x); render(); }
      openDrawer(x.id); fillFromDraft(d.fields, d.body);
      if (exists && x.version !== d.version){ x.diskChanged = true; $('#d-banner').classList.add('on'); }   // changed since → Save asks
      autoDraft();
      toast(exists ? 'Restored your unsaved changes — Save to keep them' : 'Restored as a new task — Save to keep it');
    }, { noDismiss:true });
}

