/* What this device keeps per task folder (the device copy, unsaved-edit drafts, shown reminders) is labelled with the
   folder's scope: a text from the store's copyScope() / scopeName(). R3-8: when a folder gets a better label (its id
   instead of its name), everything moves to it once. */
async function scopeToId(was, now){
  try { await devCache.renameScope(was, now); } catch (e){ console.warn('device copy: not moved to the folder id', e); }
  for (const k of Object.keys(localStorage)) if (k.startsWith('todo.autodraft|' + was + '|')){ localStorage.setItem('todo.autodraft|' + now + k.slice(('todo.autodraft|' + was).length), localStorage.getItem(k)); localStorage.removeItem(k); }
  const seen = ls.get('todo.remindSeen', {}); let n = 0;
  for (const k of Object.keys(seen)) if (k.startsWith(was + '|')){ seen[now + k.slice(was.length)] = seen[k]; delete seen[k]; n++; }
  if (n) ls.set('todo.remindSeen', seen);
  ls.set('todo.scopeIds', { ...ls.get('todo.scopeIds', {}), [now]: 1 });
}
