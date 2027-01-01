/* ---------------- R2-22: handoff to HTA Alarms (Android) ----------------
   An intent: link opens HTA Alarms' invisible "sync now" screen, which checks the task files at once and closes. Chrome
   only follows it right after a tap. When the app isn't installed, Chrome goes to the fallback, which is this same
   page with #no-hta-alarms (a same-page jump, no reload) → a short note. Automatic after each reminder change only
   when switched on in Settings (once HTA Alarms is installed); the button in the Remind section always works. */
const ALARMS_PKG = 'io.github.gvd1024.htaalarms';
function alarmsIntent(){ const back = location.href.split('#')[0] + '#no-hta-alarms';
  return `intent://sync#Intent;scheme=htaalarms;package=${ALARMS_PKG};S.browser_fallback_url=${encodeURIComponent(back)};end`; }
function pokeAlarms(auto){
  if (!IS_ANDROID || (auto && !ls.get('todo.alarmsPoke', false))) return false;
  logNote('handoff to HTA Alarms' + (auto ? ' (after a reminder change)' : ' (button)'));
  try { location.href = alarmsIntent(); } catch {}
  return true;
}
window.addEventListener('hashchange', () => { if (location.hash !== '#no-hta-alarms') return;
  history.replaceState(null, '', location.href.split('#')[0]);
  toast('HTA Alarms isn’t installed on this phone (or Android blocked the link).'); });
if (location.hash === '#no-hta-alarms') history.replaceState(null, '', location.href.split('#')[0]);

/* ---------------- R3-6 / R3-7: open one task from a link (…/app/#task=<id>) ----------------
   HTA Alarms uses it for a Done it can't do itself (repeating, or with open subtasks or checklist lines). It only opens
   the task: any web page could contain such a link, so nothing is ever completed or changed by it. The link waits until
   the tasks are loaded (sign-in, Reconnect). */
let linkedTask = null;
function readTaskLink(url){ const m = /#task=([A-Za-z0-9_-]{1,80})$/.exec(url || location.href); if (!m) return false;
  linkedTask = m[1]; if (/^#task=/.test(location.hash)) history.replaceState(history.state, '', location.href.split('#')[0]); return true; }
async function openLinked(){
  const id = linkedTask; if (!id || !S.store || S.store.ready !== true || S.firstFill) return;
  linkedTask = null;
  if (S.editing === id) return;
  if (S.editing && isDirty()) return toast('Save or close the open task first, then tap the reminder again.', 5000);
  if (!get(id)) await poll(true);
  const t = get(id); if (!t) return toast('The task from the reminder isn’t in this folder.', 5000);
  if (S.editing) closeDrawer(true);
  openDrawer(id);
}
readTaskLink();
window.addEventListener('hashchange', () => { if (readTaskLink()) openLinked(); });
try { window.launchQueue?.setConsumer(p => { if (p?.targetURL && readTaskLink(p.targetURL)) openLinked(); }); } catch {}     // the installed app, already open: no reload (manifest: launch_handler)

