/* ---------------- checklist items: parse / promote ---------------- */
// Top-level checkbox items in a body, each with its nested block (more-indented lines that follow).
function checklistBlocks(md){
  const lines = md.split('\n'); const out = [];
  for (let i = 0; i < lines.length; i++){
    const m = lines[i].match(CK_RE); if (!m || m[1].length !== 0) continue;
    let j = i + 1; const nested = [];
    while (j < lines.length){
      const l = lines[j];
      if (l.trim() === ''){ // blank line belongs to the block only if an indented line follows
        let k = j + 1; while (k < lines.length && lines[k].trim() === '') k++;
        if (k < lines.length && /^\s+\S/.test(lines[k])){ for (; j < k; j++) nested.push(''); continue; } break;
      }
      if (/^\s+\S/.test(l)){ nested.push(l); j++; } else break;
    }
    out.push({ start:i, end:j, checked: m[2] !== ' ', text: m[3], nested });
  }
  return out;
}
let ckTimer = null;
function scheduleChecklist(){ clearTimeout(ckTimer); ckTimer = setTimeout(renderChecklist, 250); }
function renderChecklist(){
  if (!S.editing || !S.editor) return;
  const blocks = checklistBlocks(S.editor.getMarkdown());
  $('#d-checklist').style.display = blocks.length ? '' : 'none';
  $('#d-checklist').innerHTML = `<h4>Checklist items — promote one to its own task file</h4>` + blocks.map((b, i) =>
    `<div class="ck-item ${b.checked?'checked':''}"><span>${esc(stripInline(b.text).title)}</span>${linkedFile(b.text) ? '<span class="chip" style="flex:0">archived file</span>' : ''}<button data-i="${i}">↑ Promote</button></div>`).join('');
}
$('#d-checklist').addEventListener('click', e => { const b = e.target.closest('button[data-i]'); if (b) promote(+b.dataset.i); });
const LINK_RE = /\s*\[[^\]]*\]\(([^)\s]+\.md)\)/;
function linkedFile(text){ const m = text.match(LINK_RE); if (!m) return null; try { return decodeURIComponent(m[1]); } catch { return m[1]; } }
function linkTo(path){ return path.split('/').map(encodeURIComponent).join('/'); }   // S-11: encode each path segment
function stripInline(text){
  let due = '', tags = [];
  let s = text.replace(LINK_RE, '');
  s = s.replace(/\s*📅\s*(\d{4}-\d{2}-\d{2})/, (_, d) => { due = d; return ''; });
  s = s.replace(/(^|\s)#([\w-]+)/g, (_, sp, tag) => { tags.push(tag); return ''; });
  return { title: s.replace(/\*\*/g,'').trim() || 'Untitled', due, tags };
}
function dedent(lines){
  const ind = Math.min(...lines.filter(l => l.trim()).map(l => l.match(/^\s*/)[0].length));
  return lines.map(l => l.slice(Number.isFinite(ind) ? ind : 0));
}
async function promote(i){
  const p = get(S.editing); const md = S.editor.getMarkdown(); const blocks = checklistBlocks(md); const b = blocks[i]; if (!b) return;
  const info = stripInline(b.text); const nestedMd = dedent(b.nested).join('\n').trim();
  const file = linkedFile(b.text);
  const archived = file && (byFile(joinPath(p.list, file)) || byFile(file) || all().find(x => x.demoted_into === p.id && baseName(x.file).toLowerCase() === baseName(file).toLowerCase())
    || all().find(x => x.demoted_into === p.id && x.status === 'archived' && x.title === info.title));      // R2-32: renamed, and its link couldn't be updated
  let t;
  if (archived){
    t = archived; t.status = b.checked ? 'done' : 'open'; t.demoted_into = '';
    if (nestedMd) t.body = normBody(nestedMd);           // nested copy is the most recent edit
    if (info.due) t.due = info.due; if (info.tags.length) t.collections = [...new Set([...t.collections, ...info.tags])];
  } else {
    t = { file:'', version:null, id:newId(), title:info.title, status: b.checked ? 'done' : 'open', prefix:'', list:p.list, collections:info.tags,
      parent:p.id, order:0, due:info.due, completed:'', demoted_into:'', body:normBody(nestedMd), extra:{}, unknown:[], isNew:true };
  }
  t.parent = p.id; t.list = p.list; t.order = nextOrder(kids(p.id).filter(k => k.id !== t.id));
  const lines = md.split('\n'); lines.splice(b.start, b.end - b.start);
  S.editor.setMarkdown(lines.join('\n').replace(/\n{3,}/g, '\n\n'), false);
  if (!S.tasks.has(t.id)) S.tasks.set(t.id, t);
  if (await saveTask(t)){ await saveDrawer(); toast(archived ? `Restored “${t.title}” from its archived file` : `Promoted “${t.title}” to ${t.file}`); }
  if (!S.expanded.has(p.id)){ S.expanded.add(p.id); persistExpanded(); }
  render();
}

/* ---------------- demote ---------------- */
function demoteLines(t, o, indent){
  const box = `${indent}- [${t.status === 'done' ? 'x' : ' '}] ${t.title.replace(/\n/g,' ')}`;
  let line = box;
  if (o.level >= 2){ if (t.due) line += ` 📅 ${t.due}`; for (const c of t.collections) line += ` #${c.replace(/\s+/g,'-')}`; }
  if (o.keep) line += ` [↗](${linkTo(baseName(t.file))})`;     // R2-5: the kept file moves into the target's folder, so the link is a name there
  const out = [line];
  if (o.level >= 3){
    const body = (t.body || '').trim();
    if (body) for (const l of body.split('\n')) out.push(l.trim() ? indent + '  ' + l.replace(/^(#{1,6})\s+(.*)$/, '**$2**') : '');
  }
  if (o.kids === 'demote') for (const c of kids(t.id)) out.push(...demoteLines(c, o, indent + '  '));
  return out;
}
function demoteDialog(t){
  const blocked = new Set([t.id, ...descendants(t.id).map(d => d.id)]);
  const targets = all().filter(x => !blocked.has(x.id) && x.status !== 'archived' && !x.isNew).sort((a,b) => a.list.localeCompare(b.list) || byOrder(a,b));
  if (!targets.length) return toast('No other task to demote into.');
  const defTarget = hasParent(t) ? t.parent : (targets.find(x => x.list === t.list && !hasParent(x)) || targets[0]).id;
  const nk = descendants(t.id).length;
  modal(`<h3>Demote “${esc(t.title)}” to a checklist item</h3>
    <label style="font-size:12px;color:var(--muted)">Into task</label>
    <select id="m-target">${targets.map(x => `<option value="${esc(x.id)}" ${x.id===defTarget?'selected':''}>${esc(fname(x.list))} › ${esc(x.title)}</option>`).join('')}</select>
    <fieldset class="opts"><legend>What to carry into the checklist line</legend>
      <label><input type="radio" name="lvl" value="1"> <span><b>Title only</b> — fastest; notes and fields are dropped from the line.</span></label>
      <label><input type="radio" name="lvl" value="2"> <span><b>Title + details</b> — due date and tags inline (<code>📅 2026-10-20 #rental</code>).</span></label>
      <label><input type="radio" name="lvl" value="3" checked> <span><b>Title + details + notes</b> — the task's Markdown body is nested under the checkbox (headings become bold).</span></label>
    </fieldset>
    <fieldset class="opts"><legend>The original file</legend>
      <label><input type="checkbox" id="m-keep" checked> <span><b>Keep it, archived</b> — status becomes <code>archived</code>, <code>demoted_into</code> points at the target, and the checkbox links to it. “Promote” later restores every field. Uncheck to delete the file.</span></label>
      <div class="dm-warn" id="m-duewarn"></div>
    </fieldset>
    ${nk ? `<fieldset class="opts"><legend>Its ${nk} subtask(s)</legend>
      <label><input type="radio" name="kids" value="move" checked> <span>Move them under the target as real tasks</span></label>
      <label><input type="radio" name="kids" value="demote"> <span>Demote them too, as nested checkboxes</span></label></fieldset>` : ''}
    <div style="font-size:12px;color:var(--muted)">Will be appended to the target's notes:</div><pre id="m-preview"></pre>
    <div class="btns"><button data-a="cancel">Cancel</button><button class="primary" data-a="ok">Demote</button></div>`,
    async a => { if (a !== 'ok') return closeModal(); const o = opts(); closeModal(); await doDemote(t, get(o.target), o); });
  const opts = () => ({ target: $('#m-target').value, level: +document.querySelector('input[name=lvl]:checked').value,
    keep: $('#m-keep').checked, kids: document.querySelector('input[name=kids]:checked')?.value || 'move' });
  /* R2-8 Deleted C: a due-dated task (or a due-dated subtask demoted with it) is always kept, archived and restorable */
  const guard = () => { const due = demoteDue(t, opts().kids), k = $('#m-keep');
    if (due.length){ k.checked = true; k.disabled = true; } else k.disabled = false;
    $('#m-duewarn').innerHTML = due.slice(0, 5).map(x => `<p>${x === t ? 'This task is' : `“${esc(x.title)}” is`} due <b>${esc(dueText(x.due))}</b> — it will leave the Today view.</p>`).join('') +
      (due.length > 5 ? `<p>…and ${due.length - 5} more due-dated subtasks.</p>` : '') + (due.length ? '<p class="dm-kept">So the file is kept (archived), and Promote brings it back.</p>' : ''); };
  const prev = () => { guard(); $('#m-preview').textContent = demoteLines(t, opts(), '').join('\n'); };
  $('#modal').addEventListener('input', prev); prev();
}
function demoteDue(t, kids){ return [t, ...(kids === 'demote' ? descendants(t.id) : [])].filter(x => x.due); }
async function doDemote(t, target, o){
  if (!target) return;
  if (demoteDue(t, o.kids).length) o.keep = true;              // R2-8 Deleted C: never delete a due-dated task by demoting it
  const tree = o.kids === 'demote' ? descendants(t.id) : [];
  const lines = demoteLines(t, o, '');
  const changed = [];
  // 1) append to the target's body
  const body = (target.body || '').replace(/\s+$/, '');
  const last = body.split('\n').pop();
  const sep = body ? ((CK_RE.test(last) || /^\s+\S/.test(last)) ? '\n' : '\n\n') : '';
  target.body = normBody(body + sep + lines.join('\n'));
  changed.push(target);
  // 2) subtasks not demoted move under the target
  if (o.kids !== 'demote') for (const c of kids(t.id)){ c.order = nextOrder(kids(target.id)); c.parent = target.id; c.list = target.list;
    changed.push(c); for (const d of descendants(c.id)){ d.list = target.list; changed.push(d); } }
  // 3) the demoted task(s): archive or delete
  const gone = [t, ...tree];
  if (o.keep){ for (const g of gone){ g.status = 'archived'; g.demoted_into = target.id; if (g === t) g.parent = target.id; g.list = target.list; changed.push(g); } }   // T2-5: a subtask's list = its parent's
  if (!(await saveMany(changed))) { toast('Demote stopped — nothing was deleted.'); render(); return; }
  if (!o.keep) for (const g of gone) await removeTask(g);
  if (S.editing === t.id || tree.some(d => d.id === S.editing)) closeDrawer(true);
  if (S.editing === target.id) fillDrawer(target);
  toast(`Demoted into “${target.title}”`); render();
}

