/* Undo bar: 5 s (deletes 15 s, R2-8 Deleted D), one at a time (a new action replaces the previous offer) */
let undoTimer = null, undoFn = null;
function showUndo(msg, fn, ms = 5000){
  clearTimeout(undoTimer); undoFn = fn;
  $('#undo-msg').textContent = msg; $('#undo').classList.add('on');
  undoTimer = setTimeout(hideUndo, ms);
}
function hideUndo(){ clearTimeout(undoTimer); undoFn = null; $('#undo').classList.remove('on'); }
$('#undo-btn').onclick = async () => { if (S.editing && isDirty()) return toast('Save or close the open editor first.');   // T2-1: Undo rewrites notes too
  const fn = undoFn; hideUndo(); if (fn && (await fn()) !== false) toast('Undone'); };      // false = it couldn't, and said why

