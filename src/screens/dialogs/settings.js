function diagnosticsDialog(){
  let log = []; try { log = JSON.parse(localStorage.getItem('todo.deviceLog') || '[]'); } catch {}
  const text = JSON.stringify({ ...deviceReport(), deviceCopy: S.store?.info?.() ?? null }, null, 1) + '\n\nRecent loads / returns / sign-ins (newest last):\n' + log.join('\n');
  modal(`<h3>Diagnostics</h3><p style="font-size:12px;color:var(--muted)">What this browser reports about the device, and what the app decided. Tap Copy and paste it to Claude.</p>
    <textarea id="diag-text" readonly style="width:100%;height:50vh;font:12px/1.35 monospace;white-space:pre">${esc(text)}</textarea>
    <div class="btns"><button data-a="clearcopy">Clear device copy</button><button data-a="cancel">Close</button><button class="primary" data-a="copy">Copy</button></div>`,
    async a => {
      if (a === 'clearcopy'){ try { await devCache.clear(); } catch {} toast('Device copy cleared — reloading'); setTimeout(() => location.reload(), 600); return; }
      if (a !== 'copy') return closeModal(); const ta = $('#diag-text'); ta.select();
      try { await navigator.clipboard.writeText(text); toast('Copied'); } catch { document.execCommand?.('copy'); toast('Selected — copy it from the box'); } }, { sheet:true });
}
function settingsDialog(){
  const at = chosenPlace();
  modal(`<h3>Settings</h3>
    <fieldset><legend>Text size (this device)</legend>
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin:6px 0">${TEXT_SIZES.map(s =>
        `<label style="display:flex;gap:6px;align-items:center;border:1px solid var(--line);border-radius:6px;padding:6px 10px"><input type="radio" name="tsz" value="${s}" ${s===textSize()?'checked':''}> ${s}%</label>`).join('')}</div>
    </fieldset>
    <fieldset><legend>Network lock</legend>
      <label style="display:flex;gap:8px;align-items:flex-start;margin:6px 0"><input type="checkbox" id="m-netlock" ${window.__NETLOCK__?'checked':''}> <span><b>Block all network access</b> — the browser stops this page from connecting anywhere (${onlineNames() ? onlineNames() + ' sign-in is off; ' : ''}use a local folder). Applies on reload.</span></label>
    </fieldset>
    <fieldset><legend>Reminders on this device</legend>
      <label style="display:flex;gap:8px;align-items:flex-start;margin:6px 0"><input type="checkbox" id="m-rmdpop" ${ls.get('todo.remindPopups', true)?'checked':''}> <span><b>Reminder popups in HTA</b> while it's open. Turn this off where HTA Alarms runs, or you get two popups.</span></label>
    ${IS_ANDROID ? `
      <label style="display:flex;gap:8px;align-items:flex-start;margin:6px 0"><input type="checkbox" id="m-alarmspoke" ${ls.get('todo.alarmsPoke', false)?'checked':''}> <span><b>Tell HTA Alarms right away</b> after a reminder is set, changed or removed here (turn on once HTA Alarms is installed). Without it, HTA Alarms picks changes up by the next quarter hour.</span></label>` : ''}
    </fieldset>
    <fieldset><legend>Where your task files are</legend>
${PLACES.map(p => { const locked = p.online && window.__NETLOCK__; return `
      <label style="display:flex;gap:8px;align-items:center;margin:6px 0"><input type="radio" name="src" value="${p.id}" ${p === at ? 'checked' : ''} ${locked || p.settingsOff() ? 'disabled' : ''}> ${p.settingsLabel}${locked ? ' — off while the network lock is on' : ''}</label>
      ${p.settingsFields?.() || ''}`; }).join('')}
    </fieldset>
    <p style="font-size:12px;color:var(--muted)">HTML-ToDo-App v${APP_VERSION} · build ${BUILD} · data format ${DATA_FORMAT} · ${S.place?.user?.() ? 'signed in as ' + esc(S.place.user()) : 'not signed in'}</p>
    <div class="btns"><button data-a="diag">Diagnostics…</button><button data-a="cancel">Cancel</button><button class="primary" data-a="ok">Apply</button></div>`,
    async a => {
      if (a === 'diag'){ applyTextSize(textSize()); closeModal(); return diagnosticsDialog(); }
      if (a !== 'ok'){ applyTextSize(textSize()); return closeModal(); }          // cancel: undo the size preview
      const size = +document.querySelector('input[name=tsz]:checked').value;
      ls.set('todo.textSize', size); applyTextSize(size);
      ls.set('todo.remindPopups', $('#m-rmdpop').checked); if (!$('#m-rmdpop').checked) S.rmdQueue = [];
      if ($('#m-alarmspoke')) ls.set('todo.alarmsPoke', $('#m-alarmspoke').checked);
      const next = placeById(document.querySelector('input[name=src]:checked')?.value) || at;
      const lock = $('#m-netlock').checked; const lockChanged = lock !== !!window.__NETLOCK__;
      if (lock && next.online) return toast('With the network lock on, choose a local folder (or demo data).');
      const storageChanged = next !== at || PLACES.some(p => p.settingsChanged?.()) || !S.store || lockChanged;
      if (storageChanged && isDirty()) return toast('Save or close the open task first.');
      if (!storageChanged) return closeModal();
      choosePlace(next); for (const p of PLACES) p.saveSettings?.();      // before closing: they read their own fields
      closeModal();
      if (lockChanged){ ls.set('todo.netLock', lock); location.reload(); return; }
      if (next.afterSettings) return next.afterSettings();
      location.reload();
    });
  $('#modal').addEventListener('change', e => { if (e.target.name === 'tsz') applyTextSize(+e.target.value); });   // live preview
}

