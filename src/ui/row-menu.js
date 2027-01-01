function popover(anchor, items){
  const pop = $('#pop');
  pop.innerHTML = items.map((it, i) => it.sep ? '<div class="sep"></div>' : it.hdr ? `<div class="phdr">${esc(it.hdr)}</div>` : `<button data-i="${i}" class="${it.danger?'danger':''}">${esc(it.label)}</button>`).join('');
  pop.classList.add('on');
  const Z = PAGE_ZOOM, b = anchor.getBoundingClientRect();            // screen units → page units when scaled (R1-15)
  const r = { bottom: b.bottom / Z, right: b.right / Z }, vw = innerWidth / Z, vh = innerHeight / Z;
  pop.style.top = Math.max(8, Math.min(r.bottom + 4, vh - pop.offsetHeight - 8)) + 'px';
  pop.style.left = Math.max(8, Math.min(r.right - pop.offsetWidth, vw - pop.offsetWidth - 8)) + 'px';
  pop.onclick = ev => { const b = ev.target.closest('button[data-i]'); if (!b) return; pop.classList.remove('on'); items[+b.dataset.i].fn(); };
}
document.addEventListener('pointerdown', e => { if (!e.target.closest('#pop') && !e.target.closest('[data-act=menu]') && !e.target.closest('#app-menu')) $('#pop').classList.remove('on'); });

function rowMenu(t, anchor){
  const items = [ { label:'Edit', fn:() => openDrawer(t.id) },
    { label:'Change due date…', fn:() => datePopup(t, 'due') },
    { label:'Change remind date…', fn:() => datePopup(t, 'remind') },
    { label:'Move to folder…', fn:() => moveToListDialog(t) },
    { label:'Change prefix…', fn:() => prefixDialog(t) },
    { label:'Add subtask', fn:() => addSubtask(t) } ];
  if (t.parent) items.push({ label:'Move to top level', fn: async () => { t.parent = ''; t.order = nextOrder(all().filter(x => x.list === t.list && !hasParent(x))); await saveTask(t); render(); } });
  items.push({ sep:true }, { label:'Delete…', danger:true, fn:() => deleteDialog(t) });
  popover(anchor, items);
}
/* R2-5: Move to folder… moves the task's file and its whole family's (decision 4). A subtask on its own can't leave its
   parent's folder: Cancel, or make it a top-level task there (decision 5). */
function moveToListDialog(t){
  modal(`<h3>Move “${esc(t.title)}” to folder</h3>${S.lists.map(l => `<div class="pick ${l===t.list?'on':''}"><button class="go" data-a="l:${esc(l)}">${esc(fname(l))}</button></div>`).join('')}
    <div class="btns"><button data-a="cancel">Cancel</button></div>`,
    async a => { closeModal(); if (!a.startsWith('l:')) return; const l = a.slice(2); if (l === t.list) return;
      if (hasParent(t)) return modal(`<h3>Move a subtask?</h3><p>A subtask stays in its parent's folder. Move <b>${esc(t.title)}</b> to <b>${esc(fname(l))}</b> as a top-level task there${descendants(t.id).length ? ', with its own subtasks' : ''}?</p>
          <div class="btns"><button data-a="cancel">Cancel</button><button class="primary" data-a="ok">Make it a top-level task in ${esc(fname(l))}</button></div>`,
        async b => { closeModal(); if (b !== 'ok') return; await moveFamily(t, l, { unparent:true }); });
      await moveFamily(t, l); }, { sheet:true });
}
/* undo:true (R2-30's folder picker) offers Undo instead of the toast: the family goes back where it was */
async function moveFamily(t, l, { undo = false, unparent = false } = {}){
  const changed = [t, ...descendants(t.id)];
  const before = changed.map(x => ({ id:x.id, list:x.list, parent:x.parent, order:x.order }));
  if (unparent) t.parent = '';
  changed.forEach(x => x.list = l);
  t.order = nextOrder(all().filter(x => x.list === l && !hasParent(x) && x.id !== t.id));
  const ok = await saveMany(changed.filter(x => !x.isNew)); syncLists(); render();
  const ed = changed.find(x => x.id === S.editing); if (ed && $('#f-list')){ fillListSelect(ed.list); updateSnapshotField('list', $('#f-list').value); $('#f-list').disabled = hasParent(ed); }
  if (!ok) return false;
  if (!undo){ toast(`Moved to “${fname(l)}”`); return true; }
  showUndo(`Moved “${t.title}” to ${fname(l)}`, async () => {
    const back = before.map(s => { const x = get(s.id); if (x) Object.assign(x, { list:s.list, parent:s.parent, order:s.order }); return x; }).filter(Boolean);
    render(); await saveMany(back.filter(x => !x.isNew)); syncLists(); render();
    const e2 = back.find(x => x.id === S.editing); if (e2 && $('#f-list')){ fillListSelect(e2.list); updateSnapshotField('list', $('#f-list').value); $('#f-list').disabled = hasParent(e2); }
  });
  return true;
}
function prefixDialog(t){
  const cur = prefixOf(t);
  modal(`<h3>Prefix for “${esc(t.title)}”</h3>
    ${[['checkbox','☐ Checkbox — tap to check off'],['bullet','• Bullet — a note, not a to-do'],['none','None — just the title']].map(([v,l]) =>
      `<div class="pick ${v===cur?'on':''}"><button class="go" data-a="p:${v}">${l}</button></div>`).join('')}
    <div class="btns"><button data-a="cancel">Cancel</button></div>`,
    async a => { closeModal(); if (!a.startsWith('p:')) return; const v = a.slice(2); if (v === cur) return;
      t.prefix = v; if (!t.isNew) await saveTask(t); render(); }, { sheet:true });
}
const dueText = d => isYmd(d) ? niceDate(d) : String(d);
function deleteDialog(t){
  const subs = descendants(t.id);
  const where = !S.store ? '' : ' A copy is kept in <b>Recently deleted</b> (⋯ menu), so it can be restored.' +
    (S.store.kind === 'onedrive' ? ' OneDrive\'s recycle bin has it too.' : '');
  const MAX = 10;                                 // R2-8 Deleted D: name the subtasks (with due dates), not just a count
  const subList = subs.length ? `<ul class="dl-subs">${subs.slice(0, MAX).map(s => `<li>${esc(s.title)}${s.due ? ` <span class="dl-sdue">· due ${esc(dueText(s.due))}</span>` : ''}</li>`).join('')}${subs.length > MAX ? `<li class="dl-more">and ${subs.length - MAX} more</li>` : ''}</ul>` : '';
  modal(`<h3>Delete task?</h3><p><b>${esc(t.title)}</b> — <code>${esc(t.file || '(unsaved)')}</code> will be deleted.${where}</p>
    ${t.due ? `<p class="dl-due">This task is due <b>${esc(dueText(t.due))}</b>.</p>` : ''}
    ${subs.length ? `<p><b>Also delete its ${subs.length} subtask${subs.length>1?'s':''}?</b></p>${subList}` : ''}
    <div class="btns"><button data-a="cancel">Cancel</button><button class="primary danger" data-a="ok">${subs.length ? 'Delete all' : 'Delete'}</button></div>`,
    async a => { closeModal(); if (a !== 'ok') return;
      if (S.editing && [t, ...subs].some(x => x.id === S.editing)) closeDrawer(true);
      const gone = [];
      for (const x of [...subs].reverse().concat(t)){          // subtasks first, the parent last
        const text = x.isNew ? null : (x.raw ?? serializeTask(x));      // the exact file, so Undo rebuilds it byte for byte
        const r = await removeTask(x);
        if (r){ if (text) gone.push({ file:x.file, text, trash:r.trash }); } else break;
      }
      render();
      if (!gone.length) return;
      showUndo(gone.length > 1 ? `Deleted “${t.title}” and ${gone.length - 1} subtask${gone.length>2?'s':''}` : `Deleted “${t.title}”`, async () => {
        busy(1);
        try {
          for (const g of gone.reverse()){
            let file = g.file;
            for (let i = 0; ; i++){
              try { const v = await S.store.create(file, g.text); addParsed(S.tasks, parseTask(file, g.text, v)); break; }
              catch (e){ if (e instanceof ExistsError && i < 5){ file = uniqueFile(baseName(g.file).replace(/\.md$/i, ''), '', [file]); continue; } throw e; }
            }
            if (g.trash) try { await trashDrop(g.trash); } catch (e){ console.warn('trash entry not removed', e); }   // restored → no longer "deleted"
          }
        } catch (e){ storeError(e, 'undo'); } finally { busy(-1); syncLists(); render(); }
      }, 15000);
    });
}

