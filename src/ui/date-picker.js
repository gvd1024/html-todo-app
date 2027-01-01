/* ---------------- HTA's date + time picker (R2-22; reminder kinds R3-3) ----------------
   The same on phone and PC, like Android's: a month calendar, then a round 12-hour clock: tap the hour, then the minutes
   (5-minute steps, −1 / +1 for the rest), AM / PM. Nothing is changed until OK.
   pickWhen(start) → 'YYYY-MM-DD HH:MM', or null when cancelled (the popup's Reschedule).
   pickReminder(start, { due, relative }) → a whole entry (rmFormat): On a date, or days before / after the due date (only
   with a due date); No time, or a time that's Spoken or Silent. start = an existing entry, or '' for a new one, which is
   relative by default when `relative` says so (repeating tasks, R3-2). OK without touching anything gives start back. */
/* a reminder in words: "Tue, Dec 29, 12:00 PM · 2 days before due · silent" */
const relWords = n => n === 0 ? 'on the due date' : `${Math.abs(n)} day${Math.abs(n) === 1 ? '' : 's'} ${n < 0 ? 'before' : 'after'} due`;
function remindWords(e){ const p = rmParse(e); if (!p) return String(e);
  const y = +p.d.slice(0, 4) !== new Date().getFullYear() ? { year:'numeric' } : {};
  return pd(p.d).toLocaleDateString('en-US', { weekday:'short', month:'short', day:'numeric', ...y }) + (p.hm ? ', ' + hm12(p.hm) : '')
    + (p.rel ? ' · ' + relWords(p.rel.n) + (p.rel.hm && p.rel.hm !== p.hm ? ' at ' + hm12(p.rel.hm) : '') : '') + (p.silent ? ' · silent' : ''); }
const RPK_MON = ['January','February','March','April','May','June','July','August','September','October','November','December'];
const hm12 = hm => { const [h, m] = String(hm).split(':').map(Number); return `${h % 12 || 12}:${String(m).padStart(2, '0')} ${h < 12 ? 'AM' : 'PM'}`; };
const pickWhen = start => rpkOpen(start, null);
const pickReminder = (start, opts) => rpkOpen(start, opts);
function rpkOpen(start, kinds){
  return new Promise(resolve => {
    const due = kinds && isYmd(kinds.due) ? kinds.due : '', p0 = isRemind(start) ? rmParse(start) : null;
    const next = remindParts(remindAt(Math.ceil((Date.now() + 60000) / 3600000) * 3600000));       // a new one starts at the next full hour
    let rel = !!due && (p0 ? !!p0.rel : !!kinds?.relative), n = p0?.rel ? p0.rel.n : 0, silent = !!p0?.silent, touched = !p0;
    let day = p0 ? p0.d : next.d;
    const hm = (p0 && (p0.rel ? p0.rel.hm : p0.hm)) || (p0 || rel ? '09:00' : next.hm); let H = +hm.slice(0, 2), M = +hm.slice(3, 5);
    let vy = +day.slice(0, 4), vm = +day.slice(5, 7), step = 'date', hand = 'h';
    const bg = $('#rpk-bg'), box = $('#rpk'), back = document.activeElement;
    const done = v => { bg.classList.remove('on'); box.innerHTML = ''; S.rpkCancel = null; try { back?.focus?.({ preventScroll:true }); } catch {} resolve(v); };
    S.rpkCancel = () => done(null);
    const hhmm = () => String(H).padStart(2, '0') + ':' + String(M).padStart(2, '0');
    const result = hm => { if (!kinds) return `${day} ${hm}`;
      if (!touched && hm === (p0.rel ? p0.rel.hm : p0.hm)) return start;
      return rel ? remindDue([rmFormat({ d:due, hm:'', silent: silent && !!hm, rel:{ n, hm } })], due)[0] : rmFormat({ d:day, hm, silent: silent && !!hm, rel:null }); };
    const dial = (vals, on, key, lbl) => vals.map((v, i) => { const a = i * Math.PI / 6, x = 50 + 39 * Math.sin(a), y = 50 - 39 * Math.cos(a);
      return `<button type="button" data-p="${key}:${v}" class="${v === on ? 'rpk-on' : ''}" style="left:${x.toFixed(2)}%;top:${y.toFixed(2)}%">${lbl(v)}</button>`; }).join('');
    const seg = (items, on, label) => `<div class="rpk-seg" role="group" aria-label="${label}">${items.map(([k, l, off]) => `<button type="button" data-p="${k}" class="${k === on ? 'rpk-on' : ''}" aria-pressed="${k === on}"${off ? ` disabled title="${off}"` : ''}>${l}</button>`).join('')}</div>`;
    function draw(){
      const keep = box.contains(document.activeElement) ? document.activeElement.dataset.p || document.activeElement.id : '';
      const actual = rel ? ymdAdd(due, n) : day, dt = pd(actual), dayText = dt.toLocaleDateString('en-US', { weekday:'short', month:'short', day:'numeric' });
      const head = `<div class="rpk-head"><div class="rpk-year">${dt.getFullYear()}</div>`;
      if (step === 'date'){
        const first = new Date(vy, vm - 1, 1), nd = new Date(vy, vm, 0).getDate(), td = today();
        let cells = ['Su','Mo','Tu','We','Th','Fr','Sa'].map(w => `<div class="rpk-dow">${w}</div>`).join('') + '<div></div>'.repeat(first.getDay());
        for (let i = 1; i <= nd; i++){ const ymd = `${vy}-${String(vm).padStart(2, '0')}-${String(i).padStart(2, '0')}`;
          cells += `<button type="button" class="rpk-day${ymd === day ? ' rpk-on' : ''}${ymd === td ? ' rpk-today' : ''}" data-p="d:${ymd}">${i}</button>`; }
        const cal = `<div class="rpk-nav"><button type="button" data-p="m:-1" aria-label="Previous month">‹</button><span>${RPK_MON[vm - 1]} ${vy}</span><button type="button" data-p="m:+1" aria-label="Next month">›</button></div>
          <div class="rpk-grid">${cells}</div>`;
        const relBody = `<div class="rpk-rel"><button type="button" data-p="n-1" aria-label="A day earlier">−</button><input type="number" id="rpk-n" min="0" max="999" inputmode="numeric" value="${Math.abs(n)}" aria-label="Number of days"><button type="button" data-p="n+1" aria-label="A day later">+</button><span>day${Math.abs(n) === 1 ? '' : 's'}</span></div>
          ${seg([['side:-', 'Before'], ['side:0', 'On the due date'], ['side:+', 'After']], n < 0 ? 'side:-' : n ? 'side:+' : 'side:0', 'Before or after the due date')}
          <p class="rpk-relnote"><b id="rpk-relwords">${relWords(n)}</b> (due ${esc(dueText(due))}). It moves along when the due date changes.</p>`;
        box.innerHTML = `${head}<div class="rpk-big">${dayText}</div></div>
          <div class="rpk-body">${kinds ? seg([['on:date', 'On a date'], ['on:rel', 'Relative to due', due ? '' : 'Needs a due date']], rel ? 'on:rel' : 'on:date', 'Which kind of date') + (due ? '' : '<p class="rpk-relnote">Relative needs a due date.</p>') : ''}${rel ? relBody : cal}</div>
          <div class="rpk-btns"><button type="button" data-p="cancel">Cancel</button>${kinds ? '<button type="button" data-p="notime" title="Only the date: it shows in the lists and never rings">No time</button>' : ''}<button type="button" class="primary" data-p="next">${kinds ? 'Set a time' : 'Next'}</button></div>`;
      } else {
        const h12 = H % 12 || 12, ap = H < 12 ? 'AM' : 'PM';
        box.innerHTML = `${head}<div class="rpk-big"><button type="button" data-p="hand:h" class="${hand === 'h' ? 'rpk-on' : ''}">${h12}</button>:<button type="button" data-p="hand:m" class="${hand === 'm' ? 'rpk-on' : ''}">${String(M).padStart(2, '0')}</button>
          <span class="rpk-ap"><button type="button" data-p="ap:AM" class="${ap === 'AM' ? 'rpk-on' : ''}">AM</button><button type="button" data-p="ap:PM" class="${ap === 'PM' ? 'rpk-on' : ''}">PM</button></span></div>
          <div class="rpk-year">${dayText}${rel ? ' · ' + relWords(n) : ''}</div></div>
          <div class="rpk-body"><div class="rpk-dial"><span class="rpk-dot"></span>${hand === 'h'
            ? dial([12, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11], h12, 'h', v => v)
            : dial([0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55], M - M % 5 === M ? M : -1, 'mi', v => String(v).padStart(2, '0'))}</div>
          ${hand === 'm' ? '<div class="rpk-fine"><button type="button" data-p="mi-1">−1 min</button><button type="button" data-p="mi+1">+1 min</button></div>' : ''}
          ${kinds ? seg([['snd:on', '🔊 Spoken'], ['snd:off', '🔇 Silent']], silent ? 'snd:off' : 'snd:on', 'Sound') : ''}</div>
          <div class="rpk-btns"><button type="button" class="rpk-back" data-p="back">‹ Date</button><button type="button" data-p="cancel">Cancel</button>${kinds ? '<button type="button" data-p="notime">No time</button>' : ''}<button type="button" class="primary" data-p="ok">OK</button></div>`;
      }
      if (keep){ const k = keep === 'rpk-n' ? $('#rpk-n') : box.querySelector(`[data-p="${CSS.escape(keep)}"]`); (k && !k.disabled ? k : box.querySelector('.primary')).focus({ preventScroll:true }); }   // keyboard: the focus survives the redraw
    }
    const setN = v => { n = Math.max(-999, Math.min(999, v)); touched = true; };
    box.onclick = e => { const b = e.target.closest('[data-p]'); if (!b || b.disabled) return; const [k, v] = b.dataset.p.split(':');
      if (k === 'cancel') return done(null);
      if (k === 'ok') return done(result(hhmm()));
      if (k === 'notime') return done(result(''));
      if (k === 'next'){ step = 'time'; hand = 'h'; }
      else if (k === 'back') step = 'date';
      else if (k === 'm'){ vm += +v; if (vm < 1){ vm = 12; vy--; } if (vm > 12){ vm = 1; vy++; } }
      else if (k === 'd'){ day = v; touched = true; }
      else if (k === 'on'){ if (rel !== (v === 'rel')){ if (rel) day = ymdAdd(due, n); rel = v === 'rel'; vy = +day.slice(0, 4); vm = +day.slice(5, 7); touched = true; } }
      else if (k === 'n-1') setN(n - 1);
      else if (k === 'n+1') setN(n + 1);
      else if (k === 'side') setN(v === '0' ? 0 : (v === '-' ? -1 : 1) * (Math.abs(n) || 1));
      else if (k === 'snd'){ silent = v === 'off'; touched = true; }
      else if (k === 'hand') hand = v;
      else if (k === 'h'){ H = (+v % 12) + (H >= 12 ? 12 : 0); hand = 'm'; }
      else if (k === 'ap') H = (H % 12) + (v === 'PM' ? 12 : 0);
      else if (k === 'mi') M = +v;
      else if (k === 'mi-1') M = (M + 59) % 60;
      else if (k === 'mi+1') M = (M + 1) % 60;
      draw(); };
    box.oninput = e => { if (e.target.id !== 'rpk-n' || e.target.value === '') return;                 // typing a number of days: before the due date, unless After is on
      setN((n > 0 ? 1 : -1) * Math.abs(Math.round(+e.target.value) || 0) || 0);
      $('#rpk-relwords').textContent = relWords(n);                                                     // (not a full redraw: the typing goes on)
      box.querySelector('.rpk-big').textContent = pd(ymdAdd(due, n)).toLocaleDateString('en-US', { weekday:'short', month:'short', day:'numeric' });
      for (const b of box.querySelectorAll('[data-p^="side:"]')){ const on = b.dataset.p === (n < 0 ? 'side:-' : n ? 'side:+' : 'side:0'); b.classList.toggle('rpk-on', on); b.setAttribute('aria-pressed', String(on)); } };
    box.onkeydown = e => {
      if (e.key === 'Enter' && e.target.id === 'rpk-n'){ e.preventDefault(); step = 'time'; hand = 'h'; draw(); box.querySelector('.primary').focus(); }
      else if (e.key === 'Tab'){ const f = [...box.querySelectorAll('button:not([disabled]),input')], a = f[0], z = f[f.length - 1];     // the focus stays inside the picker
        if (e.shiftKey && (document.activeElement === a || document.activeElement === box)){ e.preventDefault(); z.focus(); }
        else if (!e.shiftKey && document.activeElement === z){ e.preventDefault(); a.focus(); } }
    };
    draw(); bg.classList.add('on'); box.focus({ preventScroll:true });
  });
}
$('#rpk-bg').addEventListener('mousedown', e => { if (e.target.id === 'rpk-bg') S.rpkCancel?.(); });

