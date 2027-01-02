/* ---------------- R4-3 trial: the views HTA has now, written as SQL ----------------
   Only for comparing with today's list. Later queries can be much shorter: most of this covers special cases. */
const SORTS = {
  manual: '"order", title, seq',
  tags: 'tags, "order", title, seq',
  date: 'case when main_date is not null then 0 when due is not null then 1 else 2 end, main_date, "order", title, seq',
};
const quoted = list => list.map(v => `'${String(v).replaceAll("'", "''")}'`).join(', ');
/* the tasks a view is about: status, search, tag filter. Two files with one id share a row: shown when either one would be */
function pickSql({ done, archived, search, tags, folders }){
  const status = a => `(${a}.status is not 'archived' or ${archived ? 1 : 0}) and (${a}.status is not 'done' or ${done ? 1 : 0})`;
  const either = cond => `(${cond('t')} or exists (select 1 from tasks c where c.copy_of = t.id and ${cond('c')}))`;
  const tag = tags.length ? `and (exists (select 1 from tags g where g.task_id = t.id and g.tag_lower in (${quoted(tags)}))${tags.includes('(untagged)') ? ` or t.tags = '[]'` : ''})` : '';
  return { shown: `t.copy_of is null and ${either(status)}`, match: `${search ? 'and ' + either(a => `instr(${a}.search, :search) > 0`) : ''} ${tag} ${folders.length ? `and t.folder in (${quoted(folders)})` : ''}` };
}
/* a folder: the matching tasks, and above them every parent (shown only because a subtask matches). As in today's list, a
   parent also shows for a match under a subtask that is hidden itself (done), although that match can't be seen */
function folderSql(v){ const p = pickSql({ ...v, folders:[] });
  return `with recursive up(id, parent) as (select t.id, t.parent from tasks t where ${p.shown} ${p.match}
      union select t.id, t.parent from up join tasks t on t.id = up.parent)
    select id, parent, folder, status from tasks t where id in (select id from up) and ${p.shown} order by ${SORTS[v.sort]}`; }
/* the Today view: Upcoming (latest first), Today (Geoff's own order, or by tags), Overdue (latest first) */
function todaySql(v){ const p = pickSql(v), section = `case when main_date > :today then 0 when main_date = :today then 1 else 2 end`;
  return `select id, ${section} as section from tasks t left join today_order o on o.task_id = t.id where main_date is not null and ${p.shown} ${p.match}
    order by section, case when main_date <> :today then main_date end desc, ${v.sort === 'manual' ? 'case when main_date = :today then coalesce(o.place, 1e9) end, ' : ''}${SORTS[v.sort]}`; }
/* HTA puts subtasks under their parents; a task whose parent isn't shown isn't shown either */
function arrange(rows, folder){
  const under = new Map(), out = []; for (const r of rows) if (r.parent && r.status !== 'archived'){ if (!under.has(r.parent)) under.set(r.parent, []); under.get(r.parent).push(r); }
  const add = r => { out.push(r.id); for (const k of under.get(r.id) || []) add(k); };
  for (const r of rows) if (!r.parent && r.folder === folder) add(r);
  return out;
}
