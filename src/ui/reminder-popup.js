/* ---------------- R2-22: the in-app reminder popup (any device, while HTA is open) ----------------
   Every 10 s: entries whose time has come, on open/active tasks, not yet shown on this device. localStorage
   todo.remindSeen = { "<scope>|<task id>|<entry>": { at, tab } } keeps another tab (or a reload) from showing it again;
   a short claim-then-check stops two tabs racing. A shown, unanswered reminder stays in the file; the date popup offers
   Answer… for it (R3-4). Every answer goes to the task file (remindAnswer), repeating tasks included (R3-1): the rule of a
   relative reminder keeps the schedule. Two reminders of a task at the same minute are one popup. */
const RMD_LATE_LIMIT = 24 * 3600000;                  // a reminder found past pops up late only within a day
const RMD_SEEN = 'todo.remindSeen', TAB_ID = Math.random().toString(36).slice(2, 10);
const rmdRingable = t => (t.status === 'open' || t.status === 'active') && !t.isNew && !t.readonly && !t.dupOf;
const rmdKeyOf = (t, e) => { const p = rmParse(e); return (S.draftScope || 'demo') + '|' + t.id + '|' + p.d + ' ' + p.hm; };
try { localStorage.removeItem('todo.remindSnooze'); } catch {}         // R3-1: format 5's device-only snoozes are gone
function rmdPrune(){
  const seen = ls.get(RMD_SEEN, {}), cut = Date.now() - 30 * 864e5; let n = 0;
  for (const k of Object.keys(seen)) if (!(seen[k]?.at > cut)){ delete seen[k]; n++; }
  if (n) ls.set(RMD_SEEN, seen);
}
S.rmdQueue = [];
async function remindTick(){
  if (!S.store || S.firstFill || S.tooNew || !ls.get('todo.remindPopups', true)) return;      // R3-7: off where HTA Alarms for Windows does the popups
  const now = Date.now(), seen = ls.get(RMD_SEEN, {});
  for (const t of all()){
    if (!rmdRingable(t)) continue;
    for (const e of (t.remind || [])){
      if (!remindTimed(e) || remindMs(e) > now) continue;
      const k = rmdKeyOf(t, e);
      if (now - remindMs(e) > RMD_LATE_LIMIT) continue;                 // older than a day: not popped up any more (HTA Alarms: the same)
      if (seen[k] || S.rmdQueue.some(q => q.k === k)) continue;
      seen[k] = { at:now, tab:TAB_ID }; S.rmdQueue.push({ id:t.id, entry:e, k, claim:true });
    }
  }
  const claimed = S.rmdQueue.filter(q => q.claim);
  if (claimed.length){ const cur = ls.get(RMD_SEEN, {}); for (const q of claimed) if (!cur[q.k]) cur[q.k] = seen[q.k]; ls.set(RMD_SEEN, cur);
    await new Promise(r => setTimeout(r, 150));                         // another tab may have claimed the same entry
    const after = ls.get(RMD_SEEN, {}); S.rmdQueue = S.rmdQueue.filter(q => !q.claim || (after[q.k] && after[q.k].tab === TAB_ID)); S.rmdQueue.forEach(q => delete q.claim); }
  rmdShowNext();
}
setInterval(() => { remindTick().catch(e => console.warn('reminders', e)); }, 10000);
document.addEventListener('visibilitychange', () => { if (!document.hidden) remindTick().catch(() => {}); });
function rmdShowNext(){
  if (S.rmdOpen || $('#modal-bg').classList.contains('on')) return;
  while (S.rmdQueue.length){
    const q = S.rmdQueue.shift(), t = get(q.id);
    if (t && rmdRingable(t) && (t.remind || []).includes(q.entry)) return rmdPopup(t, q.entry, { more:S.rmdQueue.length });
  }
}
function rmdPopup(t, entry, { more = 0 } = {}){
  S.rmdOpen = true;
  const late = Date.now() - remindMs(entry) > 2 * 60000;
  const text = t.remind_text || t.title;
  modal(`<div class="rmd-pop"><button type="button" class="rmd-pop-x" data-a="close" title="Close (answer it later from the task’s date)" aria-label="Close">✕</button>
    <h3>🔔 Reminder${more ? ` <span style="font-weight:400;color:var(--muted)">(+${more} more)</span>` : ''}</h3>
    <p class="rmd-pop-text">${esc(text)}</p>
    <p class="rmd-pop-meta">${t.remind_text ? esc(t.title) + ' · ' : ''}${esc(fname(t.list))}${t.due ? ' · due ' + esc(dueText(t.due)) : ''}</p>
    <p class="rmd-pop-meta">${esc(whenText(remindMs(entry)))}${late ? ' · <span class="rmd-pop-late">late</span>' : ''}</p>
    <div class="rmd-pop-snz"><button data-a="s:10m">Snooze 10 min</button><button data-a="s:1h">1 hour</button><button data-a="s:tomorrow">Tomorrow</button><button data-a="pick">Snooze until…</button></div>
    <div class="btns"><button data-a="open">Open task</button><button data-a="dismiss">Dismiss</button><button class="primary" data-a="done">Done</button></div></div>`,
    async a => {
      if (a === 'done'){                                                     // R3-5: the same Done as the list's checkbox
        const x = get(t.id); if (!x){ closeModal(); S.rmdOpen = false; return; }
        if (S.editing && isDirty()) return toast('Save or close the open editor first.');
        closeModal(); S.rmdOpen = false;
        if (await toggleDone(x)){ if (S.editing === x.id && !isDirty()) closeDrawer(true); rmdShowNext(); }
        else if ((get(t.id)?.remind || []).includes(entry) && !$('#modal-bg').classList.contains('on')) rmdPopup(get(t.id), entry, { more });    // cancelled or not saved: still waiting for an answer
        return;
      }
      if (a === 'close'){ closeModal(); S.rmdOpen = false; return; }        // nothing changes: answer it later from the task's date (R3-4)
      let to = null;
      if (a === 'pick'){ to = await pickWhen(snoozeTo('1h', entry)); if (!remindTimed(to)) return; }   // Cancel: back to the popup
      else if (a.startsWith('s:')) to = snoozeTo(a.slice(2), entry);
      closeModal(); S.rmdOpen = false;
      if (a === 'open'){ openDrawer(t.id); return; }
      await rmdAct(t, entry, to);
      rmdShowNext();
    }, { noDismiss:true });
  const mb = $('#modal-bg'), stop = new MutationObserver(() => { if (!mb.classList.contains('on')){ S.rmdOpen = false; stop.disconnect(); setTimeout(rmdShowNext, 0); } });
  stop.observe(mb, { attributes:true, attributeFilter:['class'] });
}
/* dismiss (to = null) or move (to = the new entry) one reminder */
async function rmdAct(t, entry, to){
  const r = await remindEdit(t, list => remindAnswer(list, entry, to));
  if (r === 'gone'){ toast('That reminder was already changed elsewhere.'); return false; }
  if (r) toast(to ? `Reminder moved to ${whenText(remindMs(to))}` : 'Reminder dismissed');
  return r;
}
/* Change a task's reminders with the line-level edit (only the remind line changes, like HTA Alarms). If the file
   changed elsewhere, re-read it and try once more; if the entry is gone by then, there's nothing to do. → true |
   false | 'gone' */
async function remindEdit(t0, edit){
  const id = t0.id;
  for (let attempt = 0; attempt < 2; attempt++){
    const t = get(id) || t0, list = edit([...(t.remind || [])]);
    if (!list) return 'gone';
    const text = t.raw != null ? remindPatch(t.raw, list) : null;
    if (t.raw != null && text == null){                // the remind line is in a form only a person should change (like HTA Alarms' REFUSED)
      toast('This reminder is written in a form HTA can\'t change safely. Open the task and fix the Remind line.'); return false; }
    const before = { remind:t.remind, version:t.version };
    t.remind = list;
    const ok = await saveTask(t, { text: text ?? undefined, conflict:'throw' }).catch(e => e);
    if (ok === true){
      const p = parseTask(t.file, t.raw, t.version); p.id = t.id;
      if (S.editing === t.id && isDirty()){
        p.diskChanged = true; $('#d-banner').classList.add('on'); S.tasks.set(t.id, p);
        if (JSON.stringify(S.rmdList || []) === JSON.stringify(before.remind || [])){ S.rmdList = [...p.remind]; rmdRender(); }   // reminders untouched in the editor: show the change, so Save can't bring a dismissed one back
      }
      else { S.tasks.set(t.id, p); if (S.editing === t.id) fillDrawer(p); }
      render(); pokeAlarms(true); return true;
    }
    t.remind = before.remind;
    if (ok instanceof ConflictError && attempt === 0){ try { await reloadOne(t); continue; } catch (e){ if (e instanceof NotFoundError) return 'gone'; storeError(e, 'reminder'); return false; } }
    if (ok instanceof ConflictError){ toast('That task keeps changing elsewhere — try again.'); return false; }
    if (ok instanceof Error) storeError(ok, 'reminder');
    render(); return false;
  }
  return false;
}

