/* ---------------- status icon ---------------- */
function setStat(){
  const el = $('#stat'); let s, tip;
  if (!S.store){ s = S.signedOut ? 'signedout' : 'off'; tip = S.signedOut ? 'Not signed in' : 'No folder open'; }
  else if (S.offline){ s = 'offline'; tip = 'Offline — changes can\'t be saved'; }
  else if (S.signedOut){ s = 'signedout'; tip = 'Signed out — tap to sign in'; }
  else if (S.conflict){ s = 'conflict'; tip = 'A file changed elsewhere — see the dialog'; }
  else if (S.busy || S.syncing){ s = 'sync'; tip = 'Syncing…'; }
  else { s = S.store.kind === 'demo' ? 'demo' : S.store.kind === 'local' ? 'local' : 'ok';
         tip = S.store.kind === 'demo' ? 'Demo data — not saved' : S.store.kind === 'local' ? 'Local folder: ' + S.store.name : 'Signed in' + (S.auth?.user() ? ' as ' + S.auth.user() : '') + ' · ' + S.store.name; }
  if (window.__NETLOCK__) tip += ' · network locked (no connections)';
  el.className = 'stat ' + s;
  el.textContent = { ok:'●', local:'●', sync:'⟳', offline:'⚠', signedout:'○', conflict:'!', demo:'◌', off:'○' }[s];
  el.title = tip; el.dataset.state = s;
  $('#d-auth').classList.toggle('on', !!(S.store && S.signedOut));     // R2-6 C: on a phone the editor covers the status icon
}
function busy(d){ S.busy = Math.max(0, S.busy + d); setStat(); }
function storeError(e, what){
  if (e instanceof OfflineError){ S.offline = true; setStat(); toast(`You're offline — ${what || 'change'} not saved.`); return; }
  if (e instanceof AuthError){ reauth(); return; }
  if (e instanceof FolderError){ toast(e.message, e instanceof FolderGone ? 9000 : undefined); if (e instanceof FolderGone) folderGoneAsk(e); return; }
  if (e instanceof ReadOnlyError){ toast(`Read-only: this folder needs a newer version of the app — ${what || 'change'} not saved. Tap Reload.`); return; }
  toast(`${what ? what[0].toUpperCase() + what.slice(1) : 'That'} failed: ${e.message}`); console.error(e);
}
window.addEventListener('online', () => { S.offline = false; setStat(); poll(); });
window.addEventListener('offline', () => { S.offline = true; setStat(); });

