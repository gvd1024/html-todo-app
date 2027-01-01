/* R2-11: Enter in the title. A new task: save it and start the next one (same parent and list); Enter on an empty
   title stops (closes, nothing saved). An existing task: Save & close. */
$('#f-title').addEventListener('keydown', async e => {
  if (e.key !== 'Enter' || e.isComposing || !S.editing) return;
  e.preventDefault();
  const t = get(S.editing); if (!t) return;
  if (!t.isNew) return $('#d-saveclose').click();
  if (!$('#f-title').value.trim()) return closeDrawer();
  if (!(await saveDrawer())) return;
  newTask(hasParent(t) ? { parent:t.parent } : { list:t.list });
});
/* Repeat controls ↔ phrase (R2-1). The phrase is only rewritten when these controls actually change. */
function repBase(){
  const v = $('#f-rep').value, due = $('#f-due').value || today(), d = pd(due);
  return { '':'', daily:'daily', weekdays:'weekdays', weekly:`weekly on ${DOW[d.getDay()]}`, biweekly:`every 2 weeks on ${DOW[d.getDay()]}`,
           monthly:`monthly on day ${d.getDate()}`, yearly:'yearly', custom: $('#f-rep-custom').value.trim() }[v] ?? '';
}
function repPhrase(){
  const base = repBase(); if (!base) return '';
  const sfx = []; if ($('#f-rep-mode').value === 'copy') sfx.push('keep copies');
  if ($('#f-rep-next').value === 'catchup') sfx.push('catch up'); else if ($('#f-rep-next').value === 'afterdone') sfx.push('after done');
  return [base, ...sfx].join(', ');
}
function repControlsKey(){ return JSON.stringify([$('#f-rep').value, $('#f-rep-custom').value, $('#f-rep-mode').value, $('#f-rep-next').value]); }
function repUI(){
  const on = !!$('#f-rep').value, noDue = !$('#f-due').value;            // R3-2: repeating needs a due date; the phrase is kept, inactive, without one
  for (const s of ['#f-rep', '#f-rep-custom', '#f-rep-mode', '#f-rep-next']) $(s).disabled = noDue;
  $('#f-rep-need').hidden = !noDue;
  $('#f-rep-custom').style.display = $('#f-rep').value === 'custom' ? '' : 'none';
  document.querySelectorAll('#drawer .rep-opt').forEach(e => e.style.display = on ? '' : 'none');
  if (!on) return;
  if (noDue){ $('#f-rep-hint').textContent = `“${get(S.editing)?.repeat || repPhrase()}” is kept, but does nothing until there's a due date.`; return; }
  const phrase = repPhrase(), r = parseRepeat(phrase);
  $('#f-rep-hint').textContent = !phrase ? 'Type a schedule, e.g. “every 3 days”.' : r ? `Repeats: ${phrase} — next after checking off: ${niceDate(nextDue(r, $('#f-due').value || today()))}` : `⚠ Not understood: “${phrase}”. Try e.g. “weekly on mon, thu” or “monthly on last day”.`;
}
function fillRepeat(t){
  const r = t.repeat ? parseRepeat(t.repeat) : null;
  let base = (t.repeat || '').toLowerCase().replace(/\bkeep copies\b|\bcatch up\b|\bafter done\b/g, '').replace(/[,\s]+$/,'').replace(/,\s*,/g, ',').trim();
  let preset = !t.repeat ? '' : 'custom';
  if (r){ const d = pd(t.due || today()), dw = DOW[d.getDay()];
    if (base === 'daily') preset = 'daily'; else if (base === 'weekdays') preset = 'weekdays'; else if (base === 'yearly') preset = 'yearly';
    else if (base === `weekly on ${dw}`) preset = 'weekly'; else if (base === `every 2 weeks on ${dw}`) preset = 'biweekly';
    else if (base === `monthly on day ${d.getDate()}`) preset = 'monthly'; }
  $('#f-rep').value = preset; $('#f-rep-custom').value = preset === 'custom' ? (r ? base : t.repeat) : '';
  $('#f-rep-mode').value = r && r.keep ? 'copy' : 'recycle';
  $('#f-rep-next').value = r ? r.mode : 'skip';
  S.repKey = repControlsKey(); repUI();
}
$('#f-list').addEventListener('change', () => { if ($('#f-list').value === '__new'){
  const keep = get(S.editing)?.list ?? ''; fillListSelect(keep);
  addListDialog(n => { fillListSelect(n); $('#f-list').value = n; onDirtyCheck(); }); } });
function fillListSelect(sel){ $('#f-list').innerHTML = S.lists.map(l => `<option value="${esc(l)}" ${l===sel?'selected':''}>${esc(fname(l))}</option>`).join('') + '<option value="__new">＋ New folder…</option>'; }
