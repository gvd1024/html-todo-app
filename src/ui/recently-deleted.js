/* R2-8 restore follow-up: how trash entries hang together, by task id and parent: (not by when they were deleted).
   Only deleted entries count (a replaced version's task still exists); for an id in the trash twice, the newest wins.
   tree(e) = its trashed subtasks at every level, top level first (a parent always comes back before its subtasks); shown(e) = the
   same as an indented tree for the dialog;
   a task that's already back is skipped, but its own trashed subtasks are still found. ancestors(e) = the chain of
   trashed parents above it, up to the first one that exists, topmost first. A loop of parent ids stops. */
function trashKin(entries){
  const byId = new Map();
  for (const e of entries) if (e.meta.reason !== 'replaced' && e.meta.id && !byId.has(e.meta.id)) byId.set(e.meta.id, e);
  const kidsOf = new Map();
  for (const e of byId.values()){ const p = e.meta.parent; if (p){ if (!kidsOf.has(p)) kidsOf.set(p, []); kidsOf.get(p).push(e); } }
  const tree = root => {
    const out = [], seen = new Set([root.meta.id]); let level = [root.meta.id], depth = 0;
    while (level.length){ depth++; const next = [];
      for (const id of level) for (const k of kidsOf.get(id) || []){
        if (seen.has(k.meta.id)) continue; seen.add(k.meta.id); next.push(k.meta.id);
        if (!S.tasks.has(k.meta.id)) out.push({ e:k, depth });
      }
      level = next; }
    return out;
  };
  const shown = root => {                       // the same entries for showing: as a tree, each task followed by its subtasks
    const out = [], seen = new Set([root.meta.id]);
    const walk = (id, depth) => { for (const k of kidsOf.get(id) || []){ if (seen.has(k.meta.id)) continue; seen.add(k.meta.id);
      if (!S.tasks.has(k.meta.id)) out.push({ e:k, depth }); walk(k.meta.id, depth + 1); } };
    walk(root.meta.id, 1); return out;
  };
  const ancestors = e => {
    const out = [], seen = new Set([e.meta.id]); let p = e.meta.parent;
    while (p && !S.tasks.has(p) && byId.has(p) && !seen.has(p)){ seen.add(p); const a = byId.get(p); out.unshift(a); p = a.meta.parent; }
    return out;
  };
  const counts = e => e.meta.reason !== 'replaced' && e.meta.id && byId.get(e.meta.id) === e;   // has kin worth asking about
  return { tree, shown, ancestors, counts };
}

/* R2-8 Deleted A: ⋯ → Recently deleted. Every trash entry, due-dated ones first (they matter most), each newest first;
   Restore puts the file back where it was. Full screen on a phone. */
async function recentlyDeleted(){
  if (!S.store) return;
  const opts = { sheet:true, full:IS_PHONE };
  const shell = body => `<h3>Recently deleted</h3><p class="rd-note">Deleted tasks and replaced versions, kept in the task folder's hidden <code>${TRASH}</code> folder (on every device). Nothing is emptied automatically.</p>
    <div id="rd-list">${body}</div><div class="btns"><button data-a="close">Close</button></div>`;
  let entries = [];
  const draw = () => {
    if (!$('#rd-list')) return;
    const due = entries.filter(e => e.meta.due), rest = entries.filter(e => !e.meta.due), kin = trashKin(entries);
    const item = (e, i) => { const m = e.meta, by = m.by === 'elsewhere', n = kin.counts(e) ? kin.tree(e).length : 0;
      const what = m.reason === 'replaced' ? (by ? 'Replaced: the other version, overwritten' : 'Replaced: your version, not used') : 'Deleted';
      return `<div class="rd-item${m.due ? ' rd-due' : ''}"><div class="rd-body"><div class="rd-ttl">${esc(m.title || baseName(m.path || e.md.path))}</div>
        ${m.due ? `<div class="rd-duev">Due ${esc(dueText(m.due))}</div>` : ''}
        ${n ? `<div class="rd-kids">+ ${n} subtask${n > 1 ? 's' : ''}</div>` : ''}
        <div class="rd-meta">${esc(what)}${m.device ? ` on ${esc(m.device)}` : ''}${m.deletedAt ? ` · ${esc(whenText(Date.parse(m.deletedAt)))}` : ''} · <code>${esc(m.path || '')}</code></div></div>
        <button data-a="r:${i}">Restore</button></div>`; };
    const idx = e => entries.indexOf(e);
    $('#rd-list').innerHTML = !entries.length ? '<p class="rd-note">Nothing here.</p>' :
      (due.length ? `<div class="group-head" style="width:auto;padding-left:0">With a due date · ${due.length}</div>` + due.map(e => item(e, idx(e))).join('') : '') +
      (rest.length ? `<div class="group-head" style="width:auto;padding-left:0">${due.length ? 'Others' : 'All'} · ${rest.length}</div>` + rest.map(e => item(e, idx(e))).join('') : '');
  };
  const load = async () => { try { entries = await trashEntries(); draw(); }
    catch (e){ if ($('#rd-list')) $('#rd-list').innerHTML = `<p class="rd-note">Couldn't read the trash: ${esc(e.message)}</p>`; storeError(e, 'reading the trash'); } };
  const ask = html => new Promise(res => modal(html, res, opts));
  const ttl = e => e.meta.title || baseName(e.meta.path || e.md.path);
  /* R2-8 restore follow-up. Q2: its parent is in the trash too → restore that chain first? Q1: it has trashed subtasks
     (every level, including ones deleted separately earlier, marked so) → Restore all / Only this task. */
  const restoreFlow = async e => {
    const kin = trashKin(entries), asks = kin.counts(e);
    const ups = asks ? kin.ancestors(e) : [];
    let withUps = false;
    if (ups.length){
      const dad = ups[ups.length - 1], more = ups.length - 1;          // its direct parent, then the chain above it
      const a = await ask(`<h3>Restore its parent too?</h3><p>Its parent <b>${esc(ttl(dad))}</b> is also in Recently deleted${more ? ` (and ${more} task${more > 1 ? 's' : ''} above it)` : ''} — restore ${more ? 'them' : 'it'} too?</p>
        <p class="rd-note">Without ${more ? 'them' : 'it'}, <b>${esc(ttl(e))}</b> comes back without its parent.</p>
        <div class="btns"><button data-a="cancel">Cancel</button><button data-a="only">Only this task</button><button class="primary" data-a="up">Restore ${more ? 'them' : 'parent'} too</button></div>`);
      if (a !== 'only' && a !== 'up') return;
      withUps = a === 'up';
    }
    const subs = asks ? kin.tree(e) : [];
    let withSubs = false;
    if (subs.length){
      const MAX = 10, levels = Math.max(...subs.map(s => s.depth)) + 1, at = Date.parse(e.meta.deletedAt || '');
      const earlier = s => { const w = Date.parse(s.e.meta.deletedAt || ''); return at && w && Math.abs(at - w) > 60000; };
      const li = s => `<li style="margin-left:${(s.depth - 1) * 14}px">${esc(ttl(s.e))}${s.e.meta.due ? ` <span class="dl-sdue">· due ${esc(dueText(s.e.meta.due))}</span>` : ''}${earlier(s) ? ' <span class="rd-meta">· deleted separately</span>' : ''}</li>`;
      const a = await ask(`<h3>Restore its subtasks too?</h3><p>Restore <b>${esc(ttl(e))}</b> and its ${subs.length} subtask${subs.length > 1 ? 's' : ''}${levels > 2 ? ` (${levels} levels)` : ''}?</p>
        <ul class="dl-subs">${kin.shown(e).slice(0, MAX).map(li).join('')}${subs.length > MAX ? `<li class="dl-more">and ${subs.length - MAX} more</li>` : ''}</ul>
        <div class="btns"><button data-a="cancel">Cancel</button><button data-a="only">Only this task</button><button class="primary" data-a="all">Restore all</button></div>`);
      if (a !== 'only' && a !== 'all') return;
      withSubs = a === 'all';
    }
    const plan = [...(withUps ? ups : []), e, ...(withSubs ? subs.map(s => s.e) : [])], done = [];
    modal(shell('<p class="rd-note">Restoring…</p>'), () => {}, opts);
    busy(1);
    try {
      for (const x of plan){
        if (plan.length > 1) toast(`Restoring ${done.length + 1} of ${plan.length}…`);
        done.push({ file: await trashRestore(x), x });
      }
    } catch (err){ storeError(err, 'restore'); }
    finally { busy(-1); syncLists(); render(); }
    if (!done.length) return;
    const left = plan.length - done.length, renamed = done.filter(d => d.file !== d.x.meta.path);
    toast(left ? `Restored ${done.length} of ${plan.length} — ${left} ${left > 1 ? 'are' : 'is'} still in Recently deleted.`
      : plan.length > 1 ? `Restored ${plan.length} tasks${renamed.length ? ` (${renamed.length} under a new name — the name was taken)` : ''}`
      : renamed.length ? `Restored as ${done[0].file} (the name was taken)` : `Restored “${ttl(e)}”`);
    showUndo(done.length > 1 ? `Restored “${ttl(done[0].x)}” and ${done.length - 1} more` : `Restored “${ttl(e)}”`, async () => {
      busy(1);                                  // one Undo for the whole restore: deleted again (back to the trash), subtasks first
      try { for (const d of [...done].reverse()){ const t = all().find(x => x.file === d.file); if (t) await removeTask(t); } }
      finally { busy(-1); syncLists(); render(); }
    }, 15000);
  };
  const open = () => modal(shell('<p class="rd-note">Loading…</p>'), async a => {
    if (a === 'close') return closeModal();
    if (!a.startsWith('r:')) return;
    const e = entries[+a.slice(2)]; if (!e || e.busy) return; e.busy = true;
    try { await restoreFlow(e); } finally { e.busy = false; }
    open(); await load();
  }, opts);
  open(); await load();
}
