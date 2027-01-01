async function reloadOne(t){
  const { text, version } = await S.store.read(t.file);
  const fresh = parseTask(t.file, text, version); fresh.id = t.id; S.tasks.set(t.id, fresh); return fresh;
}
function conflictCopyName(t){
  const base = t.file.replace(/\.md$/i, ''); const stem = `${base} (conflict ${DEVICE} ${today()})`;
  let n = 1, f = stem + '.md'; const used = new Set(all().map(x => (x.file||'').toLowerCase()));
  while (used.has(f.toLowerCase())) f = `${stem}-${++n}.md`;
  return f;
}
/* R2-8 Overwritten A: what differs between my version and theirs — due date first, then the other fields, then notes */
const DIFF_FIELDS = [['due', 'Due date'], ['title', 'Title'], ['status', 'Status'], ['list', 'List'], ['prefix', 'Prefix'], ['repeat', 'Repeat'], ['remind', 'Reminders'], ['remind_text', 'Reminder text'], ['collections', 'Tags']];
function diffVal(t, k){ return k === 'remind' ? remindNorm(t.remind).join(', ') : k === 'collections' ? t.collections.join(', ') : k === 'prefix' ? prefixOf(t) : k === 'due' ? (t.due ? dueText(t.due) + (isYmd(t.due) ? ` (${t.due})` : '') : '') : String(t[k] || ''); }
function taskDiff(mine, theirs){
  const rows = DIFF_FIELDS.filter(([k]) => diffVal(mine, k) !== diffVal(theirs, k)).map(([k, name]) => ({ k, name, a:diffVal(mine, k), b:diffVal(theirs, k) }));
  const trim = s => (s || '').replace(/\s+$/, '').replace(/^\n/, ''), ma = trim(mine.body), tb = trim(theirs.body);
  if (ma !== tb){
    const la = ma ? ma.split('\n') : [], lb = tb ? tb.split('\n') : []; let i = 0; while (i < la.length && i < lb.length && la[i] === lb[i]) i++;
    const cut = s => s == null ? '(nothing)' : s.length > 60 ? s.slice(0, 60) + '…' : s || '(blank line)';
    rows.push({ k:'notes', name:'Notes', a:`changed — ${la.length} line${la.length === 1 ? '' : 's'}; first difference: ${cut(la[i])}`, b:`${lb.length} line${lb.length === 1 ? '' : 's'}; there: ${cut(lb[i])}` });
  }
  return rows;
}
const whenText = ms => { if (!ms) return ''; const d = new Date(ms); return isNaN(d) ? '' : d.toLocaleString(undefined, { weekday:'short', day:'numeric', month:'short', hour:'2-digit', minute:'2-digit' }); };
function diffHTML(t, theirs, gone){
  if (gone) return `<div class="cf-diff"><p class="cf-gone"><b>Their side: the file was deleted</b> (on another device, by Claude, or in the folder). <b>Use their version</b> accepts the delete; your version is kept in Recently deleted.</p></div>`;
  if (!theirs) return '';
  const rows = taskDiff(t, theirs.task), mineAt = t.editedAt || Date.now();
  const newer = theirs.modified ? (theirs.modified > mineAt ? 'theirs' : 'yours') : '';
  const src = `<p class="cf-src"><b>Theirs:</b> ${theirs.modified ? `saved ${esc(whenText(theirs.modified))}` : 'the version in the folder now'}${theirs.by ? ` by ${esc(theirs.by)}` : ''}${newer === 'theirs' ? ' · <b>newer</b>' : ''}<br>
    <b>Yours:</b> edited on this ${esc(DEVICE.toLowerCase())} ${esc(whenText(mineAt))}${newer === 'yours' ? ' · <b>newer</b>' : ''}</p>`;
  return `<div class="cf-diff">${src}${rows.length ? rows.map(r => `<div class="cf-row${r.k === 'due' ? ' cf-due' : ''}"><div class="cf-k">${esc(r.name)}</div>
      <div class="cf-v"><span class="cf-lbl">Yours</span>${esc(r.a) || '<i>none</i>'}</div><div class="cf-v"><span class="cf-lbl">Theirs</span>${esc(r.b) || '<i>none</i>'}</div></div>`).join('')
    : '<p class="cf-same">No difference in the fields or notes.</p>'}</div>`;
}
async function conflictDialog(t){
  S.conflict = true; setStat();
  let theirs = null, gone = false;                     // read their current version for the comparison (R2-8 Overwritten A)
  try { const r = await S.store.read(t.file); theirs = { ...r, task:parseTask(t.file, r.text, r.version) }; }
  catch (e){ if (e instanceof NotFoundError) gone = true; else console.warn('conflict: their version unreadable', e); }
  return new Promise(resolve => {
    const done = v => { S.conflict = false; setStat(); resolve(v); };
    const keepMine = async () => { try { await trashPut(t.file, serializeTask(t), { reason:'replaced', by:'this device', id:t.id, title:t.title, due:t.due, parent:t.parent }); return true; }
      catch (e){ storeError(e, 'keeping a copy of your version'); return false; } };
    modal(`<h3>Changed elsewhere</h3><p><b>${esc(t.title)}</b> (<code>${esc(t.file)}</code>) was changed or removed by something else — Claude, another device, or a sync — since this page loaded it.</p>
      ${diffHTML(t, theirs, gone)}
      <p style="font-size:13px;color:var(--muted)"><b>Keep both</b> saves your version as a separate copy, so nothing is lost. The other two keep the version they replace in <b>Recently deleted</b>.</p>
      <div class="btns cf-btns"><button data-a="reload">Use their version</button><button data-a="over">Overwrite with mine</button><button class="primary" data-a="both">Keep both</button></div>`,
      async a => {
        closeModal();
        if (a === 'over'){                              // R2-8 Overwritten B: their current text goes to the trash first
          let cur = null;
          try { cur = await S.store.read(t.file); } catch (e){ if (!(e instanceof NotFoundError)){ storeError(e, 'overwrite'); return done(false); } }
          if (!cur) return done(await saveTask(t, { force:true }));          // gone elsewhere: re-create mine
          const p = parseTask(t.file, cur.text, cur.version);
          try { await trashPut(t.file, cur.text, { reason:'replaced', by:'elsewhere', id:p.id, title:p.title, due:p.due, parent:p.parent }); }
          catch (e){ storeError(e, 'keeping a copy of their version'); return done(false); }
          t.version = cur.version; done(await saveTask(t));
        }
        else if (a === 'both'){
          busy(1);
          try {
            const copy = conflictCopyName(t); await S.store.create(copy, serializeTask(t));
            try { const f = await reloadOne(t); if (S.editing === t.id) fillDrawer(f); }
            catch (e){ if (!(e instanceof NotFoundError)) throw e;
              S.tasks.delete(t.id); if (S.editing === t.id) closeDrawer(true); }            // T2-3: the original is gone — don't carry on editing the copy under its name
            await poll(true); toast(`Your version was saved as “${copy}”`);
          } catch (e){ storeError(e, 'keep both'); }
          finally { busy(-1); render(); done(false); }
        }
        else if (a === 'reload'){
          if (!(await keepMine())) return done(false);   // R2-8 Overwritten B: my version goes to the trash first
          try { const f = await reloadOne(t); if (S.editing === t.id) fillDrawer(f); }
          catch (e){ if (e instanceof NotFoundError){ S.tasks.delete(t.id); if (S.editing === t.id) closeDrawer(true); toast('It was deleted elsewhere.'); } else storeError(e, 'reload'); }
          render(); done(false);
        }
      }, { noDismiss:true });
  });
}

