# HTML-ToDo-App

A personal task app. Every task is one Markdown file with YAML frontmatter, and people and Claude both edit the same files — on a PC and an Android phone, through OneDrive.

| Folder | What it is |
|---|---|
| `src/` | The app's source files. `python tools/build.py` joins them into `app/index.html`. Guide to the folders: [`src/README.md`](src/README.md). |
| `app/` | The app (`index.html`, built from `src/`), **v0.2.0-dev** — the MVP build in progress. Phone-first list view; tasks live in a OneDrive folder (or a local folder, or demo data). |
| `poc/` | OneDrive proof of concept (spec item R1-10, step 1). See `poc/SETUP.md`. |
| `tests/` | Automated tests (Playwright + a simulated OneDrive): `python tests/run_tests.py`. |
| `docs/specs/` | Feedback-round specs and the storage spec. |
| `CLAUDE.md`, `HANDOFF.md` | Context and working rules for Claude Code. |
| `SECURITY-REVIEW.md` | Security self-review: network destinations, library checksums, findings, and how to verify. |

Live (GitHub Pages): `https://gvd1024.github.io/html-todo-app/app/` (the app) and `https://gvd1024.github.io/html-todo-app/poc/` (the proof of concept). The last released version, v0.1.1, is tagged `v0.1.1` in git.
