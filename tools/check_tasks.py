"""Check a task folder against the task file contract (CLAUDE.md, "Task file contract", data formats 4 to 6). Read-only.

Run it after any Claude (chat, Cowork, Code) or person edits task files outside the app:

    python tools/check_tasks.py                  # the OneDrive task folder
    python tools/check_tasks.py --folder PATH    # any other task folder (a copy, a test folder)
    python tools/check_tasks.py --quiet          # problems only, no "info" lines

Frontmatter is parsed with the app's own js-yaml (app/vendor/js-yaml.min.js, CORE_SCHEMA) through Node, so a file this
script can't parse is one the app can't parse either. The repeat: parser is a port of the app's parseRepeat().

Levels:  ERROR = the app shows the task wrong or read-only, or the data is inconsistent (fix it);
         WARN  = breaks a contract rule but the app copes (should fix);  info = worth a look, often intended.
Exit code 1 when there is any ERROR or WARN.
"""
import datetime, json, re, subprocess, sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JSYAML = ROOT / "app" / "vendor" / "js-yaml.min.js"
MASTER_README = ROOT / "docs" / "task-folder-README.md"   # the guidance file every task folder carries as README.md
FOLDER = Path(r"C:\Users\gvd10\OneDrive\HTA-Data")
DATA_FORMATS = (4, 5, 6)  # 4 = folders (R2-5); 5 = 4 + reminders (R2-22), set by the folder's first reminder;
                          # 6 = 5 + date-only, silent and relative reminders (R3-1), set by the first of those
MAX_DEPTH = 1
KNOWN = ['id', 'title', 'status', 'prefix', 'collections', 'parent', 'order', 'due', 'remind', 'remind_text', 'repeat',
         'series', 'completed', 'demoted_into']
STATUSES = ['open', 'active', 'done', 'archived']
PREFIXES = ['checkbox', 'bullet', 'none']
FM_RE = re.compile(r'^---\r?\n([\s\S]*?)\r?\n---[ \t]*(?:\r?\n|$)')   # the app's parseTask() pattern

NODE_PARSER = r"""
const y = require(process.argv[1]);
let s = ''; process.stdin.on('data', d => s += d).on('end', () => {
  const out = {};
  for (const [k, v] of Object.entries(JSON.parse(s))) {
    try { const fm = y.load(v, { schema: y.CORE_SCHEMA }) ?? {};
          out[k] = (typeof fm === 'object' && !Array.isArray(fm)) ? { fm } : { err: 'frontmatter is not a key: value map' }; }
    catch (e) { out[k] = { err: String(e.message).split('\n')[0] }; }
  }
  process.stdout.write(JSON.stringify(out));
});
"""

# ---- repeat: (port of the app's parseRepeat; keep in step with app/index.html) ----
DOW = ['sun', 'mon', 'tue', 'wed', 'thu', 'fri', 'sat']
DOW_TAIL = ['day', 'day', 'sday', 'nesday', 'rsday', 'day', 'urday']


def parse_repeat(s):
    x = str(s or '').lower().strip()
    if not x:
        return None
    catchup, after = bool(re.search(r'\bcatch up\b', x)), bool(re.search(r'\bafter done\b', x))
    if catchup and after:
        return None
    x = re.sub(r'\bkeep copies\b|\bcatch up\b|\bafter done\b', ' ', x)
    x = re.sub(r'\s+', ' ', re.sub(r',|\band\b', ' ', x)).strip()

    def days(st):
        out = []
        for w in st.strip().split(' '):
            if w[:3] not in DOW:
                return None
            i = DOW.index(w[:3])
            if len(w) > 3 and not (DOW[i] + DOW_TAIL[i]).startswith(w):
                return None
            if i not in out:
                out.append(i)
        return sorted(out) or None

    def num(v):
        return int(v) if 1 <= int(v) <= 999 else None

    r, m = None, None
    if x in ('daily', 'every day'): r = {'freq': 'day', 'n': 1}
    elif (m := re.fullmatch(r'every (\d+) days?', x)): r = {'freq': 'day', 'n': num(m[1])}
    elif x in ('weekdays', 'every weekday'): r = {'freq': 'day', 'n': 1, 'workdays': True}
    elif x in ('weekly', 'every week'): r = {'freq': 'week', 'n': 1}
    elif (m := re.fullmatch(r'(?:weekly|every week) on ([a-z ]+)', x)): r = {'freq': 'week', 'n': 1, 'days': days(m[1])}
    elif (m := re.fullmatch(r'every (\d+) weeks?(?: on ([a-z ]+))?', x)):
        r = {'freq': 'week', 'n': num(m[1])}
        if m[2]: r['days'] = days(m[2])
    elif x in ('monthly', 'every month'): r = {'freq': 'month', 'n': 1}
    elif (m := re.fullmatch(r'(?:monthly|every month) on day (\d{1,2})', x)): r = {'freq': 'month', 'n': 1, 'mday': int(m[1])}
    elif re.fullmatch(r'(?:monthly|every month) on (?:the )?last day', x): r = {'freq': 'month', 'n': 1, 'mday': 'last'}
    elif (m := re.fullmatch(r'every (\d+) months?(?: on day (\d{1,2})| on (?:the )?last day)?', x)):
        r = {'freq': 'month', 'n': num(m[1])}
        if m[2]: r['mday'] = int(m[2])
        elif x.endswith(' last day'): r['mday'] = 'last'
    elif x in ('yearly', 'every year', 'annually'): r = {'freq': 'year', 'n': 1}
    elif (m := re.fullmatch(r'every (\d+) years?', x)): r = {'freq': 'year', 'n': num(m[1])}
    if not r or not r['n'] or ('days' in r and r['days'] is None):
        return None
    if isinstance(r.get('mday'), int) and not 1 <= r['mday'] <= 31:
        return None
    return r


def ymd(s):
    if not isinstance(s, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', s):
        return None
    try:
        return datetime.date.fromisoformat(s)
    except ValueError:
        return None


def off_schedule(r, due):
    """A due date the schedule itself would never produce (e.g. 'monthly on day 9' due on the 30th). Often a
    deliberate one-off move, so it's only info."""
    if r.get('days') and (due.isoweekday() % 7) not in r['days']:
        return 'due is a ' + DOW[due.isoweekday() % 7] + ', not one of the repeat days'
    if r.get('workdays') and due.isoweekday() > 5:
        return 'due is on a weekend'
    md = r.get('mday')
    if md is not None:
        last = (due.replace(day=28) + datetime.timedelta(days=4)).replace(day=1) - datetime.timedelta(days=1)
        want = last.day if md == 'last' else min(md, last.day)
        if due.day != want:
            return f'due is on day {due.day}, the repeat says day {"last" if md == "last" else md}'
    return None


REMIND_RE = re.compile(r'([0-9]{4}-[0-9]{2}-[0-9]{2})(?: ([0-9]{2}):([0-9]{2}))?( silent)?(?: due([+-])([0-9]{1,3})(?:@([0-9]{2}):([0-9]{2}))?)?')


def remind_parse(s):
    """The app's rmParse(): 'YYYY-MM-DD[ HH:MM][ silent][ due(+|-)N[@HH:MM]]', a real date, 24-hour local time.
    -> {'d', 'hm' ('' = no time), 'silent', 'rule': None or (days, 'HH:MM' or '')}, or None when it doesn't fit."""
    m = REMIND_RE.fullmatch(s) if isinstance(s, str) else None
    if not m or ymd(m[1]) is None or any(h is not None and (int(h) > 23 or int(mi) > 59) for h, mi in ((m[2], m[3]), (m[7], m[8]))):
        return None
    return {'d': m[1], 'hm': f'{m[2]}:{m[3]}' if m[2] else '', 'silent': bool(m[4]),
            'rule': (int(m[5] + m[6]), f'{m[7]}:{m[8]}' if m[7] else '') if m[5] else None}


def is_hidden(seg):
    return seg.startswith(('.', '_'))


def main():
    sys.stdout.reconfigure(errors='replace')        # titles may hold characters the Windows console can't show
    args = sys.argv[1:]
    folder = Path(args[args.index('--folder') + 1]) if '--folder' in args else FOLDER
    quiet = '--quiet' in args
    if not folder.is_dir():
        sys.exit(f'Not a folder: {folder}')

    found = defaultdict(list)          # path -> [(level, message)]
    def add(p, level, msg): found[p].append((level, msg))

    # ---- the folder itself ----
    cfg_folders, cfg_format = None, None
    cfg_path = folder / '_todo.json'
    if not cfg_path.exists():
        add('_todo.json', 'WARN', 'missing (the app creates it; folder order is lost)')
    else:
        try:
            cfg = json.loads(cfg_path.read_text(encoding='utf-8-sig'))
            cfg_format = cfg.get('format')
            if cfg_format not in DATA_FORMATS:
                add('_todo.json', 'ERROR', f'format is {cfg_format!r}, expected one of ' + ', '.join(map(str, DATA_FORMATS)))
            cfg_folders = cfg.get('folders')
            if not isinstance(cfg_folders, list):
                add('_todo.json', 'WARN', 'no "folders" list'); cfg_folders = None
            tod = cfg.get('today')                       # R2-38: the Today section's own order, display only
            if tod is not None and not (isinstance(tod, dict) and isinstance(tod.get('date'), str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', tod['date'])
                                        and isinstance(tod.get('order'), list) and all(isinstance(i, str) for i in tod['order'])):
                add('_todo.json', 'WARN', '"today" should be {"date": "YYYY-MM-DD", "order": [task ids]} (the app ignores it otherwise)')
        except Exception as e:
            add('_todo.json', 'ERROR', f'not valid JSON: {e}')

    tasks, texts = [], {}
    dirs_on_disk = set()
    for f in sorted(folder.rglob('*')):
        rel = f.relative_to(folder).as_posix()
        segs = rel.split('/')
        if any(s.startswith('.') for s in segs):        # .trash and other hidden folders: not ours to check
            continue
        if f.is_dir():
            if len(segs) <= MAX_DEPTH and not is_hidden(segs[-1]):
                dirs_on_disk.add(rel)
            elif len(segs) > MAX_DEPTH:
                add(rel + '/', 'WARN', f'folder nested deeper than {MAX_DEPTH} level(s): the app ignores what is in it')
            continue
        name = segs[-1]
        if rel == '_todo.json' or is_hidden(name) and len(segs) == 1:
            continue
        if not name.lower().endswith('.md'):
            add(rel, 'WARN', 'not a task file: keep other files (images, HTML, outputs) out of the task folder')
            continue
        if name.lower() == 'readme.md' or is_hidden(name):
            continue
        if len(segs) - 1 > MAX_DEPTH or any(is_hidden(s) for s in segs[:-1]):
            add(rel, 'WARN', 'task file in a nested or hidden folder: the app does not see it')
            continue
        raw = f.read_bytes()
        tasks.append({'p': rel, 'dir': '/'.join(segs[:-1]), 'raw': raw, 'fm': {}})
        text = raw.decode('utf-8', 'replace').replace('\r\n', '\n').removeprefix('\ufeff')
        m = FM_RE.match(text)
        if m:
            texts[rel] = m[1]

    # the guidance file for other Claudes (R2-25): the folder copy must match the repo's master copy
    if MASTER_README.exists():
        master = MASTER_README.read_text(encoding='utf-8').replace('\r\n', '\n')
        copies = [f for f in folder.iterdir() if f.is_file() and f.name.lower() in ('readme.md', 'claude.md')]
        if not copies:
            add('README.md', 'info', f'no guidance file for other Claudes: copy {MASTER_README.relative_to(ROOT).as_posix()} here')
        for f in copies:
            if f.read_text(encoding='utf-8-sig').replace('\r\n', '\n') != master:
                add(f.name, 'WARN', f'differs from the master copy {MASTER_README.relative_to(ROOT).as_posix()}: '
                                    'edit the master, then copy it here')

    if cfg_folders is not None:
        for d in sorted(dirs_on_disk - set(cfg_folders)):
            add(d + '/', 'info', 'folder not listed in _todo.json (the app adds it at the end of the order)')

    try:
        res = subprocess.run(['node', '-e', NODE_PARSER, str(JSYAML)], input=json.dumps(texts), capture_output=True,
                             text=True, encoding='utf-8', check=True)
    except FileNotFoundError:
        sys.exit('Needs Node.js (node) on the PATH: it parses frontmatter with the app\'s own js-yaml.')
    except subprocess.CalledProcessError as e:
        sys.exit('The YAML parser failed:\n' + e.stderr)
    parsed = json.loads(res.stdout)

    # ---- each file on its own ----
    for t in tasks:
        p, raw = t['p'], t['raw']
        if raw.startswith(b'\xef\xbb\xbf'):
            add(p, 'WARN', 'starts with a byte-order mark (BOM): builds before 2026-11-15a do not see its frontmatter '
                           '(save as UTF-8 without BOM)')
        try:
            raw.decode('utf-8')
        except UnicodeDecodeError:
            add(p, 'ERROR', 'not valid UTF-8')
        if b'\r\n' in raw and re.search(rb'(?<!\r)\n', raw):
            add(p, 'WARN', 'mixed LF and CRLF line endings')
        if p not in parsed:
            add(p, 'ERROR', 'no frontmatter (the file must start with a --- line, then keys, then ---)'); continue
        if 'err' in parsed[p]:
            hint = '. A value with ": " or starting with a special character must be quoted, e.g. title: \'A: b\''
            add(p, 'ERROR', f'YAML does not parse, so the app opens it read-only: {parsed[p]["err"]}{hint}'); continue
        fm = t['fm'] = parsed[p]['fm']
        top = re.findall(r'^([^\s#:][^:]*?)\s*:', texts[p], re.M)
        for k, c in Counter(top).items():
            if c > 1:
                add(p, 'ERROR', f'key "{k}" appears {c} times')
        for k in ('id', 'title', 'status'):
            if k not in fm:
                add(p, 'ERROR', f'missing {k}:')
        tid = fm.get('id')
        if tid is not None and not (isinstance(tid, str) and re.fullmatch(r't-\d{8}-[a-z0-9]{4}', tid)):
            add(p, 'WARN', f'id {tid!r} is not in the form t-YYYYMMDD-xxxx (4 lowercase letters/digits)')
        if 'title' in fm and not str(fm['title'] or '').strip():
            add(p, 'ERROR', 'empty title')
        elif 'title' in fm and not isinstance(fm['title'], str):
            add(p, 'WARN', f'title {fm["title"]!r} is read as a {type(fm["title"]).__name__}: quote it')
        st = fm.get('status')
        if 'status' in fm and st not in STATUSES:
            add(p, 'ERROR', f'status {st!r}: must be one of {", ".join(STATUSES)}')
        if 'prefix' in fm and fm['prefix'] not in PREFIXES:
            add(p, 'ERROR', f'prefix {fm["prefix"]!r}: must be one of {", ".join(PREFIXES)}')
        unknown = [k for k in fm if k not in KNOWN]
        if 'list' in unknown:
            add(p, 'WARN', f'stray list: {fm["list"]!r} (format 4 has no list:; the folder is the list)')
        for k in unknown:
            if k != 'list':
                add(p, 'WARN', f'unknown key {k}: {fm[k]!r} (the app keeps it but flags it)')
        known = [k for k in fm if k in KNOWN]
        if known != sorted(known, key=KNOWN.index):
            add(p, 'WARN', 'keys out of order: ' + ', '.join(known) + ' (expected order: ' + ', '.join(KNOWN) + ')')
        for k in ('due', 'completed'):
            if k in fm and not ymd(fm[k]):
                add(p, 'ERROR', f'{k} {fm[k]!r} is not a real YYYY-MM-DD date')
        if 'order' not in fm:
            add(p, 'info', 'no order: (the app adds one when it saves)')
        elif isinstance(fm['order'], bool) or not isinstance(fm['order'], (int, float)):
            add(p, 'WARN', f'order {fm["order"]!r} is not a number')
        if 'collections' in fm and not isinstance(fm['collections'], list):
            add(p, 'WARN', f'collections {fm["collections"]!r} should be a list, e.g. [a, b]')
        elif isinstance(fm.get('collections'), list):   # R2-26: tags are plain words; a # would start a YAML comment
            for g in fm['collections']:
                if isinstance(g, str) and g.lstrip().startswith('#'):
                    add(p, 'WARN', f'tag {g!r} starts with #: tags are plain words without # (the app drops a typed #)')
        for k in ('parent', 'series', 'demoted_into', 'repeat', 'prefix'):
            if k in fm and not isinstance(fm[k], str):
                add(p, 'WARN', f'{k} {fm[k]!r} is not plain text')
        if st == 'done' and 'completed' not in fm:
            add(p, 'WARN', 'status done but no completed: date')
        if st in ('open', 'active') and 'completed' in fm:
            add(p, 'WARN', f'status {st} but has completed: (remove it when a task is reopened)')
        if 'demoted_into' in fm and st != 'archived':
            add(p, 'WARN', 'demoted_into on a task that is not archived')
        if 'repeat' in fm:
            r = parse_repeat(fm['repeat'])
            if not r:
                add(p, 'ERROR', f'repeat {fm["repeat"]!r} is not a phrase the app understands (it checks off without repeating)')
            elif 'due' not in fm:
                add(p, 'info', 'repeat: without a due: date does nothing until there is one')
            elif st == 'done' and r['freq']:
                add(p, 'WARN', 'done but still has repeat: (a finished task or kept copy loses repeat:)')
            elif ymd(fm.get('due')) and (why := off_schedule(r, ymd(fm['due']))):
                add(p, 'info', f'due {fm["due"]} is off its schedule: {why} (fine if moved on purpose)')

        # reminders (R2-22, data format 5; R3-1, data format 6)
        if 'remind' in fm:
            v = fm['remind']
            line = re.search(r'^remind[ \t]*:[ \t]*(.*)$', texts[p], re.M)
            vals = v if isinstance(v, list) else [] if v in (None, '') else [v]
            if not vals:
                add(p, 'WARN', 'empty remind: (no reminders = no remind line at all)')
            for e in vals:
                r = remind_parse(e)
                if not r:
                    add(p, 'ERROR', f'remind {e!r} does not fit "YYYY-MM-DD[ HH:MM][ silent][ due-2[@HH:MM]]" (24-hour local time): it never rings')
                elif r['rule']:
                    if not ymd(fm.get('due')):
                        add(p, 'WARN', f'remind {e!r} is relative to the due date, but there is no due date')
                        continue
                    want = (ymd(fm['due']) + datetime.timedelta(days=r['rule'][0])).isoformat()
                    if r['d'] == want and r['hm'] in ('', r['rule'][1]):
                        continue                                    # as the rule says, or dismissed (the time is gone)
                    if (r['d'], r['hm']) < (want, r['rule'][1]):
                        add(p, 'WARN', f'remind {e!r} is earlier than its rule says ({want} {r["rule"][1]}'.rstrip() + '): was due changed without rebuilding it?')
                    else:
                        add(p, 'info', f'remind {e!r} is later than its rule says ({want} {r["rule"][1]}'.rstrip() + '): snoozed or moved, or due was changed without rebuilding it')
            if isinstance(v, list):
                if line and not line[1].lstrip().startswith('['):
                    add(p, 'WARN', 'several reminders must be one flow list on the remind line, e.g. remind: [a, b]')
                if [str(e) for e in v] != sorted(set(str(e) for e in v)):
                    add(p, 'WARN', 'remind list is not sorted, or has duplicates')
            if cfg_format == 4 and vals:
                add(p, 'WARN', '_todo.json still says format 4 but this task has reminders (the app writes 5 first)')
            if cfg_format in (4, 5) and any(remind_parse(e) and not re.fullmatch(r'\S+ \d\d:\d\d', e) for e in vals):
                add(p, 'WARN', f'_todo.json still says format {cfg_format} but this task has a date-only, silent or relative reminder (the app writes 6 first)')
            if st in ('done', 'archived') and vals:
                add(p, 'info', f'remind on a {st} task: it never rings')
            elif st in ('open', 'active'):
                now = datetime.datetime.now().strftime('%Y-%m-%d %H:%M')
                past = [e for e in vals if (r := remind_parse(e)) and r['hm'] and f"{r['d']} {r['hm']}" < now]
                if past:
                    add(p, 'info', 'reminder in the past, not answered yet: ' + ', '.join(past))
        if 'remind_text' in fm:
            if not isinstance(fm['remind_text'], str):
                add(p, 'WARN', f'remind_text {fm["remind_text"]!r} is not plain text: quote it')
            elif not fm['remind_text'].strip():
                add(p, 'info', 'empty remind_text: (leave the line out; the title is spoken)')
            if 'remind' not in fm:
                add(p, 'info', 'remind_text without remind: (nothing to ring)')
            if cfg_format == 4:
                add(p, 'WARN', '_todo.json still says format 4 but this task has remind_text (the app writes 5 first)')

    # ---- across files ----
    ids = defaultdict(list)
    for t in tasks:
        if isinstance(t['fm'].get('id'), str):
            ids[t['fm']['id']].append(t)
    for i, ts in ids.items():
        if len(ts) > 1:
            for t in ts:
                add(t['p'], 'ERROR', f'duplicate id {i}: also in ' + ', '.join(o['p'] for o in ts if o is not t))
    by_id = {i: ts[0] for i, ts in ids.items()}
    for t in tasks:
        fm, p = t['fm'], t['p']
        par = fm.get('parent')
        if par:
            if par == fm.get('id'):
                add(p, 'ERROR', 'parent is the task itself')
            elif par not in by_id:
                add(p, 'WARN', f'parent {par} not found (the task shows at the top level)')
            elif by_id[par]['dir'] != t['dir']:
                add(p, 'ERROR', f'parent is in another folder ({by_id[par]["p"]}): a task and its subtasks share a folder')
        if fm.get('demoted_into') and fm['demoted_into'] not in by_id:
            add(p, 'info', f'demoted_into {fm["demoted_into"]} not found')
        if fm.get('series') and fm['series'] not in by_id:
            add(p, 'info', f'series {fm["series"]} has no task with that id any more')
    titles = defaultdict(list)
    for t in tasks:
        if t['fm'].get('status') in ('open', 'active') and isinstance(t['fm'].get('title'), str):
            titles[(t['dir'], t['fm']['title'].strip().lower())].append(t['p'])
    for (_, title), ps in titles.items():
        if len(ps) > 1:
            for p in ps:
                add(p, 'info', 'possible duplicate: same title and folder as ' + ', '.join(q for q in ps if q != p))

    # ---- report ----
    rank = {'ERROR': 0, 'WARN': 1, 'info': 2}
    counts = Counter(lv for v in found.values() for lv, _ in v)
    shown = 0
    for p in sorted(found):
        items = sorted((x for x in found[p] if not (quiet and x[0] == 'info')), key=lambda x: rank[x[0]])
        if items:
            shown += 1
            print(p)
            for lv, msg in items:
                print(f'   {lv:5} {msg}')
    print(f'\n{folder}: {len(tasks)} task files, {counts["ERROR"]} errors, {counts["WARN"]} warnings, '
          f'{counts["info"]} info' + (' (hidden by --quiet)' if quiet and counts['info'] else ''))
    sys.exit(1 if counts['ERROR'] or counts['WARN'] else 0)


if __name__ == '__main__':
    main()
