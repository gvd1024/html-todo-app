/* ---------------- app menu + settings ---------------- */
$('#stat').onclick = () => { if (S.signedOut || (!S.store && S.auth)) signIn(); else toast($('#stat').title); };
$('#app-menu').onclick = () => {
  const src = ls.get('todo.source', 'onedrive');
  const items = [
    { label: (S.showDone ? '✓ ' : '') + 'Show done', fn:() => { S.showDone = !S.showDone; ls.set('todo.showDone', S.showDone); render(); } },
    { label: (S.showArchived ? '✓ ' : '') + 'Show archived', fn:() => { S.showArchived = !S.showArchived; render(); } },
    { label: 'Search…', fn: searchDialog },
    { label: 'Refresh', fn: () => refreshAll() },
    { label: 'Recently deleted', fn: () => recentlyDeleted() },
    { sep:true },
    { label: 'Settings…', fn: settingsDialog },
  ];
  if (src === 'onedrive' && S.auth?.user()) items.push({ label:'Sign out', fn: signOut });
  popover($('#app-menu'), items);
};
function searchDialog(){
  modal(`<h3>Search</h3><input type="text" id="m-q" value="${esc(S.q)}" placeholder="Title, notes or tag">
    <div class="btns"><button data-a="clear">Clear</button><button class="primary" data-a="ok">Search</button></div>`,
    a => { S.q = a === 'ok' ? $('#m-q').value.trim() : ''; closeModal(); render(); toast(S.q ? `Filtering: “${S.q}”` : 'Search cleared'); });
  setTimeout(() => $('#m-q')?.focus(), 0);
  $('#m-q').addEventListener('keydown', e => { if (e.key === 'Enter'){ S.q = $('#m-q').value.trim(); closeModal(); render(); } });
}
$('#ro-reload').onclick = () => location.reload();
$('#srch-clear').onclick = () => { S.q = ''; render(); toast('Search cleared'); };          // R2-8 Hidden C

