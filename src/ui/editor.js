/* ---------------- drawer / editor ---------------- */
/* Phone toolbar "More": the app's own menu, grouped by type (the library's overflow logic kept hiding buttons) */
function phoneMoreButton(){
  const b = document.createElement('button'); b.type = 'button'; b.className = 'toastui-editor-toolbar-icons app-more'; b.setAttribute('aria-label', 'More formatting');
  b.addEventListener('click', e => { e.preventDefault(); e.stopPropagation(); editorMoreMenu(b); });
  return b;
}
function expandButton(){
  const b = document.createElement('button'); b.type = 'button'; b.className = 'toastui-editor-toolbar-icons app-expand'; b.setAttribute('aria-label', 'Bigger notes');
  b.addEventListener('click', e => { e.preventDefault(); e.stopPropagation(); setNotesBig(!$('#drawer').classList.contains('notes-big')); });
  return b;
}
/* R3-9: the fields' summary line. Folding only hides them: nothing is saved, lost or marked as changed */
function setFieldsOpen(on){ $('#drawer').classList.toggle('fld-min', !on); sumRender(); }
$('#d-sum').onclick = () => setFieldsOpen($('#drawer').classList.contains('fld-min'));
function sumRender(){
  const t = get(S.editing); if (!t) return;
  const open = !$('#drawer').classList.contains('fld-min'), it = [], add = (html, warn) => it.push(`<span class="sum-it${warn ? ' sum-warn' : ''}">${html}</span>`);
  if (hasParent(t)) add('↳ ' + esc(get(t.parent).title)); else if (t.isNew) add(esc(fname($('#f-list').value === '__new' ? t.list : $('#f-list').value)));
  const list = rmdDrawerList(), r = remindCount(list, today()), due = $('#f-due').value, n = list.filter(isRemind).length;
  if (list.some(e => !isRemind(e))) add('⚠ reminder', true);
  if (r) add(`${BELL_SVG} ${esc(mdText(r))}${n > 1 ? ` +${n - 1}` : ''}`);
  if (due) add(`${CAL_SVG} ${esc(mdText(due))}`); else if (t.due && !isYmd(t.due) && !S.dueTouched) add(`⚠ due “${esc(t.due)}”`, true);
  const phrase = !$('#f-rep').value ? '' : repControlsKey() === S.repKey ? t.repeat : repPhrase();
  if (phrase) add(`↻ ${esc(phrase)}${due ? '' : ' (needs a due date)'}`, !parseRepeat(phrase) || !due);
  const tags = cleanTags(asArr($('#f-coll').value)); if (tags.length) add(esc(tags.join(', ')));
  const b = $('#d-sum'); b.setAttribute('aria-expanded', String(open)); b.title = open ? 'Show less' : 'Show all fields';
  b.innerHTML = `<span class="sum-items">${it.join('') || 'Dates, repeat, folder, tags'}</span><span class="sum-chev" aria-hidden="true">${open ? '▴' : '▾'}</span>`;
}
function setNotesBig(on){
  $('#drawer').classList.toggle('notes-big', on);
  const b = document.querySelector('#editor .app-expand'); if (b) b.setAttribute('aria-label', on ? 'Show the fields again' : 'Bigger notes');
  if (on) $('#drawer').scrollTop = 0;
}
/* R3-10: Checklist or Bullet on a line that already is one turns it back into plain text (the library would swap the two,
   or do nothing). Formatted: the line is lifted out of its list(s); Raw: its marker goes. → true when it did that. */
function plainLine(kind){
  const ed = S.editor; if (!ed) return false;
  if (ed.isMarkdownMode()){
    const [[l1], [l2]] = ed.getSelection(), a = Math.min(l1, l2), b = Math.max(l1, l2), lines = ed.getMarkdown().split('\n');
    const RE = kind === 'task' ? /^\s*(?:[-*+]|\d+[.)])\s+\[[ xX]\](?:\s+|$)/ : /^\s*[-*+](?:\s+|$)(?!\[[ xX]\](?:\s|$))/;
    if (!RE.test(lines[a - 1] ?? '')) return false;
    for (let i = a - 1; i < b; i++) lines[i] = lines[i].replace(RE, '');
    let e = b; while (/^\s+\S/.test(lines[e] ?? '')) e++;                                        // its nested lines come out with it, or they'd become part of its text
    const ind = l => l.match(/^\s*/)[0].length, cut = ind(lines[b] ?? ''); for (let i = b; i < e; i++) lines[i] = lines[i].slice(Math.min(cut, ind(lines[i])));
    const gap = a > 1 && lines[a - 2].trim() ? 1 : 0; if (gap) lines.splice(a - 1, 0, '');         // else it would run on from the line above
    ed.setMarkdown(lines.join('\n'), false); const at = [b + gap, lines[b - 1 + gap].length + 1]; ed.setSelection(at, at);
    return true;
  }
  const item = () => { const f = ed.wwEditor.view.state.selection.$from; for (let d = f.depth; d > 0; d--) if (f.node(d).type.name === 'listItem') return { task: !!f.node(d).attrs.task, bullet: f.node(d - 1).type.name === 'bulletList' }; return null; };
  const it = item(); if (!it || !(kind === 'task' ? it.task : it.bullet && !it.task)) return false;
  for (let i = 0; i < 12 && item(); i++) ed.exec('outdent');
  return true;
}
$('#editor').addEventListener('click', e => {
  const b = e.target.closest?.('.toastui-editor-toolbar-icons.task-list, .toastui-editor-toolbar-icons.bullet-list'); if (!b || b.disabled) return;
  if (plainLine(b.classList.contains('task-list') ? 'task' : 'bullet')){ e.preventDefault(); e.stopPropagation(); S.editor.focus(); onDirtyCheck(); }
}, true);
function edExec(cmd, payload){ const ed = S.editor; if (!ed) return; ed.focus(); ed.exec(cmd, payload); }
/* Toolbar (R1-12 #17, #18): always Checklist, Bullet, Outdent, Indent, Inline code … More. On a PC, as many of the
   EXTRAS as fit go between them (in this order); whatever doesn't fit is listed under More, grouped by type. */
const TB_PRIMARY = ['task','ul','outdent','indent','code'];
const TB_EXTRAS = ['bold','italic','strike','heading','ol','link','quote','hr','table','codeblock'];
const MORE_GROUPS = [
  ['Text style', [['bold','Bold',() => edExec('bold')], ['italic','Italic',() => edExec('italic')], ['strike','Strikethrough',() => edExec('strike')]]],
  ['Headings', [['heading','Heading 1',() => edExec('heading', { level:1 })], ['heading','Heading 2',() => edExec('heading', { level:2 })], ['heading','Heading 3',() => edExec('heading', { level:3 })]]],
  ['Lists', [['ol','Numbered list',() => edExec('orderedList')]]],
  ['Insert', [['link','Link…',() => linkDialog()], ['quote','Quote',() => edExec('blockQuote')], ['hr','Horizontal line',() => edExec('hr')],
              ['table','Table…',() => tableDialog()], ['codeblock','Code block',() => edExec('codeBlock')]]],
];
S.tbShown = new Set();   // extras currently on the toolbar
function editorToolbar(){
  const extras = IS_PHONE ? [] : [...TB_EXTRAS];                      // PC: start with all extras; fitToolbar() trims to what fits
  S.tbShown = new Set(extras);
  const more = { name:'appMore', tooltip:'More', el: phoneMoreButton() };
  const big = { name:'appExpand', tooltip:'Bigger notes', el: expandButton() };
  return extras.length ? [TB_PRIMARY, extras, [more, big]] : [[...TB_PRIMARY, more, big]];
}
/* PC: if the library starts hiding buttons (its own ⋯ appears), remove extras from the END until everything fits */
const libOverflow = () => [...document.querySelectorAll('#editor .toastui-editor-toolbar-icons.more')].some(b => b.offsetWidth > 0);
const nextFrame = () => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
async function fitToolbar(){
  if (IS_PHONE || !S.editor) return;
  await nextFrame();
  for (const name of [...TB_EXTRAS].reverse()){
    if (!libOverflow()) break;
    if (!S.tbShown.has(name)) continue;
    S.editor.removeToolbarItem(name); S.tbShown.delete(name);
    await nextFrame();
  }
}
window.addEventListener('resize', () => { if (S.editing) fitToolbar(); });
function editorMoreMenu(anchor){
  const groups = MORE_GROUPS.map(([h, items]) => [h, items.filter(([key]) => !S.tbShown.has(key))]).filter(([, items]) => items.length);
  const use = groups.length ? groups : MORE_GROUPS;                  // everything fits → More still offers the full menu
  popover(anchor, use.flatMap(([h, items]) => [{ hdr:h }, ...items.map(([, label, fn]) => ({ label, fn }))]));
}
function linkDialog(){
  const sel = (S.editor?.getSelectedText?.() || '').trim();
  modal(`<h3>Insert link</h3>
    <label style="font-size:12px;color:var(--muted)">Text</label><input type="text" id="m-ltext" value="${esc(sel)}" placeholder="What to show">
    <label style="font-size:12px;color:var(--muted);display:block;margin-top:8px">Address</label><input type="text" id="m-lurl" placeholder="https://…" inputmode="url">
    <div class="btns"><button data-a="cancel">Cancel</button><button class="primary" data-a="ok">Insert</button></div>`,
    a => { if (a !== 'ok') return closeModal();
      const url = $('#m-lurl').value.trim(), text = $('#m-ltext').value.trim() || url; closeModal();
      if (!url) return; if (/^\s*(javascript|data|vbscript):/i.test(url)) return toast('That kind of link isn\'t allowed.');
      edExec('addLink', { linkUrl:url, linkText:text }); }, { sheet:true });
  setTimeout(() => $(sel ? '#m-lurl' : '#m-ltext')?.focus(), 0);
}
function tableDialog(){
  modal(`<h3>Insert table</h3>
    <div style="display:flex;gap:12px"><label style="flex:1;font-size:12px;color:var(--muted)">Rows<input type="text" id="m-rows" value="3" inputmode="numeric"></label>
    <label style="flex:1;font-size:12px;color:var(--muted)">Columns<input type="text" id="m-cols" value="3" inputmode="numeric"></label></div>
    <div class="btns"><button data-a="cancel">Cancel</button><button class="primary" data-a="ok">Insert</button></div>`,
    a => { if (a !== 'ok') return closeModal();
      const r = Math.min(20, Math.max(1, parseInt($('#m-rows').value) || 3)), c = Math.min(10, Math.max(1, parseInt($('#m-cols').value) || 3)); closeModal();
      edExec('addTable', { rowCount:r, columnCount:c }); }, { sheet:true });
}
function ensureEditor(){
  if (S.editor) return S.editor;
  S.editor = new toastui.Editor({
    el: $('#editor'), height: '100%', initialEditType: ls.get('todo.mode','wysiwyg'), previewStyle: 'tab',
    hideModeSwitch: true, usageStatistics: false, theme: 'dark', autofocus: false,
    toolbarItems: editorToolbar(),   // phone: exactly the six; PC: the six plus as many extras as fit
  });
  S.editor.on('change', () => { onDirtyCheck(); scheduleChecklist(); });
  setTimeout(fitToolbar, 0);
  updateModeBtn();
  return S.editor;
}
function updateModeBtn(){ $('#d-mode').textContent = S.editor && S.editor.isMarkdownMode() ? 'Formatted' : 'Raw'; }
$('#d-mode').onclick = () => { const ed = ensureEditor(); const to = ed.isMarkdownMode() ? 'wysiwyg' : 'markdown';
  ed.changeMode(to, true); ls.set('todo.mode', to); updateModeBtn(); fitToolbar(); };

function fieldState(){ return JSON.stringify({ rep: repControlsKey(), title:$('#f-title').value, status:$('#f-status').value, prefix:$('#f-prefix').value, list:$('#f-list').value,
  due:$('#f-due').value, coll:$('#f-coll').value, rmd: rmdDrawerList(), rmdText: $('#f-rmd-text').value }); }
function isDirty(){ if (!S.editing || !S.snapshot || !S.editor) return false; const t = get(S.editing);
  if (t?.isNew && $('#f-title').value.trim()) return true;          // R2-12: a new task counts once it has a title (or any other change)
  return fieldState() !== S.snapshot.fields || S.editor.getMarkdown() !== S.snapshot.md; }
function onDirtyCheck(){ const d = isDirty(); $('#d-dirty').classList.toggle('on', d); $('#d-save').disabled = !d; $('#d-saveclose').classList.toggle('sc-idle', !d);
  if (d){ const t = get(S.editing); if (t) t.editedAt = Date.now(); }      // R2-8 Overwritten A: "yours, edited …"
  if (S.editing){ scheduleAutoDraft(); sumRender(); } }
function updateSnapshotField(k, v){ if (!S.snapshot) return; const f = JSON.parse(S.snapshot.fields); f[k] = v; S.snapshot.fields = JSON.stringify(f); onDirtyCheck(); }
['#f-title','#f-prefix','#f-list','#f-due','#f-coll','#f-rep','#f-rep-custom','#f-rep-mode','#f-rep-next','#f-rmd-text'].forEach(s => $(s).addEventListener('input', onDirtyCheck));
['#f-rep','#f-rep-custom','#f-rep-mode','#f-rep-next','#f-due'].forEach(s => $(s).addEventListener('input', repUI));
$('#f-due').addEventListener('change', repUI);
['input', 'change'].forEach(ev => $('#f-due').addEventListener(ev, () => { S.dueTouched = true; dueClearUI(); }));
/* R2-13: ✕ clears the due date (Android's date picker has no Clear); saved with Save as usual */
function dueClearUI(){ $('#f-due-clear').hidden = !$('#f-due').value; }
$('#f-due-clear').onclick = () => { const f = $('#f-due'); f.value = ''; f.dispatchEvent(new Event('input', { bubbles:true })); f.dispatchEvent(new Event('change', { bubbles:true })); $('#f-title').focus({ preventScroll:true }); };
