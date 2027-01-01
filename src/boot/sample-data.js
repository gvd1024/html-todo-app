/* ---------------- sample data (demo mode) ---------------- */
function sampleFiles(){
  const f = {}; const d = addDays;
  const mk = (file, fm, body = '') => { const dir = fm.list === 'Inbox' ? '' : fm.list;      // R2-5: Inbox tasks sit in the root
    const t = { id:fm.id, title:fm.title, status:fm.status||'open', prefix:fm.prefix||'', list:dir, collections:fm.collections||[],
    parent:fm.parent||'', order:fm.order, due:fm.due||'', repeat:fm.repeat||'', series:fm.series||'', completed:fm.completed||'', demoted_into:fm.demoted_into||'', body: body ? '\n' + body.trim() + '\n' : '', extra:fm.extra||{} };
    f[joinPath(dir, file)] = serializeTask(t); };
  f[CONFIG_FILE] = JSON.stringify({ format:BASE_FORMAT, folders:['Home','Rental','School'] }, null, 2) + '\n';
  mk('call-insurance-agent.md', { id:'t-s01', title:'Call insurance agent about renewal', list:'Inbox', order:1, due:d(1) }, 'Ask about bundling the rental policy.');
  mk('try-the-list.md', { id:'t-s02', title:'Tap a title to open it · tap the box to check it off · tap ⋯ for more', list:'Inbox', order:2, collections:['meta'] },
     '## How this works\n\nEvery row is a `.md` file. Tap the folder name at the top to switch folders.\n\n- [x] Open the editor\n- [ ] Toggle Raw Markdown\n- [ ] Promote one of these checklist items to its own task');
  mk('grocery-ideas.md', { id:'t-s17', title:'Grocery ideas (a bullet: a note, not a to-do)', prefix:'bullet', list:'Inbox', order:3 });
  mk('fix-gate-latch.md', { id:'t-s03', title:'Fix gate latch', list:'Home', order:1, due:d(-1), collections:['repairs'] },
     'Latch sticks when it is hot out.\n\n- [x] Measure the gap\n- [ ] Buy replacement hinge 📅 ' + d(2) + ' #repairs [↗](buy-replacement-hinge.md)\n  Hardware store, aisle 12 — 3.5" galvanized.\n- [ ] Re-hang gate');
  mk('buy-replacement-hinge.md', { id:'t-s04', title:'Buy replacement hinge', status:'archived', list:'Home', parent:'t-s03', order:1, due:d(2), collections:['repairs'], demoted_into:'t-s03' },
     'Hardware store, aisle 12 — 3.5" galvanized.');
  mk('solar-panel-cleaning.md', { id:'t-s05', title:'Solar panel cleaning', status:'active', list:'Home', order:2, due:d(10), collections:['solar'] }, 'Both houses. Check inverter output before and after.');
  mk('get-quotes.md', { id:'t-s06', title:'Get three cleaning quotes', list:'Home', parent:'t-s05', order:1 });
  mk('compare-inverter-readings.md', { id:'t-s07', title:'Compare inverter readings', list:'Home', parent:'t-s05', order:2 });
  mk('export-readings-csv.md', { id:'t-s08', title:'Export last 90 days to CSV', list:'Home', parent:'t-s07', order:1, status:'done', completed:d(-2) });
  mk('water-plants.md', { id:'t-s09', title:'Water the plants', list:'Home', order:3, status:'done', completed:d(-1) });
  mk('long-title-example.md', { id:'t-s18', title:'A deliberately long task title to show how the whole list scrolls sideways while the checkbox and the menu stay pinned', list:'Home', order:4 });
  mk('tenant-lease-renewal.md', { id:'t-s10', title:'Tenant lease renewal', list:'Rental', order:1, due:d(14), collections:['wild-flower-manor'] },
     '## Steps\n\n- [ ] Review market rent\n- [ ] Draft renewal letter\n- [ ] Send for signature');
  mk('hvac-filter.md', { id:'t-s11', title:'Replace HVAC filter', list:'Rental', order:2, due:d(0), collections:['wild-flower-manor','repairs'] });
  mk('quarterly-books.md', { id:'t-s12', title:'Quarterly bookkeeping', status:'active', list:'Rental', order:3, due:d(5) });
  mk('reconcile-bank.md', { id:'t-s13', title:'Reconcile bank statement', list:'Rental', parent:'t-s12', order:1 });
  mk('categorize-receipts.md', { id:'t-s14', title:'Categorize receipts', list:'Rental', parent:'t-s12', order:2 });
  mk('research-paper-outline.md', { id:'t-s15', title:'Research paper outline', list:'School', order:1, due:d(6), collections:['unr'] },
     'Thesis: _per-file task storage beats a single JSON file for multi-agent sync._\n\n- [ ] Lit review\n- [ ] Draft outline');
  mk('collect-rent.md', { id:'t-s19', title:'Collect rent', list:'Rental', order:4, due:d(3), repeat:'monthly on day ' + pd(d(3)).getDate() },
     'Recurring (Recycle): checking it off moves it to the same day next month and unchecks everything.\n\n- [ ] Unit A\n- [ ] Unit B');
  mk('weekly-review.md', { id:'t-s20', title:'Weekly review', list:'School', order:3, due:d(2), repeat:'weekly, keep copies' },
     'Recurring (Copy): checking it off keeps this one as done and creates a copy for next week.\n\n- [ ] Inbox to zero\n- [ ] Plan the week');
  mk('register-spring.md', { id:'t-s16', title:'Register for spring classes', list:'School', order:2, due:d(21), collections:['unr'], extra:{ priority:2 } });
  return f;
}

