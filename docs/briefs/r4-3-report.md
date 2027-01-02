# R4-3 report: SQLite trial
**Branch:** `r4-3-sqlite-trial`. A trial next to the app: `src/` and `app/` are unchanged, so there is no new build.

## Result
**SQL can drive the list.** It gives exactly today's lists, and it works from disk and with the Network lock on. The gain is flexibility, not speed, as expected.

- **Same lists:** 23,040 views (4 made-up folders of about 280 awkward tasks each; every folder and Today, each sort, tag and folder filters, Show done, archived, 9 searches), before and after 150 single changes. Same tasks, same order, no difference.
- **Today's date** comes from the device, not from SQLite. Tested at 7:30 pm in Los Angeles, when it's already tomorrow in UTC.

## Engine: the official one
| | `@sqlite.org/sqlite-wasm` 3.55.0 | `sql.js` 1.17.0 |
|---|---|---|
| Size, and compressed for download | 1.43 MB, 0.59 MB | 0.98 MB, 0.44 MB |
| Fill 10,000 simple rows | 107 ms | 60 ms |
| From disk, Network lock on | yes, through its own hook | yes |
| Stops an endless query | **yes** (after 0.3 s) | no |
| Refuses everything except reading | **yes** | only a switch that a query can turn off |
| Sorts titles and tags as HTA does | **yes** | not built in |

The last three decide it, because in R4-4 the queries are files that anyone with access to the folder can change.

## Times (milliseconds, middle of 3 runs, headless Chromium on Geoff's PC)
| | 1,000 | 5,000 | 10,000 tasks | 5,000, processor 4x slower |
|---|---|---|---|---|
| Start the engine (once per start) | 90 | 93 | 88 | 568 |
| Fill the index | 32 | 163 | 346 | 843 |
| One task changed | 1 | 1 | 1 | 6 |
| A short query | 1 | 3 | 6 | 12 |
| Today's folder list, as SQL | 5 | 36 | 71 | 127 |
| HTA now: choose and sort the same list | 0.4 | 1 | 2 | 3 |
| HTA now: the whole redraw | 32 | 202 | 660 | 1319 |

"4x slower" only imitates a phone. At 100 tasks it took 474 ms to start the engine, 26 ms to fill and under 7 ms per query.

**Where the redraw time goes:** not in choosing and sorting, but in building the rows (398 of 660 ms at 10,000 tasks) and putting them on screen (246 ms). For every row HTA looks through all tasks to find its subtasks. That could be fixed on its own, without SQL (not part of this step).

## For R4-4, if it goes ahead
1. **Parents:** today a parent also shows when only a subtask matches. In a short query that parent isn't in the result, so it has no place in the order. HTA has to add it; where it goes needs a decision.
2. **A second statement** after the first is ignored now. It should give a message.
3. **The 0.3 s limit** may be too short on a phone with thousands of tasks. Check with the phone's numbers.
4. **The engine can start after the first list is on screen,** so opening HTA needn't get slower. Not tried yet.
5. **The work PC:** the engine is a large file nobody can read, which makes HTA harder to get approved. If R4-5 removes today's sort and filter popups, HTA No Cloud Service can't do without it. Decide that before R4-5.
6. **An oddity in today's list,** copied exactly: a parent shows for a match in a sub-subtask whose own parent is hidden (done), so you can't see why.

## Not checked
- **A real phone.** The page `trial/sqlite/` is ready: made-up tasks, no connection, nothing saved. A phone can only open it once it's on `main`.
- Memory use. Other browsers than Chromium.

## Try it
- `python tests/sqlite_trial.py compare [--seed N]` and `python tests/sqlite_trial.py times [--cpu 4]`
- `http://localhost:8000/trial/sqlite/`, or open `trial/sqlite/index.html` from disk.
