/* R2-31: a click on the list area behind the open editor acts like ✕ (unsaved changes → Save / Discard / Keep
   editing). Not counted: a press that started inside the editor (a drag or text selection), anything while a dialog,
   popup or picker is open, and a row's own controls. A task's title or second line opens that task instead (openDrawer
   asks first if needed). */
(() => {
  let downOk = false;
  document.addEventListener('pointerdown', e => {
    downOk = !!S.editing && $('#drawer').classList.contains('open') && !e.target.closest('#drawer') && !$('#modal-bg').classList.contains('on')
      && !$('#rpk-bg').classList.contains('on') && !$('#pop').classList.contains('on') && !S.rpkCancel;
  }, true);
  $('main').addEventListener('click', e => {
    const ok = downOk; downOk = false;
    if (!ok || !S.editing || !$('#drawer').classList.contains('open')) return;
    const sel = getSelection(); if (sel && !sel.isCollapsed && $('#drawer').contains(sel.anchorNode)) return;
    if (e.target.closest('#rows [data-act], #rows [data-g], #rows [data-fold], #rows [data-tday], #rows .addsub, #rows [data-start], #snap')) return;
    e.stopPropagation(); e.preventDefault(); closeDrawer();
  }, true);
})();
/* R2-26: the editor's Tags box suggests tags already in use (with how many tasks have each) while it has focus */
function tagSugRender(){
  const box = $('#f-tag-sug'), inp = $('#f-coll');
  if (!S.editing || document.activeElement !== inp){ box.innerHTML = ''; return; }
  const parts = inp.value.split(','), cur = cleanTag(parts[parts.length - 1]).toLowerCase();
  const have = new Set(parts.map(x => cleanTag(x).toLowerCase()).filter(Boolean));
  const list = tagsInUse().filter(x => !have.has(x.key) && (!cur || x.key.startsWith(cur))).sort((a, b) => b.n - a.n || tagNat(a.name, b.name)).slice(0, 12);
  box.innerHTML = list.map(x => `<button type="button" class="tag-sug" data-sug="${esc(x.name)}" tabindex="-1" title="${x.n} task${x.n > 1 ? 's' : ''}">${esc(x.name)} <span>${x.n}</span></button>`).join('');
}
$('#f-coll').addEventListener('input', tagSugRender);
$('#f-coll').addEventListener('focus', tagSugRender);
$('#f-coll').addEventListener('blur', () => setTimeout(tagSugRender, 200));
$('#f-tag-sug').addEventListener('mousedown', e => e.preventDefault());          // keep the focus in the box
$('#f-tag-sug').addEventListener('click', e => {
  const b = e.target.closest('[data-sug]'); if (!b) return; e.preventDefault();
  const inp = $('#f-coll'), parts = inp.value.split(',');
  parts[parts.length - 1] = (parts.length > 1 ? ' ' : '') + b.dataset.sug;
  inp.value = parts.join(',') + ', '; inp.focus(); inp.dispatchEvent(new Event('input', { bubbles:true }));
});

