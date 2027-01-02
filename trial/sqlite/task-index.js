/* ---------------- R4-3 trial: the tasks in an SQLite database in memory ----------------
   Filled from the tasks HTA has loaded (S.tasks). It decides only which tasks show and in what order. The task files stay
   the source of truth; nothing here is saved anywhere. Uses HTA's own rules (mainDate, remindCount, tagCmpL), so no date
   or tag rule is written twice. */
const INDEX_COLUMNS = ['id', 'title', 'body', 'folder', 'status', 'parent', 'order', 'due', 'remind', 'repeat', 'completed', 'main_date', 'tags', 'search', 'copy_of', 'seq'];
const INDEX_SCHEMA = `
  create table tasks (id text primary key, title text collate title_az, body text, folder text, status text, parent text, "order" real,
    due text, remind text, repeat text, completed text, main_date text, tags text collate tags_az, search text, copy_of text, seq integer);
  create index tasks_parent on tasks(parent);
  create index tasks_copy on tasks(copy_of) where copy_of is not null;
  create table tags (task_id text, tag text, tag_lower text);
  create index tags_task on tags(task_id);
  create table today_order (task_id text primary key, place integer);`;
const QUERY_MS = 300;                                   // a query that runs longer is stopped

/* One row per task file. Empty = NULL. A missing order counts as last, as in the list. `search` = everything Search looks at, in small letters.
   copy_of = the task this file is a second copy of (same id): it shares the other one's row. */
function indexRow(t, seq, day){
  const s = v => v == null || v === '' ? null : String(v), tags = t.collections || [];
  return [t.id, t.title, t.body || '', t.list || '', t.status, hasParent(t) ? t.parent : null, t.order ?? 1e9, s(t.due), s(remindCount(t.remind, day)), s(t.repeat), s(t.completed),
    s(mainDate(t, day).d), JSON.stringify(tags), [t.title, t.body || '', ...tags].join('\n').toLowerCase(), t.dupOf && S.tasks.has(t.dupOf) ? t.dupOf : null, seq];
}

async function openSqlite(){                            // the engine comes from a script file: nothing is downloaded, so it works from disk and with the Network lock
  const program = Uint8Array.from(atob(window.SQLITE_WASM), c => c.charCodeAt(0));
  return sqliteInit({ print(){}, printErr: (...a) => console.warn('sqlite:', ...a),
    instantiateWasm(imports, ready){ WebAssembly.instantiate(program, imports).then(r => ready(r.instance, r.module)); return {}; } });
}

class TaskIndex {
  constructor(sqlite){
    this.sqlite = sqlite; this.db = new sqlite.oo1.DB(':memory:'); this.day = ''; this.stopAt = Infinity; this.reading = false; this.limit = QUERY_MS;
    const c = sqlite.capi, db = this.db.pointer, text = new TextDecoder(), at = (n, p) => text.decode(sqlite.wasm.heap8u().subarray(Number(p), Number(p) + n));
    const sortAs = (name, compare) => c.sqlite3_create_collation_v2(db, name, c.SQLITE_UTF8, 0, (_, n1, p1, n2, p2) => compare(at(n1, p1), at(n2, p2)), 0);
    sortAs('title_az', (a, b) => a.localeCompare(b));
    sortAs('tags_az', (a, b) => a === b ? 0 : tagCmpL(JSON.parse(a), JSON.parse(b)));
    this.db.exec(INDEX_SCHEMA);
    const mayRead = [c.SQLITE_SELECT, c.SQLITE_READ, c.SQLITE_FUNCTION, c.SQLITE_RECURSIVE];
    c.sqlite3_set_authorizer(db, (_, what) => !this.reading || mayRead.includes(what) ? c.SQLITE_OK : c.SQLITE_DENY, 0);
    c.sqlite3_progress_handler(db, 1000, () => performance.now() > this.stopAt ? 1 : 0, 0);
  }
  insert(table, columns, rows){
    const st = this.db.prepare(`insert into ${table} (${columns.map(c => `"${c}"`).join()}) values (${columns.map(() => '?').join()})`);
    try { for (const r of rows) st.bind(r).stepReset(); } finally { st.finalize(); }
  }
  fill(tasks, day, todayOrder = new Map()){             // everything again
    this.day = day;
    this.db.transaction(() => {
      this.db.exec('delete from tasks; delete from tags; delete from today_order');
      this.insert('tasks', INDEX_COLUMNS, tasks.map((t, i) => indexRow(t, i, day)));
      this.insert('tags', ['task_id', 'tag', 'tag_lower'], tasks.flatMap(t => (t.collections || []).map(g => [t.id, g, g.toLowerCase()])));
      this.insert('today_order', ['task_id', 'place'], [...todayOrder]);
    });
  }
  update(t){                                            // one task changed
    const seq = this.db.selectValue('select seq from tasks where id = ?', t.id) ?? this.db.selectValue('select coalesce(max(seq), 0) + 1 from tasks');
    this.db.transaction(() => {
      this.db.exec({ sql:'delete from tags where task_id = ?', bind:[t.id] }); this.db.exec({ sql:'delete from tasks where id = ?', bind:[t.id] });
      this.insert('tasks', INDEX_COLUMNS, [indexRow(t, seq, this.day)]);
      this.insert('tags', ['task_id', 'tag', 'tag_lower'], (t.collections || []).map(g => [t.id, g, g.toLowerCase()]));
    });
  }
  query(sql, values = {}){                              // one SELECT → its rows. Anything that writes is refused; :today = the local date
    let st; this.reading = true; this.stopAt = performance.now() + this.limit;         // SQLite asks the guard while it prepares the query
    try {
      st = this.db.prepare(sql);
      for (const [k, v] of Object.entries({ ':today': this.day, ...values })) if (st.getParamIndex(k)) st.bind(k, v);
      const out = []; while (st.step()) out.push(st.get({})); return out;
    } finally { this.reading = false; this.stopAt = Infinity; st?.finalize(); }
  }
}
