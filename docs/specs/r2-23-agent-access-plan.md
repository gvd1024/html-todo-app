# R2-23 — Cloud-agent access to HTA tasks (remote MCP connector) — PARKED

**Status:** Parked (Geoff, 2026-11-25). Nothing was built, deployed or registered.
**Why parked:** the agent that asked for access (Claude Duet) turned out to be a paid product. Geoff: "going through the process of giving it access to the HTA is not worth the effort (at least not yet)".
**Standing rule while parked** (Geoff, 2026-11-25): "Where possible / feasible please try to make future changes to the HTA compatible with the duet/cloudflare access plan". This is CLAUDE.md rule 15. When a change touches the data, keep §2 and the §4.4 key allowlist up to date.
**Spec item:** round-2 spec R2-23 (summary row and decision log). This file holds the full plan so it can be picked up later without redoing the research.

Contents:
1. [Background: what was asked (2026-11-19)](#1-background-what-was-asked-2026-11-19)
2. [HTA's setup as explained to the agent](#2-htas-setup-as-explained-to-the-agent)
3. [Routes for an outside agent, compared](#3-routes-for-an-outside-agent-compared)
4. [The plan: a remote MCP server on Cloudflare Workers](#4-the-plan-a-remote-mcp-server-on-cloudflare-workers)
5. [Steps in order, with effort](#5-steps-in-order-with-effort)
6. [Open questions for Geoff](#6-open-questions-for-geoff)
7. [Before restarting: re-check list](#7-before-restarting-re-check-list)

---

## 1. Background: what was asked (2026-11-19)
- Geoff connected a Claude Duet instance to the home Claude Code session through Remote Control (`/remote-control HTA dev`).
- **First request (read-only overview):**
    - where the live data is
    - how other clients reach it
    - whether a cloud agent could use the phone's route for full create, read, update and delete (CRUD)
    - the file format and safe-edit rules
- **Second request (plan only):** a small remote MCP server on Geoff's Cloudflare account (Workers), giving the agent full CRUD on the HTA tasks in OneDrive through Microsoft Graph. No data move, and no app change.
- Both answers are kept below. Facts marked **(verify)** were from memory at the time and must be checked against current docs before any build.

---

## 2. HTA's setup as explained to the agent
### Where the live data is
- Geoff's **personal OneDrive**, folder **`HTA-Data`** (synced on the home PC; `HTML-ToDo-App` until 2026-12-22). One `.md` file per task plus `_todo.json`.
- **Data format 4** (folders, live since 2026-11-11): each folder is a list. Files at the top are in "/ (root)".
- **The old Google Drive folder `AI Brain/HTML_ToDo_Files` is not used.** It's a stale set in the old flat layout (`list:` lines), never migrated. Don't treat it as current, and don't write to it.

### How clients reach it: there is no server and no MCP
- The app is a **static single-file web page** on GitHub Pages: `https://gvd1024.github.io/html-todo-app/app/`. GitHub only serves the file; it has no API and stores no data.
- Each browser (phone home-screen app, PC Chrome) signs in with **MSAL** and calls **Microsoft Graph directly**. Nothing sits in between.
- Claude Code on the home PC edits the files through the OneDrive-synced folder, so that route needs the PC on. The phone and the web app don't.
- The work PC uses a separate local folder. Work data never touches the personal OneDrive and is never shared.

### Could a cloud agent use the phone's route?
- Not through the web app itself: it isn't an API.
- Its access comes from Geoff's sign-in token in his browser's storage, which another agent can't and shouldn't borrow.
- The real "API" is **Microsoft Graph**. An agent needs its own sign-in to Geoff's personal Microsoft account with `Files.ReadWrite`.
- Endpoints (base `https://graph.microsoft.com/v1.0`):
    - **List:** `GET /me/drive/root:/HTML-ToDo-App:/children`, then each folder's `…/HTML-ToDo-App/<Folder>:/children` (one level deep only).
    - **Read:** `GET /me/drive/items/{id}/content`. Keep the item's `eTag`.
    - **Update:** `PUT /me/drive/items/{id}/content` with `If-Match: <eTag>`. A `412` means it changed: re-read, never overwrite blindly.
    - **Create:** `PUT /me/drive/root:/HTML-ToDo-App/<Folder>/<name>.md:/content?@microsoft.graph.conflictBehavior=fail`. A `409` means the name exists: pick another.
    - **Move:** `PATCH /me/drive/items/{id}` with `parentReference` and `If-Match`.
    - **Delete:** the trash convention (below), then `DELETE` with `If-Match`.
    - **Changes:** `GET /me/drive/root:/HTML-ToDo-App:/delta`.
- **Tradeoff:** for personal accounts, `Files.ReadWrite` covers the **whole OneDrive**, not just this folder. The grant is long-lived (refresh tokens), and mistakes sync to the phone and PC within seconds.

### File format and safe-edit rules
The authoritative copy is `CLAUDE.md` → "Task file contract". In short:
- **Frontmatter keys, in order:** `id, title, status (open|active|done|archived), prefix, collections, parent, order, due, remind, remind_text, repeat, series, completed, demoted_into`.
- **The folder is the list.** There's no `list:` key any more; never add one.
- **`_todo.json`** = `{"format": 4, 5 or 6, "folders": [...]}`, optionally `"today": {"date", "order"}` (R2-38: the Today section's display order for that date), plus any other keys it already has (5 once the folder has had a reminder, 6 once it has had a date-only, silent or relative one). The connector only reads it.
- **Not tasks:** names starting with `_` or `.`, `README.md`, and anything inside `.trash/`.
- **Read right before writing** and write with `If-Match`. Keep the key order, unknown keys, line endings, and the body when only fields change.
- **Create:**
    - a unique `t-YYYYMMDD-xxxx` id
    - an S-11 slug as the file name (lowercase, dashes, ≤ 40 characters, unique ignoring case)
    - `status: open`, plus an `order` after its siblings
    - a subtask goes in its parent's folder
- **Rename:** changing the title never renames the file. Only Geoff does that in the app (⋯ → *Rename file to match title*, R2-32), as a real move, then it updates any demote link (`[↗](old.md)`) to it.
- **Tags** (`collections`, R2-26): plain words without `#`; number tags (`1`, `2`, `10`) order the day *By tags*.
- **Complete:** `status: done` plus `completed: YYYY-MM-DD`; unchecking removes `completed`. **Recurring tasks (`repeat:`) roll forward in the app.** Don't check them off by hand.
- **Move:** move the whole family (subtasks at every level) into the other folder.
- **Delete:**
    - First save the exact text as `.trash/<YYYYMMDD-HHMMSS>-<random>-<slug>.md`.
    - Add a `.json` sidecar (`path, id, title, due, parent, deletedAt, reason: deleted, by, device`).
    - Then delete the file, plus its subtasks, or ask first.
    - Or set `status: archived` instead of deleting.
- **Format check:** if `_todo.json` `format` is greater than 6, stop writing.
- **Reminders (data formats 5 and 6; R3-1, R3-2):** `remind:` holds entries `YYYY-MM-DD[ HH:MM][ silent][ due(+|-)N[@HH:MM]]` (one string or a sorted flow list); `remind_text:` is what's said. Change only the lines meant; never leave `remind:` empty. Don't write a kind the folder's format doesn't have yet (4: none; 5: only a plain date and time).
    - **Changing `due` rebuilds the relative entries in the same `If-Match` write** (HTA's `remindDue`); removing it makes them fixed.
    - **Done removes every reminder** (HTA's `donePatch`).
- **Real tasks are protected** (rule 10): show Geoff the changes first.

---

## 3. Routes for an outside agent, compared
| Route | Needs the home PC on | New grant to OneDrive | Rule enforcement | Effort |
|---|---|---|---|---|
| A. Through the home Claude Code session (Remote Control) | **Yes** | None | Home Claude applies CLAUDE.md rules | None (works today) |
| B. Agent calls Graph itself (its own OAuth or a Microsoft 365 connector) | No | Yes, whole OneDrive | **None**: the agent must follow the contract by itself | Low, but risky. Many Microsoft connectors only cover work/school accounts |
| C. **Remote MCP connector on Cloudflare Workers** (the plan below) | No | Yes, held by the Worker | **In code**: folder lock, If-Match, format guard, key allowlist, trash, rate caps | ~2.5–3.5 build days + ~1 h of Geoff's clicks |

**Recommendation at the time:** C. It works with the PC off and is the only route where the contract is enforced by code rather than by the agent's good behaviour. It also fits any future agent or client that supports remote MCP, not only Claude Duet.

---

## 4. The plan: a remote MCP server on Cloudflare Workers
### 4.1 Fit with Cloudflare
- **Unknown at the time:**
    - which account and login, and whether two-factor sign-in is on
    - any existing Workers or domains
    - the plan
    - The home PC had no Wrangler and no Cloudflare login (checked 2026-11-19).
- **Hosting:** `https://hta-mcp.<subdomain>.workers.dev` is enough. A custom domain is optional.
- **The free plan should cover it (verify):**
    - Workers: 100k requests a day, 10 ms CPU per request (waiting on Graph doesn't count).
    - KV: 100k reads and 1k writes a day. Token refreshes are about 24 writes a day.
    - SQLite-backed Durable Objects on the free plan.
- **Constraint: the free plan's ~50 outbound calls per request (verify).**
    - Listing 51 tasks naively costs 51–102 Graph calls.
    - Fix: a **Durable Object cache** of parsed frontmatter keyed by item id and eTag, kept current with Graph `delta`, like the app's device copy (`CachedStore`).
    - After a one-time warm-up, a listing costs 1–3 calls.
    - The paid Workers plan ($5 a month) removes the limit if needed.

### 4.2 Auth: Microsoft side
- **A new, separate app registration**, "HTA MCP connector":
    - account type **personal Microsoft accounts only** (`consumers`)
    - platform **Web** (a confidential client), redirect `https://<worker>/callback`
    - a **client secret** with a 12-month expiry
    - Geoff pastes the secret via `wrangler secret put` himself; Claude never sees it.
- **Why not reuse the app's registration** (`HTML-ToDo-App PoC`, a public browser client):
    - this one can be revoked independently
    - the app's registration stays secret-free
- **Scopes:** `Files.ReadWrite offline_access User.Read`. Store the rotated refresh token after every refresh.
- **`Files.ReadWrite` versus `Files.ReadWrite.AppFolder`:**

| | Files.ReadWrite + folder lock in code | AppFolder |
|---|---|---|
| Data move | None | Move to `Apps/<registration name>/`; the app's folder setting is re-pointed (the app keeps its own scope) |
| If the Microsoft token leaks | **Whole OneDrive** | Only the app folder |
| If the Claude-side token leaks | Limited to HTML-ToDo-App by code | Same |
| Downsides | Relies on the Worker's code and Cloudflare account security | The folder name is tied to the registration; one more migration; the PC sync path changes |

- **Recommendation:** Files.ReadWrite plus the code lock first (no data move). AppFolder as a later hardening step.

### 4.3 Auth: Claude (agent) side
- **What a claude.ai custom connector expects:**
    - a remote MCP server over **Streamable HTTP**
    - **OAuth 2.1** sign-in (authorization code with PKCE)
    - discovery via `/.well-known/oauth-protected-resource` and `/.well-known/oauth-authorization-server`
    - **dynamic client registration**
    - callback `https://claude.ai/api/mcp/auth_callback` (verify the current callback list; claude.com may be added)
- **How the Worker does it:** `@cloudflare/workers-oauth-provider` implements this, with the Worker acting as the OAuth server for Claude and passing the login through to Microsoft. This is the pattern of Cloudflare's own remote-MCP templates.
- **Only Geoff gets in:**
    - On the Microsoft callback, the Worker checks the signed-in account's id against **one allowlisted id**, stored as a Worker secret. Anyone else gets an error, and no grant is issued.
    - Dynamic registration is limited to claude.ai and claude.com redirect addresses.
- **Token storage:**
    - The Microsoft tokens live **inside the provider's encrypted grant data**, which can only be decrypted with the token the agent holds. A KV dump alone is useless.
    - Claude-side access tokens are short-lived (for example 1 hour) and refreshable.

### 4.4 Tools
**Folder lock (all tools):**
- Everything resolves under the task folder (`HTA-Data`), found **by item id** (so a rename doesn't break it, R2-39), and each target's parent chain is checked against it.
- Refused targets: `..`, anything under `.`-folders, and `_` files (except reading `_todo.json`).

| Tool | Behaviour |
|---|---|
| `hta_list_folders` | `_todo.json` folder order plus the real folders |
| `hta_list_tasks(folder?, status?, due_before?, due_after?, text?)` | id, title, status, due, parent, folder, path and eTag, from the cache |
| `hta_read_task(id)` | full text plus eTag, fresh from Graph |
| `hta_create_task(folder, title, fields, body?, parent?)` | new id; S-11 slug; `order` after its siblings; a subtask is forced into its parent's folder; `conflictBehavior=fail` (a 409 means try the next slug) |
| `hta_update_task(id, etag, changes)` | surgical frontmatter edit keeping key order, unknown keys and line endings; the body is replaced only if passed; `If-Match` (a 412 returns the new version). A change of `due` rebuilds the relative reminders in the same write (R3-1) |
| `hta_complete_task(id, etag, done)` | The "done" tool with R3-2's rules: `status: done` + `completed:` and every reminder removed (`donePatch`), one write; or `status: open` without `completed:`. **Refused if `repeat:`** ("check it off in the app"). With open subtasks it refuses unless `only_this: true` |
| `hta_move_task(id, folder)` | the whole family, children first, `PATCH` + `If-Match`. A partial failure is reported; the app's ⚠ one-tap fix covers a split family |
| `hta_delete_task(id, with_subtasks?)` | trash copy + `.json` sidecar, then `DELETE` + `If-Match`. Refused if it has subtasks and `with_subtasks` isn't set |

**Guards on every write:**
- **Format guard:** read `_todo.json` first and refuse unless `format` is 4, 5 or 6 (the formats the build supports). A newer format makes the connector read-only on its own.
- **Key allowlist:** title, status, prefix, collections, order, due, parent (on create), and completed (through the complete tool).
    - **Never written:** `repeat`, `series`, `demoted_into`, `remind_text`. `remind` only as a consequence of a changed `due` or Done.
    - Unknown keys are kept, never set.
- **MCP annotations:** read-only tools are marked read-only, and delete is marked destructive, so the client can ask before running it.

**Left out of v1:**
- folder create, rename and delete
- demote and promote
- recurring roll-forward (porting it would also port the R2-17 month-end bug)

### 4.5 Code location, tests, lockstep
- **Recommendation: an `mcp/` folder in this repo** (one place to change the contract). A separate repo's only real advantage is separate history.
    - Public is fine: no secrets in the repo, only `wrangler.toml` with names.
    - GitHub Pages will also serve the source as static files. That's harmless.
- **Code layout:** `mcp/src/contract.ts` (parse, surgical edit, slug, id, trash naming) mirrors the app's functions.
- **Tests:**
    - Vitest with Cloudflare's Workers test pool.
    - **The Graph base URL points at `tests/fake_graph.py`**, which already flags any write without `If-Match`.
    - Plus **shared golden fixtures** in `tests/contract-fixtures/` (input file + operation → expected output), used by both the app's tests and the connector's.
- **Lockstep:**
    - Each build declares `SUPPORTED_FORMAT`; a newer format makes it refuse writes.
    - A new CLAUDE.md rule: "contract change → update `mcp/` and its fixtures in the same commit".
    - The duplicated parser is the honest cost of a second client (rule 13's spirit: one contract, shared fixtures).
- **Deploying:**
    - `wrangler deploy` from the home PC, after Geoff's own `wrangler login`.
    - Only the home Claude deploys, matching the GitHub push rule.
    - `HTA_FOLDER` is a variable: the test copy first, then the real folder.

### 4.6 Risks, failure modes, revocation
- **Microsoft token or secret leak (whole OneDrive):**
    - Mitigations: encrypted grant storage, a separate registration, the secret only in Worker secrets, a 12-month secret expiry, **two-factor sign-in on Cloudflare**.
    - Securing the Cloudflare account effectively secures the OneDrive: whoever controls it can deploy code that harvests tokens.
- **Claude-side token leak:** limited by the folder lock, the format guard, rate caps and the trash rule.
- **Runaway writes or prompt injection (task bodies are untrusted text):**
    - Caps of about 30 writes an hour and about 10 deletes a day, counted in the Durable Object.
    - A `dry_run` option on writes.
    - A **`READONLY=1` kill switch**.
    - An audit log in the Durable Object, not in the task folder.
    - Write tools set to "ask before use" in the client, which meets rule 10's "show changes first".
- **Sync conflicts with the phone and PC:**
    - `If-Match` means no blind overwrites. The app polls every 5–10 s.
    - The app's existing conflict dialog (with a trash copy of the replaced version) covers simultaneous edits.
    - For sync purposes, the agent is just another device in OneDrive mode.
- **Quieter failures:**
    - Graph throttling (429): honour `Retry-After`.
    - The client secret expiring: the connector stops. Set a calendar reminder.
    - Format 5 landing: read-only until updated (intended).
    - A stale cache: a delta resync, then a full re-list as a fallback.
- **Revocation, from fastest to most complete:**
    1. Client (claude.ai) → Settings → Connectors → remove it.
    2. account.microsoft.com → Privacy → *Apps and services* → remove "HTA MCP connector" (kills the refresh tokens).
    3. Azure → the registration → delete the secret, or the whole registration.
    4. Cloudflare → disable or delete the Worker; wipe its KV store and Durable Object.

---

## 5. Steps in order, with effort
Items marked **Geoff** need him personally.

| # | Step | Who | Effort |
|---|---|---|---|
| 1 | Answer the open questions (§6); move R2-23 to Approved for build | Geoff + Claude | 30 min |
| 2 | Cloudflare: confirm the account, turn on two-factor sign-in, note the workers.dev subdomain; run `npx wrangler login` in the repo | **Geoff** | 10 min |
| 3 | Azure: new registration (personal accounts only, Web redirect, secret); enter the secret and his account id via `wrangler secret put` | **Geoff** (walked through it) | 15 min |
| 4 | Scaffold: OAuth provider, Microsoft sign-in, allowlist, MCP endpoint, Durable Object cache | Claude | ~0.5 day |
| 5 | Contract module, the 8 tools, guards, caps, kill switch | Claude | ~1 day |
| 6 | Tests: fake_graph, shared fixtures, hostile-input cases | Claude | 0.5–1 day |
| 7 | Deploy with `HTA_FOLDER=HTML-ToDo-App-Test` (a **copy** of the real folder, rule 10) | Claude, with Geoff's OK | 1 h |
| 8 | Client → Connectors → add the custom connector URL → Microsoft sign-in; write tools set to "ask" | **Geoff** | 10 min |
| 9 | Trial on the test folder while Geoff watches the phone and PC app, including a deliberate conflict | **Geoff** + the agent | 1 h |
| 10 | Switch to the real folder **with `READONLY=1`** for a few days, then enable writes | Claude, with Geoff's OK | 15 min |
| 11 | Docs: CLAUDE.md code map plus the lockstep rule, HANDOFF, the revocation steps | Claude | 30 min |

Steps 4–6 could run as an unattended cloud build, like R2-22 (a brief in `docs/briefs/`).

---

## 6. Open questions for Geoff
1. **Cloudflare:** which account? Is two-factor sign-in on? Any existing Workers or domains? Is the workers.dev address fine?
2. **Which agent or client, and does it support remote MCP custom connectors on Geoff's plan?** (This was the deciding question for Claude Duet: it turned out to be paid.)
3. **Scope:** Files.ReadWrite plus the code lock, with no data move (recommended), or AppFolder with a data move?
4. **Approvals:** should every write ask first, or only deletes and moves?
5. **Recurring tasks:** refuse to complete them (recommended), or port the roll-forward logic (which drags in R2-17)?
6. **Parents with open subtasks:** refuse unless "only this", or offer "check all"?
7. **v1 scope:** leave out folder create, rename and delete, and demote/promote? (Recommended: yes.)
8. **Order versus R2-22 (format 5):** build for whatever format is live then. The format guard keeps it safe either way.
9. **Repo:** `mcp/` here (recommended) or a separate repo?
10. **Rate caps:** about 30 writes an hour and 10 deletes a day?

---

## 7. Before restarting: re-check list
Things that may have changed since 2026-11-25:
- **The data format:**
    - R2-22 (format 5: `remind:` / `remind_text:`) shipped on 2026-12-21; §2 and the format guard are updated, and `remind`/`remind_text` stay off the allowlist (a reminder tool would use the line-level edit and the shared fixtures). If anything later shipped, update §2's rules, the key allowlist and the format guard.
    - Re-read `CLAUDE.md` → "Task file contract".
- **Claude custom connector requirements:** the transport, OAuth discovery, callback URLs, and which plans allow custom connectors.
- **Cloudflare:**
    - free-plan limits (outbound calls per request, CPU, KV, Durable Objects)
    - the current `workers-oauth-provider` / `agents` SDK and the remote-MCP templates
- **Microsoft:**
    - refresh-token lifetime for personal accounts with a confidential client
    - the maximum client-secret expiry
    - AppFolder behaviour for personal accounts
- **Whether a simpler route now exists:**
    - an official OneDrive/Microsoft 365 connector that supports **personal** accounts
    - Remote Control being enough
- **Any fixes to the app's contract functions** (slug, trash naming, surgical frontmatter edit) since then. The connector mirrors them.
