"""R4-3 trial: does SQL give exactly today's list, and how fast is it?  Made-up tasks only; nothing is saved.

    python tests/sqlite_trial.py compare          # every view, sort, filter and search: SQL against the list on screen
    python tests/sqlite_trial.py times [--cpu 4]  # 1,000, 5,000 and 10,000 tasks (--cpu 4 = about a phone)
"""
import argparse, json, sys
from playwright.sync_api import sync_playwright
import run_tests as T
from stress import GEN_JS

TRIAL = T.ROOT / "trial" / "sqlite"
FILES = ["engine/sqlite.js", "engine/sqlite-wasm.js", "task-index.js", "todays-views.js"]

MADE_UP = r"""(seed) => {   // awkward on purpose: same titles, no order, odd dates, copies, subtasks in other folders, missing parents
  let s = seed; const rnd = () => { s = (s * 1103515245 + 12345) % 2147483648; return s / 2147483648; }, pick = a => a[Math.floor(rnd() * a.length)], day = n => { const d = new Date(Date.UTC(2026, 11, 25 + n)); return d.toISOString().slice(0, 10); };
  const F = ['', 'Home', 'Garden & yard', 'Ärzte'], W = ['Call', 'Éclair', 'zebra', 'Apple', 'apple', '10 eggs', '9 eggs', 'ÜBER', 'über', "Bob's list", '100% sure', 'under_score', 'İstanbul'], G = ['1', '2', '10', 'repairs', 'Repairs', 'éco', 'Zoo', 'a-b', "o'neil", 'x y'];
  const files = {}, ids = [];
  for (let i = 0; i < 260; i++){ const id = 't-' + i, folder = pick(F), fm = ['id: ' + id, 'title: ' + JSON.stringify(pick(W) + (rnd() < .5 ? ' ' + Math.floor(rnd() * 9) : ''))];
    fm.push('status: ' + pick(['open', 'open', 'open', 'open', 'active', 'done', 'done', 'archived', 'waiting'])); const k = Math.floor(rnd() * 4); if (rnd() < .55) fm.push('collections: ' + JSON.stringify(Array.from({ length:k }, () => pick(G))));
    if (ids.length && rnd() < .4) fm.push('parent: ' + (rnd() < .05 ? 't-gone' : pick(ids).id)); if (rnd() < .9) fm.push('order: ' + pick([1, 2, 3, 3.5, 4, 5, Math.floor(rnd() * 200)]));
    if (rnd() < .5) fm.push('due: ' + pick([day(Math.floor(rnd() * 30) - 12), day(0), 'someday'])); if (rnd() < .4) fm.push('remind: ' + JSON.stringify([...new Set([day(Math.floor(rnd() * 20) - 8), day(Math.floor(rnd() * 20) - 8) + ' 17:00'])].sort())); if (rnd() < .1) fm.push('repeat: daily');
    const text = '---\n' + fm.join('\n') + '\n---\n' + pick(['', 'Ask about the GARAGE\n', 'straße 5\n- [ ] milk\n', 'nothing\n']), name = (folder ? folder + '/' : '') + 'f' + i + '.md'; files[name] = text; ids.push({ id });
    if (rnd() < .06) files[(folder ? folder + '/' : '') + 'f' + i + '-copy.md'] = text.replace(/status: \S+/, 'status: ' + pick(['open', 'done', 'archived'])).replace(/title: "/, 'title: "Copy '); }
  files['_todo.json'] = JSON.stringify({ format:6, folders:F.slice(1), today:{ date:day(0), order:ids.map(x => x.id).filter(() => rnd() < .3).reverse() } }); return files; }"""

COMPARE = r"""async (rounds) => {
  const clone = m => new Map(m), index = new TaskIndex(await openSqlite()); window.__index = index; let n = 0, rowsSeen = 0, simple = 0, pulled = 0; const wrong = [];
  const fill = () => index.fill(all(), today(), dayRank(S.cfgExtra?.today, today())); fill();
  const shown = () => [...document.querySelectorAll('#rows .row[data-id]')].map(r => r.dataset.id);
  const compareAll = label => {
    S.expanded = new Set(all().map(t => t.id)); Object.assign(TODAY_OPEN, { up:true, over:true, later:true });
    for (const view of ['', 'Home', 'Garden & yard', 'Ärzte', '*today']) for (const sort of view === '*today' ? ['tags', 'manual'] : ['manual', 'date', 'tags'])
      for (const tags of [[], ['1'], ['repairs', '10'], ['(untagged)'], ["o'neil", '(untagged)']]) for (const folders of view === '*today' ? [[], ['Home', '']] : [[]])
        for (const [done, archived] of [[false, false], [true, false], [false, true], [true, true]]) for (const q of ['', 'apple', 'GARAGE', 'über', '100%', 'r_s', 'straße', "bob's", 'i̇s']){
          const v = { sort, tags, folders, done, archived, search:q.toLowerCase() };
          S.view = view === '*today' ? 'due' : 'list'; if (view !== '*today') S.list = view; ls.set(sortKey(), sort); S.flt = { tags, folders }; S.showDone = done; S.showArchived = archived; S.q = q; render();
          const want = shown(), got = view === '*today' ? index.query(todaySql(v), { ':search': v.search }).map(r => r.id) : arrange(index.query(folderSql(v), { ':search': v.search }), view);
          n++; rowsSeen += want.length; if (want.join() !== got.join() && wrong.length < 5) wrong.push({ label, view, ...v, want: want.slice(0, 12), got: got.slice(0, 12), lengths:[want.length, got.length] }); else if (want.join() !== got.join()) wrong.push(0);
        } };
  compareAll('after filling');
  // then a day of changes: only the changed task goes into the index again
  let seed = 7; const rnd = () => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed / 2147483648; }; const real = all().filter(t => !t.dupOf);
  for (let i = 0; i < rounds; i++){ const t = real[Math.floor(rnd() * real.length)], k = Math.floor(rnd() * 6);
    if (k === 0) t.status = ['open', 'done', 'archived', 'active'][Math.floor(rnd() * 4)]; if (k === 1) t.collections = rnd() < .3 ? [] : [String(Math.floor(rnd() * 12)), 'neu']; if (k === 2) t.due = rnd() < .3 ? '' : today(); if (k === 3) t.order = Math.floor(rnd() * 200); if (k === 4) t.title = 'Renamed ' + i; if (k === 5) t.remind = rnd() < .5 ? [] : ['2026-12-' + (10 + Math.floor(rnd() * 20))];
    index.update(t); }
  compareAll('after ' + rounds + ' single changes');
  const guard = {}; for (const [k, sql] of Object.entries({ write:"delete from tasks", drop:"drop table tasks", pragma:"pragma user_version", attach:"attach 'x' as y", two:"select id from tasks; delete from tasks", endless:"with recursive r(n) as (select 1 union all select n + 1 from r) select count(*) from r", mistake:"selec id from tasks" })){ const t0 = performance.now(); try { guard[k] = 'ran, ' + index.query(sql).length + ' rows'; } catch (e){ guard[k] = 'refused after ' + Math.round(performance.now() - t0) + ' ms: ' + e.message; } }
  guard.still = index.query('select count(*) as n from tasks')[0].n; return { n, rowsSeen, wrong, tasks: all().length, copies: all().filter(t => t.dupOf).length, guard }; }"""

TIMES = r"""async (files) => {
  const R = {}, frame = () => new Promise(r => requestAnimationFrame(() => setTimeout(r))), time = async (k, f, reps = 3) => { const v = []; for (let i = 0; i < reps; i++){ await frame(); const t0 = performance.now(); await f(); v.push(performance.now() - t0); } R[k] = +v.sort((a, b) => a - b)[Math.floor(reps / 2)].toFixed(1); };
  await useStore(new MemStore(files)); R.tasks = S.tasks.size; S.view = 'list'; S.list = S.lists.map(l => [l, all().filter(t => t.list === l && statusShown(t)).length]).sort((a, b) => b[1] - a[1])[0][0]; S.expanded = new Set(); S.q = ''; S.flt = { tags:[], folders:[] }; S.showDone = S.showArchived = false; ls.set(sortKey(), 'manual');
  let sq; await time('engine', async () => { sq = await openSqlite(); }, 1); const index = new TaskIndex(sq); index.limit = Infinity; await time('fill', () => index.fill(all(), today())); const t = all()[5]; await time('update one', () => index.update(t));
  const v = { sort:'manual', tags:[], folders:[], done:false, archived:false, search:'' }, rows = document.querySelector('#rows');
  const pick = () => { S.twins = twinIndex(); return all().filter(t => t.list === S.list).filter(t => !hasParent(t)).sort(viewCmp()).filter(rowShown); };
  await time('choose and sort, today', pick); await time('choose and sort, SQL', () => arrange(index.query(folderSql(v)), S.list));
  await time('simple query, SQL', () => index.query(`select id from tasks where folder = :f and status in ('open', 'active') order by "order"`, { ':f': S.list }));
  let html = ''; await time('build rows', () => { html = pick().map(t => rowHTML(t, 0, { cmp:viewCmp() })).join(''); }); R['build rows'] = +(R['build rows'] - R['choose and sort, today']).toFixed(1);
  await time('put on screen', () => { rows.innerHTML = html; rows.getBoundingClientRect(); document.body.offsetHeight; }); await time('whole redraw, today', () => { render(); document.body.offsetHeight; }); R.rows = rows.querySelectorAll('.row').length;
  S.q = 'plumber'; await time('search redraw, today', () => { render(); document.body.offsetHeight; }); await time('search, SQL', () => arrange(index.query(folderSql({ ...v, search:'plumber' }), { ':search':'plumber' }), S.list)); S.q = ''; return R; }"""


def open_app(browser, cpu=1, now="2026-12-25T10:00:00"):
    ctx, page, errors = T.new_page(browser, init="window.__TEST_NO_BOOT__ = true;" + T.CLOCK_JS % now + T.ls_init(**{"todo.pollMs": 86400000}), tz="America/Los_Angeles")
    page.goto(T.APP)
    for f in FILES:
        page.add_script_tag(path=str(TRIAL / f))
    if cpu > 1:
        ctx.new_cdp_session(page).send("Emulation.setCPUThrottlingRate", {"rate": cpu})
    return ctx, page, errors


def main():
    a = argparse.ArgumentParser(); a.add_argument("what", choices=["compare", "times"]); a.add_argument("--cpu", type=int, default=1); a.add_argument("--seed", type=int, default=1); a.add_argument("--sizes", default="1000,5000,10000"); a = a.parse_args()
    sys.stdout.reconfigure(encoding="utf-8"); T.serve()
    with sync_playwright() as p:
        b = p.chromium.launch()
        if a.what == "compare":
            ctx, page, errors = open_app(b, now="2026-12-26T03:30:00")       # 7:30 pm on Dec 25 in Los Angeles: UTC is already a day ahead
            page.evaluate("async f => { await useStore(new MemStore(f)); }", page.evaluate(MADE_UP, a.seed)); r = page.evaluate(COMPARE, 150)
            T.check(f"seed {a.seed}: {r['n']} views of {r['tasks']} tasks ({r['copies']} copies), {r['rowsSeen']} rows: same tasks, same order", not r["wrong"] and r["rowsSeen"] > 1000, json.dumps(r["wrong"][:2], ensure_ascii=False) + f" … {len(r['wrong'])} differ")
            g = r["guard"]; T.check("writes, attach, pragma, a second statement and mistakes are refused or ignored; an endless query is stopped", all("refused" in g[k] for k in ("write", "drop", "pragma", "attach", "endless", "mistake")) and g["still"] == r["tasks"], g); T.check("no page errors", not errors, errors[:3])
            print(json.dumps(g, indent=1, ensure_ascii=False)); sys.exit(any(not ok for _, ok, _ in T.RESULTS))
        out = []
        for n in map(int, a.sizes.split(",")):
            ctx, page, errors = open_app(b, a.cpu)
            files = page.evaluate(GEN_JS, {"n": n, "shape": "spread", "seed": 1234}); moved = {}
            for name, text in files.items():                                  # the generator writes the old list: line; now the folder says it
                line = next((x for x in text.split("\n") if x.startswith("list: ")), ""); moved[(line[6:] + "/" if line and line != "list: Inbox" else "") + name] = text.replace(line + "\n", "", 1) if line else text
            moved["_todo.json"] = '{"format": 4, "folders": []}\n'; out.append(page.evaluate(TIMES, moved)); ctx.close()
        keys = list(out[0]); print(f"milliseconds, processor {'normal' if a.cpu == 1 else f'{a.cpu}x slower'}"); [print(f"  {k:26}" + "".join(f"{r[k]:>10}" for r in out)) for k in keys]


if __name__ == "__main__":
    main()
