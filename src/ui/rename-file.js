/* R2-32: editor ⋯ → Rename file to match title (hidden when the name already matches; HTA never does it on its own) */
function renameTarget(t){
  if (!t || t.isNew || !t.file) return null;
  const dir = dirOf(t.file), pre = dir ? dir + '/' : '';
  const to = uniqueFile(t.title, pre, []), self = t.file.toLowerCase();
  const want = (pre + slug(t.title) + '.md').toLowerCase();
  if (want === self) return null;                                             // already matches
  if (to.toLowerCase() !== want){                                             // the plain name is taken: by itself? then it matches
    const base = slug(t.title), m = new RegExp('^' + (pre + base).toLowerCase().replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '-\\d+\\.md$');
    if (m.test(self)) return null; }
  return to;
}
$('#d-more').onclick = () => {
  const t = get(S.editing); if (!t) return;
  const to = renameTarget(t);
  const st = $('#f-status').value, items = [];
  if (st === 'open' || st === 'active') items.push({ label: st === 'active' ? 'Not active any more' : 'Mark as active', fn:statusToggleActive }, { sep:true });
  items.push(to ? { label:'Rename file to match title…', fn:() => renameDialog(t) } : { hdr: t.isNew ? 'Save the task first' : 'The file name matches the title' });
  popover($('#d-more'), items);
};
async function renameDialog(t){
  if (isDirty()){ if (!await saveDrawer()) return; }
  const to = renameTarget(t); if (!to){ toast('The file name already matches the title.'); return; }
  modal(`<h3>Rename the file?</h3><p><code>${esc(baseName(t.file))}</code> → <code>${esc(baseName(to))}</code></p>
    <p style="font-size:12px;color:var(--muted)">Same folder, same content; only the file's name changes${S.store?.kind === 'onedrive' ? ' (OneDrive keeps its history)' : ''}.</p>
    <div class="btns"><button data-a="cancel">Cancel</button><button class="primary" data-a="ok">Rename</button></div>`,
    async a => { closeModal(); if (a === 'ok') await renameFile(t); }, { sheet: IS_PHONE });
}
/* a demote link ([↗](name.md)) on a checklist line, rewritten to point at a new name: only those lines' link text
   changes, every other byte stays. Pure (rule 15). → { text, n } */
function relinkText(text, oldName, newName){
  const bom = text.charCodeAt(0) === 0xFEFF ? '\uFEFF' : '', lines = fmLines(bom ? text.slice(1) : text);
  let i0 = 0;
  if (lines.length && /^---[ \t]*$/.test(lines[0][0])){ for (let i = 1; i < lines.length; i++) if (/^---[ \t]*$/.test(lines[i][0])){ i0 = i + 1; break; } }
  let n = 0;
  for (let i = i0; i < lines.length; i++){
    const l = lines[i][0]; if (!CK_RE.test(l)) continue;
    const m = l.match(LINK_RE); if (!m) continue;
    let f; try { f = decodeURIComponent(m[1]); } catch { f = m[1]; }
    if (f.toLowerCase() !== oldName.toLowerCase()) continue;
    const at = m.index + m[0].lastIndexOf('(' + m[1] + ')') + 1;
    lines[i][0] = l.slice(0, at) + linkTo(newName) + l.slice(at + m[1].length); n++;
  }
  return { text: bom + lines.map(l => l[0] + l[1]).join(''), n };
}
async function renameFile(t){
  const to = renameTarget(t); if (!to) return;
  const from = t.file, oldName = baseName(from), dir = dirOf(from);
  busy(1);
  try { await moveFile(t, dir, baseName(to).replace(/\.md$/i, '')); }
  catch (e){ busy(-1);
    if (e instanceof ConflictError){ toast('The file changed elsewhere: it was not renamed. Try again once it has reloaded.'); poll(true); return; }
    return storeError(e, 'rename'); }
  busy(-1);
  if (S.editing === t.id) $('#d-file').textContent = t.file;
  render();
  /* then the demote links in the same folder (the archived file sits in its target's folder), each a second write */
  const newName = baseName(t.file), failed = [];
  for (const x of all().filter(x => x !== t && !x.isNew && x.raw && x.list === t.list)){
    const r = relinkText(x.raw, oldName, newName); if (!r.n) continue;
    const before = x.body; x.body = parseTask(x.file, r.text, x.version).body;
    if (S.editing === x.id && isDirty()){ x.body = before; failed.push(x); continue; }
    if (!(await saveTask(x, { text: r.text, conflict: 'throw' }).catch(() => false))){ x.body = before; failed.push(x); }
    else if (S.editing === x.id) fillDrawer(x);
  }
  toast(failed.length ? `Renamed to ${newName}, but the link in “${failed[0].title}” wasn't updated: Promote still finds the archived task.` : `Renamed to ${newName}`);
}
document.addEventListener('keydown', e => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's' && S.editing){ e.preventDefault(); if (isDirty()) saveDrawer(); }
  else if (e.key === 'Escape'){ if (S.rpkCancel) S.rpkCancel(); else if ($('#modal-bg').classList.contains('on')) { if (!S.modalNoDismiss) closeModal(); } else if ($('#pop').classList.contains('on')) $('#pop').classList.remove('on'); else if (S.editing) closeDrawer(); }
});
window.addEventListener('beforeunload', e => { if (!S.redirecting && isDirty()){ e.preventDefault(); e.returnValue = ''; } });
