/* ---------------- watching for outside edits (S-4) ---------------- */
let pollTimer = null, polling = false;
function schedulePoll(){ clearTimeout(pollTimer); pollTimer = setTimeout(async () => { await poll(); schedulePoll(); }, POLL_MS); }
/* T1-7: when the date changes (an app left open overnight), redraw so Today / Overdue / "Today" chips use the new date */
function newDayCheck(){ if (S.renderDay && S.renderDay !== today() && !S.moving) render(); }
setInterval(newDayCheck, 60000);
document.addEventListener('visibilitychange', () => { if (!document.hidden) newDayCheck(); });
/* R2-5 decision 11: a folder that disappears outside the app. Its tasks showing up together in another folder means it
   was renamed (or moved); otherwise it was deleted — say which tasks went, due-dated ones first, and where to restore. */
function folderSnap(){ const m = new Map(); for (const t of all()) if (t.list && !t.isNew) m.set(t.id, { list:t.list, title:t.title, due:t.due }); return { tasks:m, lists:[...S.lists] }; }
function folderGone(before){
  for (const l of before.lists){
    if (!l || S.lists.includes(l)) continue;
    const was = [...before.tasks].filter(([, x]) => x.list === l); if (!was.length) continue;
    const now = was.map(([id]) => get(id)).filter(Boolean), to = [...new Set(now.map(x => x.list))];
    if (now.length === was.length && to.length === 1 && to[0] !== l){
      S.lists = S.lists.map(x => x === l ? to[0] : x).filter((x, i, a) => a.indexOf(x) === i);
      if (S.list === l){ S.list = to[0]; ls.set('todo.list', to[0]); }
      saveConfig(); render(); toast(`The folder “${l}” was renamed to “${fname(to[0])}” outside the app.`); continue;
    }
    const gone = was.filter(([id]) => !get(id)).map(([, x]) => x).sort((a, b) => (b.due ? 1 : 0) - (a.due ? 1 : 0));
    if (!gone.length) continue;
    const dated = gone.filter(x => x.due).length;
    logDevice(`folder "${l}" disappeared (${gone.length} tasks)`);
    modal(`<h3>The folder “${esc(l)}” is gone</h3><p>It was deleted or moved outside the app, with <b>${gone.length} task${gone.length > 1 ? 's' : ''}</b>${dated ? ` (${dated} with a due date)` : ''}:</p>
      <ul class="dl-subs">${gone.slice(0, 10).map(x => `<li>${esc(x.title)}${x.due ? ` <span class="dl-sdue">· due ${esc(dueText(x.due))}</span>` : ''}</li>`).join('')}${gone.length > 10 ? `<li class="dl-more">and ${gone.length - 10} more</li>` : ''}</ul>
      <p style="font-size:13px;color:var(--muted)">${S.store?.kind === 'onedrive' ? 'To get it back: OneDrive → Recycle bin (on the web or in the OneDrive app) → restore the folder. It comes back here on its own.' : 'To get it back: restore the folder from the Recycle Bin (Windows) and it comes back here on its own.'}</p>
      <div class="btns"><button class="primary" data-a="ok">OK</button></div>`, () => closeModal());
  }
}
async function poll(force){
  if (!S.store || polling || document.hidden || S.moving || (!force && S.busy)) return;   // never redraw mid-drag
  polling = true; S.syncing = true; setStat();
  try {
    const ch = await S.store.changes();
    S.offline = false; S.folderGone = false;
    const before = folderSnap();
    if (ch && ch.length) await applyChanges(ch);
    const was = S.lists.join('\n'); syncLists(); if (S.lists.join('\n') !== was) render();   // R2-5: a folder made, renamed or deleted elsewhere (no task changed)
    folderGone(before);
  } catch (e){
    if (e instanceof OfflineError){ S.offline = true; }
    else if (e instanceof AuthError){ reauth(); }
    else if (e instanceof FolderGone){ if (!S.folderGone){ S.folderGone = true; logNote('task folder: deleted'); toast(e.message, 12000); } folderGoneAsk(e); }     // the list stays on screen; saving says the same
    else console.warn('poll', e);
  } finally { polling = false; S.syncing = false; setStat(); }
}
document.addEventListener('visibilitychange', () => { if (!document.hidden) poll(); });
async function applyChanges(ch){
  if (ch.some(c => c.resync)){                      // change feed was reset: reload everything (unless mid-edit)
    if (isDirty()) return;
    const keep = S.editing; await loadAll(); if (keep && get(keep)) fillDrawer(get(keep)); return;
  }
  let changed = false;
  const seen = new Set();
  /* deletions first: a file moved outside the app (Explorer, local folder or work OneDrive's listing) arrives as
     "new at B" + "gone from A". Seen in the other order, the new file looked like a second file with the same id (⚠,
     id renamed), and the deletion then dropped the real id, so its subtasks lost their parent (2026-11-11, W6). */
  ch = [...ch.filter(c => c.deleted), ...ch.filter(c => !c.deleted)];
  for (const c of ch){
    const key = c.path.toLowerCase(); if (seen.has(key)) continue; seen.add(key);     // bursts → one reload
    if (c.path === CONFIG_FILE){
      if (!c.deleted && c.version !== S.cfgVersion){ try { await mergeConfigFromDisk(); changed = true; } catch {} }
      continue;
    }
    if (!isTaskPath(c.path)) continue;
    const t = byFile(c.path);
    let fresh = null;
    if (c.deleted){
      if (!t) continue;
      try { fresh = await S.store.read(c.path); }                  // confirm before treating as deleted
      catch (e){ if (e instanceof NotFoundError){
          if (S.editing === t.id){ t.diskChanged = true; $('#d-banner').classList.add('on'); }
          else { S.tasks.delete(t.id); healTwin(t.id); changed = true; }
          continue; } throw e; }
    }
    if (t && t.version === (fresh ? fresh.version : c.version)) continue;      // our own write, or no real change
    if (t && S.editing === t.id && isDirty()){ if (!t.diskChanged){ t.diskChanged = true; $('#d-banner').classList.add('on'); } continue; }
    try {
      const r = fresh || await S.store.read(c.path);
      if (t && t.version === r.version) continue;
      const p = parseTask(c.path, r.text, r.version);
      if (t){ p.id = t.id; S.tasks.set(t.id, p); if (S.editing === t.id) fillDrawer(p); }
      else addParsed(S.tasks, p);
      changed = true;
    } catch (e){ if (!(e instanceof NotFoundError)) throw e; }
  }
  if (changed){ syncLists(); render(); }
}

