/* ---------------- R2-22: the editor's Remind section ----------------
   S.rmdList = the drawer's entries as strings, in the file's order (new ones appended); an untouched list is written
   back exactly as it was read. Valid entries are buttons that open HTA's picker; invalid ones (⚠) are shown and kept until ✕. */
const IS_ANDROID = /Android/i.test(navigator.userAgent);
/* S.rmdDue = the due date S.rmdList belongs to: while the Due field shows another one, the relative reminders are shown
   (and saved) rebuilt for it; setting the old date back brings them back exactly. rmdSet takes over a changed list. */
function rmdDrawerList(){ const l = (S.rmdList || []).filter(e => e !== ''), due = $('#f-due').value; return due === S.rmdDue ? l : remindDue(l, due); }
function rmdSet(list){ S.rmdList = list; S.rmdDue = $('#f-due').value; rmdRender(); onDirtyCheck(); }
function rmdFill(t){ S.rmdList = [...(t.remind || [])]; S.rmdDue = $('#f-due').value; $('#f-rmd-text').value = t.remind_text || ''; rmdRender(); }
function rmdRender(){
  const list = rmdDrawerList();
  $('#rmd-list').innerHTML = list.map((e, i) => isRemind(e)
    ? `<div class="rmd-entry"><button type="button" class="rmd-in" data-i="${i}" data-v="${esc(e)}" aria-label="Reminder ${i + 1}: ${esc(remindWords(e))} (tap to change)">${esc(remindWords(e))}</button><button type="button" class="rmd-x" data-rmdx="${i}" title="Remove this reminder" aria-label="Remove this reminder">✕</button></div>`
    : `<div class="rmd-entry"><span class="rmd-bad-val" title="Not a reminder HTA can read: kept as is, never rings">⚠ ${esc(e)}</span><button type="button" class="rmd-x" data-rmdx="${i}" title="Remove it" aria-label="Remove it">✕</button></div>`).join('');
  const now = new Date(), h = now.getHours(), dueV = $('#f-due').value;
  const picks = [['add', '+ Reminder'], ['1h', 'In 1 hour'], ['eve', (h < 18 ? 'This evening ' : 'Tomorrow ') + hm12('18:00')], ['tmr', 'Tomorrow ' + hm12('09:00')]];
  if (isYmd(dueV)) picks.splice(1, 0, ['due', `On the due date ${hm12('09:00')}`]);
  $('#rmd-picks').innerHTML = picks.map(([k, l]) => `<button type="button" class="rmd-pick" data-rq="${k}">${l}</button>`).join('');
  const any = list.length > 0;
  $('#rmd-tl').hidden = !any && !$('#f-rmd-text').value; $('#rmd-note').hidden = !any;
  $('#rmd-send-row').hidden = !(any && IS_ANDROID);
  rmdWarn();
}
function rmdWarn(){
  const now = Date.now(), valid = rmdDrawerList().filter(remindTimed), w = [];
  if (valid.some(e => remindMs(e) <= now)) w.push('⚠ A reminder time has already passed — it shows as missed right away.');
  if (!IS_ANDROID && valid.some(e => remindMs(e) > now && remindMs(e) - now < 15 * 60000))
    w.push('⚠ Less than 15 minutes ahead: the phone checks on the quarter hours, so HTA Alarms may ring up to 15 minutes late. Set it on the phone for exact timing.');
  $('#rmd-warn').textContent = w.join(' ');
}
const rmdKinds = () => ({ due: $('#f-due').value, relative: !!$('#f-rep').value });     // R3-2: on a repeating task new ones are relative by default
async function rmdQuick(k){
  const now = Date.now(), d0 = today();
  const at = k === '1h' ? snoozeTo('1h', '', now) : k === 'eve' ? (new Date().getHours() < 18 ? d0 : addDays(1)) + ' 18:00'
    : k === 'tmr' ? addDays(1) + ' 09:00' : k === 'due' ? remindDue([$('#f-due').value + ' 09:00 due+0@09:00'], $('#f-due').value)[0]
    : await pickReminder('', rmdKinds());                                      // + Reminder: the picker
  if (!isRemind(at)) return;                                                     // (Cancel: nothing added)
  const cur = rmdDrawerList(); rmdSet(cur.includes(at) ? cur : [...cur, at]);
}
$('#rmd-picks').addEventListener('click', e => { const b = e.target.closest('[data-rq]'); if (b) rmdQuick(b.dataset.rq); });
$('#rmd-list').addEventListener('click', async e => {
  const x = e.target.closest('[data-rmdx]');
  if (x) return rmdSet(rmdDrawerList().filter((_, i) => i !== +x.dataset.rmdx));
  const b = e.target.closest('.rmd-in'); if (!b) return;
  const i = +b.dataset.i, old = rmdDrawerList()[i], v = await pickReminder(old, rmdKinds()), cur = rmdDrawerList();
  if (!isRemind(v) || v === old || cur[i] !== old) return;                       // cancelled, unchanged, or the list changed meanwhile
  rmdSet([...new Set(cur.map((e2, k) => k === i ? v : e2))]); });
$('#f-rmd-text').addEventListener('input', () => { if (!$('#f-rmd-text').value) rmdRender(); });
['input', 'change'].forEach(ev => $('#f-due').addEventListener(ev, () => rmdRender()));
$('#rmd-send').onclick = () => pokeAlarms(false);

