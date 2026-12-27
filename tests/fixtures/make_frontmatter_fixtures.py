"""Writes tests/fixtures/frontmatter/: the shared task-file fixtures (R2-22, rule 13). The expected outputs are written by hand
here (they are the contract); HTA (tests/run_tests.py r222) and HTA Alarms (android/core tests) must both reproduce them."""
import json, pathlib
D = pathlib.Path(__file__).resolve().parent / 'frontmatter'   # run: python tests/fixtures/make_frontmatter_fixtures.py
cases = []
def case(name, text, parsed, edits):
    (D / f'{name}.md').write_bytes(text.encode('utf-8'))
    out = []
    for i, (op, exp) in enumerate(edits, 1):
        e = dict(op)
        if exp is None: e['expect'] = None
        elif exp == 'GONE': e['expect'] = 'gone'
        else:
            fn = f'{name}.{i}.md'; (D / 'expected' / fn).write_bytes(exp.encode('utf-8')); e['expect'] = fn
        out.append(e)
    cases.append({'name': name, 'file': f'{name}.md', 'parsed': parsed, 'edits': out})

def P(id, title, status='open', due='', remind=(), text='', repeat=''):
    return {'id': id, 'title': title, 'status': status, 'due': due, 'remind': list(remind), 'remind_text': text, 'repeat': repeat}

# 1 CRLF, scalar remind, unknown key
base = "---\r\nid: t-20261114-crlf\r\ntitle: Pay rent\r\nstatus: open\r\norder: 2\r\ndue: 2026-11-14\r\nremind: 2026-11-14 17:00\r\nflavor: mint\r\n---\r\nNotes line 1\r\n- [ ] item\r\n"
case('crlf-scalar', base, P('t-20261114-crlf', 'Pay rent', due='2026-11-14', remind=['2026-11-14 17:00']), [
  ({'op': 'remove', 'entry': '2026-11-14 17:00'}, base.replace("remind: 2026-11-14 17:00\r\n", "")),
  ({'op': 'replace', 'entry': '2026-11-14 17:00', 'to': '2026-11-14 17:10'}, base.replace("17:00", "17:10")),
  ({'op': 'add', 'to': '2026-11-14 09:00'}, base.replace("remind: 2026-11-14 17:00", "remind: [2026-11-14 09:00, 2026-11-14 17:00]")),
])
# 2 LF, odd key order, unknown keys in between, flow list
base = "---\nstatus: active\nid: t-20261114-odd\nx-source: claude\ntitle: Water the plants\nremind: [2026-11-15 08:00, 2026-11-14 18:30]\norder: 1.5\ndue: 2026-11-15\ncustom:\n  nested: true\n---\n\nBody.\n"
case('odd-order-list', base, P('t-20261114-odd', 'Water the plants', status='active', due='2026-11-15', remind=['2026-11-15 08:00', '2026-11-14 18:30']), [
  ({'op': 'remove', 'entry': '2026-11-14 18:30'}, base.replace("remind: [2026-11-15 08:00, 2026-11-14 18:30]", "remind: 2026-11-15 08:00")),
  ({'op': 'replace', 'entry': '2026-11-15 08:00', 'to': '2026-11-14 08:00'}, base.replace("remind: [2026-11-15 08:00, 2026-11-14 18:30]", "remind: [2026-11-14 08:00, 2026-11-14 18:30]")),
  ({'op': 'add', 'to': '2026-11-16 08:00'}, base.replace("remind: [2026-11-15 08:00, 2026-11-14 18:30]", "remind: [2026-11-14 18:30, 2026-11-15 08:00, 2026-11-16 08:00]")),
])
# 3 quoted title, quoted remind entry, remind_text after
base = "---\nid: t-20261114-quo\ntitle: 'Call: the dentist'\nstatus: open\norder: 1\ndue: 2026-11-20\nremind: \"2026-11-19 09:00\"\nremind_text: \"Call the dentist, it's about the crown\"\nrepeat: yearly\n---\n"
case('quoted', base, P('t-20261114-quo', 'Call: the dentist', due='2026-11-20', remind=['2026-11-19 09:00'], text="Call the dentist, it's about the crown", repeat='yearly'), [
  ({'op': 'remove', 'entry': '2026-11-19 09:00'}, base.replace('remind: "2026-11-19 09:00"\n', '')),
  ({'op': 'add', 'to': '2026-11-20 08:00'}, base.replace('remind: "2026-11-19 09:00"', 'remind: ["2026-11-19 09:00", 2026-11-20 08:00]')),
  ({'op': 'replace', 'entry': '2026-11-19 09:00', 'to': '2026-11-19 10:00'}, base.replace('remind: "2026-11-19 09:00"', 'remind: 2026-11-19 10:00')),
])
# 4 BOM, no remind: add after due
base = "﻿---\nid: t-20261114-bom\ntitle: Notepad file\nstatus: open\norder: 3\ndue: 2026-12-01\nrepeat: monthly\n---\nbody\n"
case('bom', base, P('t-20261114-bom', 'Notepad file', due='2026-12-01', repeat='monthly'), [
  ({'op': 'add', 'to': '2026-12-01 07:45'}, base.replace("due: 2026-12-01\n", "due: 2026-12-01\nremind: 2026-12-01 07:45\n")),
  ({'op': 'remove', 'entry': '2026-12-01 07:45'}, 'GONE'),
])
# 5 no trailing newline, no due: add after the last of id..order
base = "---\nid: t-20261114-nonl\ntitle: No newline\nstatus: open\norder: 1\nseries: t-x\ncompleted: 2026-11-01\n---"
case('no-trailing-newline', base, P('t-20261114-nonl', 'No newline'), [
  ({'op': 'add', 'to': '2026-11-14 12:00'}, base.replace("order: 1\n", "order: 1\nremind: 2026-11-14 12:00\n")),
])
# 6 invalid entry kept
base = "---\nid: t-20261114-bad\ntitle: Half bad\nstatus: open\nremind: [2026-11-14 17:00, next tuesday]\n---\n"
case('invalid-entry', base, P('t-20261114-bad', 'Half bad', remind=['2026-11-14 17:00', 'next tuesday']), [
  ({'op': 'remove', 'entry': '2026-11-14 17:00'}, base.replace("[2026-11-14 17:00, next tuesday]", "next tuesday")),
  ({'op': 'replace', 'entry': '2026-11-14 17:00', 'to': '2026-11-15 17:00'}, base.replace("[2026-11-14 17:00, next tuesday]", "[2026-11-15 17:00, next tuesday]")),
])
# 7 a whole invalid scalar
base = "---\nid: t-20261114-bad2\ntitle: All bad\nstatus: open\nremind: 2026-02-30 25:00\n---\n"
case('invalid-scalar', base, P('t-20261114-bad2', 'All bad', remind=['2026-02-30 25:00']), [
  ({'op': 'add', 'to': '2026-11-14 08:00'}, base.replace("remind: 2026-02-30 25:00", "remind: [2026-02-30 25:00, 2026-11-14 08:00]")),
])
# 8 body containing --- and a remind: line; block list in the frontmatter
base = "---\nid: t-20261114-body\ntitle: Dashes in the body\nstatus: open\nremind:\n  - 2026-11-20 08:00\n  - 2026-11-21 08:00\nzeta: last\n---\nIntro\n\n---\n\nremind: 2020-01-01 10:00\n---\n"
case('body-dashes-block-list', base, P('t-20261114-body', 'Dashes in the body', remind=['2026-11-20 08:00', '2026-11-21 08:00']), [
  ({'op': 'remove', 'entry': '2026-11-20 08:00'}, base.replace("remind:\n  - 2026-11-20 08:00\n  - 2026-11-21 08:00\n", "remind: 2026-11-21 08:00\n")),
  ({'op': 'remove', 'entry': '2026-11-21 08:00'}, base.replace("remind:\n  - 2026-11-20 08:00\n  - 2026-11-21 08:00\n", "remind: 2026-11-20 08:00\n")),
])
# 9 block list at column 0, CRLF, comment on a key line
base = "---\r\nid: t-20261114-col0\r\ntitle: Column zero\r\nstatus: open # a comment\r\nremind:\r\n- 2026-11-22 06:30\r\nrepeat: daily\r\ndue: 2026-11-22\r\n---\r\n"
case('crlf-col0-list', base, P('t-20261114-col0', 'Column zero', due='2026-11-22', remind=['2026-11-22 06:30'], repeat='daily'), [
  ({'op': 'replace', 'entry': '2026-11-22 06:30', 'to': '2026-11-22 06:45'}, base.replace("remind:\r\n- 2026-11-22 06:30\r\n", "remind: 2026-11-22 06:45\r\n")),
])
# 10 comment after the remind value
base = "---\nid: t-20261114-cmt\ntitle: Comment\nstatus: open\nremind: 2026-11-14 17:00 # ask Geoff\n---\n"
case('remind-comment', base, P('t-20261114-cmt', 'Comment', remind=['2026-11-14 17:00']), [
  ({'op': 'replace', 'entry': '2026-11-14 17:00', 'to': '2026-11-14 18:00'}, base.replace("remind: 2026-11-14 17:00 # ask Geoff", "remind: 2026-11-14 18:00")),
])
# 11 no frontmatter → refused
base = "Just a note\n\n- [ ] no frontmatter\n"
case('no-frontmatter', base, {'noFrontmatter': True}, [({'op': 'add', 'to': '2026-11-14 08:00'}, None)])
# 12 two remind keys → refused
base = "---\nid: t-20261114-dup\ntitle: Twice\nremind: 2026-11-14 08:00\nremind: 2026-11-14 09:00\n---\n"
case('duplicate-remind', base, {'unreadable': True}, [({'op': 'remove', 'entry': '2026-11-14 08:00'}, None)])
# 13 done task with reminder (never rings) and a map value for remind
base = "---\nid: t-20261114-done\ntitle: Finished\nstatus: done\nremind: 2026-11-14 08:00\ncompleted: 2026-11-13\n---\n"
case('done-task', base, P('t-20261114-done', 'Finished', status='done', remind=['2026-11-14 08:00']), [
  ({'op': 'remove', 'entry': '2026-11-14 08:00'}, base.replace("remind: 2026-11-14 08:00\n", "")),
])
base = "---\nid: t-20261114-map\ntitle: Map value\nstatus: open\nremind: {at: 2026-11-14 08:00}\n---\n"
case('map-value', base, {**P('t-20261114-map', 'Map value', remind=['{"at":"2026-11-14 08:00"}']), 'remindLine': None}, [({'op': 'add', 'to': '2026-11-14 09:00'}, None)])
# 14 empty remind key: remind: [] and add
base = "---\nid: t-20261114-empty\ntitle: Empty list\nstatus: open\ndue: 2026-11-30\nremind: []\nremind_text: Bring the forms\n---\n"
case('empty-list', base, P('t-20261114-empty', 'Empty list', due='2026-11-30', text='Bring the forms'), [
  ({'op': 'add', 'to': '2026-11-30 08:00'}, base.replace("remind: []", "remind: 2026-11-30 08:00")),
])
# 15 " #" inside quoted values (not a comment) and real comments after them
base = "---\nid: t-20261221-hash\ntitle: 'Call re: order #123' # the shop\nstatus: open\norder: 1\nremind: [2026-11-14 08:00, '2026-11-14 09:00'] # two\nremind_text: \"Take pill #2\"\n---\n"
case('hash-in-quotes', base, P('t-20261221-hash', 'Call re: order #123', remind=['2026-11-14 08:00', '2026-11-14 09:00'], text='Take pill #2'), [
  ({'op': 'remove', 'entry': '2026-11-14 08:00'}, base.replace("remind: [2026-11-14 08:00, '2026-11-14 09:00'] # two", "remind: '2026-11-14 09:00'")),
])
# ---- data format 6 (R3-1, R3-2): date-only, silent and relative entries. Ops: dismiss / snooze = the answer to a ringing
# reminder; due = the due date changed (only the remind line is patched here; '' = removed), "now" decides what is past;
# done = one plain task checked off on that day (status, completed, reminders).
def D6(entry): return {'op': 'dismiss', 'entry': entry}
def Z6(entry, to): return {'op': 'snooze', 'entry': entry, 'to': to}
def U6(due, now): return {'op': 'due', 'due': due, 'now': now}
def X6(day): return {'op': 'done', 'date': day}
# 16 every kind in one list, LF
L = "remind: [2026-12-27, 2026-12-28 17:00 silent, 2026-12-29 12:00 due-2@12:00]"
base = "---\nid: t-20261226-mix6\ntitle: File the taxes\nstatus: open\norder: 1\ndue: 2026-12-31\n" + L + "\nremind_text: Taxes\nflavor: mint\n---\nBody\n"
case('f6-every-kind', base, P('t-20261226-mix6', 'File the taxes', due='2026-12-31', remind=['2026-12-27', '2026-12-28 17:00 silent', '2026-12-29 12:00 due-2@12:00'], text='Taxes'), [
  (D6('2026-12-28 17:00 silent'), base.replace(L, "remind: [2026-12-27, 2026-12-28, 2026-12-29 12:00 due-2@12:00]")),
  (D6('2026-12-29 12:00 due-2@12:00'), base.replace(L, "remind: [2026-12-27, 2026-12-28 17:00 silent, 2026-12-29 due-2@12:00]")),
  (Z6('2026-12-28 17:00 silent', '2026-12-28 17:10'), base.replace(L, "remind: [2026-12-27, 2026-12-28 17:10 silent, 2026-12-29 12:00 due-2@12:00]")),
  (Z6('2026-12-29 12:00 due-2@12:00', '2026-12-29 12:10'), base.replace(L, "remind: [2026-12-27, 2026-12-28 17:00 silent, 2026-12-29 12:10 due-2@12:00]")),
  (U6('2027-01-05', '2026-12-26 10:00'), base.replace(L, "remind: [2026-12-27, 2026-12-28 17:00 silent, 2027-01-03 12:00 due-2@12:00]")),
  (U6('2026-12-27', '2026-12-26 10:00'), base.replace(L, "remind: [2026-12-25 due-2@12:00, 2026-12-27, 2026-12-28 17:00 silent]")),
  (U6('', '2026-12-26 10:00'), base.replace(L, "remind: [2026-12-27, 2026-12-28 17:00 silent, 2026-12-29 12:00]")),
  (X6('2026-12-28'), base.replace(L + "\n", "").replace("status: open", "status: done").replace("flavor: mint\n", "completed: 2026-12-28\nflavor: mint\n")),
  (D6('2026-12-28 17:00'), 'GONE'),
])
# 17 dismissing fixed ones: the date stays, or nothing when the task has another reminder that day; the same minute = one answer
base = "---\nid: t-20261226-day6\ntitle: Same day\nstatus: open\nremind: [2026-12-28 09:00, 2026-12-28 17:00]\n---\n"
case('f6-same-day', base, P('t-20261226-day6', 'Same day', remind=['2026-12-28 09:00', '2026-12-28 17:00']), [
  (D6('2026-12-28 09:00'), base.replace("[2026-12-28 09:00, 2026-12-28 17:00]", "2026-12-28 17:00")),
])
base = "---\nid: t-20261226-min6\ntitle: Same minute\nstatus: open\ndue: 2026-12-28\nremind: [2026-12-28 09:00, 2026-12-28 09:00 due+0@09:00, 2026-12-28 09:00 silent]\n---\n"
R = "[2026-12-28 09:00, 2026-12-28 09:00 due+0@09:00, 2026-12-28 09:00 silent]"
case('f6-same-minute', base, P('t-20261226-min6', 'Same minute', due='2026-12-28', remind=['2026-12-28 09:00', '2026-12-28 09:00 due+0@09:00', '2026-12-28 09:00 silent']), [
  (D6('2026-12-28 09:00'), base.replace(R, "2026-12-28 due+0@09:00")),
  (Z6('2026-12-28 09:00 silent', '2026-12-28 10:00'), base.replace(R, "[2026-12-28 10:00, 2026-12-28 10:00 due+0@09:00, 2026-12-28 10:00 silent]")),
])
# 18 a single fixed one, CRLF, BOM, comment
base = "\ufeff---\r\nid: t-20261226-one6\r\ntitle: One # really\r\nstatus: active # started\r\nremind: 2026-12-28 17:00 silent # quiet\r\nzeta: 1\r\n---\r\nremind: not this\r\n"
case('f6-crlf-bom-comment', base, P('t-20261226-one6', 'One', status='active', remind=['2026-12-28 17:00 silent']), [
  (D6('2026-12-28 17:00 silent'), base.replace("remind: 2026-12-28 17:00 silent # quiet", "remind: 2026-12-28")),
  (Z6('2026-12-28 17:00 silent', '2026-12-29 17:00'), base.replace("remind: 2026-12-28 17:00 silent # quiet", "remind: 2026-12-29 17:00 silent")),
  (X6('2026-12-28'), base.replace("remind: 2026-12-28 17:00 silent # quiet\r\n", "").replace("status: active # started\r\n", "status: done\r\ncompleted: 2026-12-28\r\n")),
])
# 19 a repeating task: silent stays in the rule of a dismissed relative entry; a dismissed one comes back with the next due date
base = "---\nid: t-20261226-rep6\ntitle: Pills\nstatus: open\norder: 1\ndue: 2026-12-28\nremind: [2026-12-28 due+0@08:00, 2026-12-29 silent due+1@20:30]\nrepeat: daily\n---\n"
R = "[2026-12-28 due+0@08:00, 2026-12-29 silent due+1@20:30]"
case('f6-rules', base, P('t-20261226-rep6', 'Pills', due='2026-12-28', remind=['2026-12-28 due+0@08:00', '2026-12-29 silent due+1@20:30'], repeat='daily'), [
  (U6('2026-12-29', '2026-12-28 12:00'), base.replace(R, "[2026-12-29 08:00 due+0@08:00, 2026-12-30 20:30 silent due+1@20:30]")),
  (U6('2026-12-29', '2026-12-29 08:00'), base.replace(R, "[2026-12-29 due+0@08:00, 2026-12-30 20:30 silent due+1@20:30]")),
  (U6('', '2026-12-28 12:00'), base.replace(R, "[2026-12-28, 2026-12-29]")),
])
# 20 date-only rules across a leap day and a year; block list with comments
base = "---\nid: t-20261226-leap\ntitle: Leap\nstatus: open\ndue: 2028-03-02\nremind: # two\n  - 2028-02-29 due-2 # early\n  - \"2028-03-05 due+3\"\n---\n"
B = "remind: # two\n  - 2028-02-29 due-2 # early\n  - \"2028-03-05 due+3\"\n"
case('f6-date-only-rules', base, P('t-20261226-leap', 'Leap', due='2028-03-02', remind=['2028-02-29 due-2', '2028-03-05 due+3']), [
  (U6('2027-03-02', '2026-12-26 10:00'), base.replace(B, "remind: [2027-02-28 due-2, 2027-03-05 due+3]\n")),
  (U6('2027-12-31', '2026-12-26 10:00'), base.replace(B, "remind: [2027-12-29 due-2, 2028-01-03 due+3]\n")),
  ({'op': 'remove', 'entry': '2028-02-29 due-2'}, base.replace(B, "remind: \"2028-03-05 due+3\"\n")),
])
# 21 entries that don't fit the grammar: never answered, never rebuilt, kept by Done
BAD = ['2026-12-28 25:00', '2026-12-28 17:00 loud', '2026-12-28 due', '2026-12-28 due-2@24:10', '2026-12-28 silent 17:00', '2026-2-3 08:00', '2026-12-28 17:00 due-2@12:00 silent']
R = "[" + ", ".join(BAD) + ", 2026-12-28 17:00]"
base = "---\nid: t-20261226-bad6\ntitle: Odd ones\nstatus: open\ndue: 2026-12-30\nremind: " + R + "\n---\n"
case('f6-invalid', base, {**P('t-20261226-bad6', 'Odd ones', due='2026-12-30', remind=BAD + ['2026-12-28 17:00']), 'invalid': BAD}, [
  (D6('2026-12-28 17:00'), base.replace(R, "[" + ", ".join(sorted(BAD + ['2026-12-28'])) + "]")),
  (D6('2026-12-28 25:00'), 'GONE'),
  (U6('2027-01-01', '2026-12-26 10:00'), base.replace(R, "[" + ", ".join(sorted(BAD + ['2026-12-28 17:00'])) + "]")),
  (X6('2026-12-28'), base.replace(R, "[" + ", ".join(sorted(BAD)) + "]").replace("status: open", "status: done").replace("]\n---", "]\ncompleted: 2026-12-28\n---")),
])
# 22 Done without reminders, no status line; refused where nothing can be edited safely
base = "---\nid: t-20261226-nost\ntitle: No status\norder: 4\nseries: t-x\n---\n- [x] all done\n"
case('f6-done-no-status', base, P('t-20261226-nost', 'No status'), [
  (X6('2026-12-28'), base.replace("title: No status\n", "title: No status\nstatus: done\n").replace("series: t-x\n", "series: t-x\ncompleted: 2026-12-28\n")),
])
(D / 'cases.json').write_text(json.dumps({'about': 'Shared task-file contract fixtures (R2-22, R3-1, rule 13). Run by tests/run_tests.py (group r222) and android/core unit tests; both must produce byte-identical output.', 'rules': ['Each edit applies to the original file on its own (not chained).', 'remove/replace an entry the file does not have → "gone" (nothing written).', 'expect null → the line-level edit refuses (no frontmatter, two remind keys, a value it cannot read); the caller must not write. For parsed.unreadable / parsed.noFrontmatter cases, apply the op to an empty list.', 'dismiss / snooze / due / done (data format 6): see make_frontmatter_fixtures.py; an answer to an entry the file does not have, or that does not fit the grammar → "gone". parsed.invalid = the entries that do not fit the grammar.', 'parsed.remindLine (when present) is what the line-level reader gives where it differs from YAML (null = unreadable value).'], 'cases': cases}, indent=1, ensure_ascii=False) + '\n', encoding='utf-8', newline='\n')   # LF on every OS
print(len(cases))
