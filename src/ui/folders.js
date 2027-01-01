/* ---------------- list picker sheet ---------------- */
$('#list-name').onclick = () => listPicker();
function openCount(l){ return all().filter(t => t.list === l && t.status !== 'archived' && t.status !== 'done').length; }
function listPicker(){
  if (!S.store) return;
  if (S.firstFill) return toast('Still downloading your tasks — one moment.');
  modal(`<h3>Folders</h3>${S.lists.map(l => `<div class="pick ${l===S.list && S.view==='list'?'on':''}"><button class="go" data-a="l:${esc(l)}">${esc(fname(l))}</button>
      <span class="cnt">${openCount(l)}</span>${l ? `<button class="ren" data-a="r:${esc(l)}" title="Rename or delete">✎</button>` : '<span class="ren"></span>'}</div>`).join('')}
    <div class="pick ${S.view==='due'?'on':''}"><button class="go" data-a="due">📅 Today (all folders)${odBadge(overdueCount())}</button></div>
    <div class="btns"><button data-a="new">＋ New folder</button><button data-a="cancel">Close</button></div>`,
    a => {
      if (a.startsWith('l:')){ closeModal(); openFolder(a.slice(2)); }
      else if (a === 'due'){ closeModal(); S.view = 'due'; ls.set('todo.view2', 'due'); snapBack(false); render(); }
      else if (a.startsWith('r:')){ closeModal(); renameListDialog(a.slice(2)); }
      else if (a === 'new'){ closeModal(); addListDialog(); }
      else closeModal();
    }, { sheet:true });
}
/* R2-5 decision 10: rename a folder (one store operation; the files keep their names), or delete it only when empty */
function renameListDialog(l){
  const empty = !all().some(t => t.list === l);
  modal(`<h3>Folder “${esc(l)}”</h3><input type="text" id="m-name" value="${esc(l)}"><p class="m-err" id="m-err"></p>
    <p style="font-size:12px;color:var(--muted)">${empty ? 'Empty — it can be deleted.' : 'Only an empty folder can be deleted: move or delete its tasks first.'}</p>
    <div class="btns">${empty ? '<button class="danger" data-a="remove">Delete folder</button>' : ''}<button data-a="cancel">Cancel</button><button class="primary" data-a="ok">Rename</button></div>`,
    async a => {
      if (a === 'remove'){ closeModal(); if (all().some(t => t.list === l)) return toast('It isn\'t empty any more.');
        busy(1); try { await S.store.removeFolder(l); } catch (e){ if (!(e instanceof NotFoundError) && e.status !== 404){ busy(-1); return storeError(e, 'delete folder'); } } busy(-1);
        S.lists = S.lists.filter(x => x !== l); if (S.list === l){ S.list = ''; ls.set('todo.list', ''); } await saveConfig(); render(); toast(`Deleted the folder “${l}”`); return; }
      if (a !== 'ok') return closeModal(); const n = $('#m-name').value.trim(); if (!n || n === l) return closeModal();
      const err = folderNameError(n, l); if (err){ $('#m-err').textContent = err; return; }
      closeModal(); busy(1);
      try { await S.store.renameFolder(l, n); }
      catch (e){ busy(-1); return e instanceof ExistsError ? toast('A folder with that name exists.') : storeError(e, 'rename folder'); }
      busy(-1);
      S.lists = S.lists.map(x => x === l ? n : x); if (S.list === l){ S.list = n; ls.set('todo.list', n); }
      if (S.editing) closeDrawer(true);
      await loadAll(); await saveConfig(); render(); toast(`Renamed to “${n}”`); });
  setTimeout(() => $('#m-name')?.select(), 0);
}
function addListDialog(after){
  modal(`<h3>New folder</h3><input type="text" id="m-name" placeholder="e.g. Errands"><p class="m-err" id="m-err"></p>
    <div class="btns"><button data-a="cancel">Cancel</button><button class="primary" data-a="ok">Add</button></div>`,
    async a => { if (a !== 'ok') return closeModal(); const n = $('#m-name').value.trim();
      const err = folderNameError(n); if (err){ $('#m-err').textContent = err; return; }
      closeModal(); busy(1);
      try { await S.store.createFolder(n); } catch (e){ if (!(e instanceof ExistsError)){ busy(-1); return storeError(e, 'new folder'); } }
      busy(-1); S.lists.push(n); await saveConfig();
      if (after) return after(n);
      S.list = n; S.view = 'list'; ls.set('todo.list', n); ls.set('todo.view2', 'list'); render(); });
  setTimeout(() => $('#m-name')?.focus(), 0);
}

