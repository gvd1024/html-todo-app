"use strict";
/* =====================================================================
   HTML-ToDo-App — one Markdown file per task, YAML frontmatter for fields.
   Data contract (frontmatter keys, in this order):
     id, title, status, prefix, list, collections, parent, order, due, completed, demoted_into
   Unknown keys are preserved untouched (and flagged with ⚠). _todo.json holds
   {"format": 2, "lists": [...]} plus any keys it already had.
   Specs: docs/specs/storage-spec.md (storage) and round-1-spec.md R1-12 (list view).
   ===================================================================== */
const APP_VERSION = '0.2.0-dev';
const BUILD = '2027-01-01b';            // bump on every build — shown in Settings so we can tell which version a device runs
const DATA_FORMAT = 6;   // 3 adds repeat + series (R2-1); 4 = folders (R2-5): the folder is where a task is, no list: line; 5 adds remind + remind_text (R2-22); 6 = date-only, silent and relative reminders (R3-1)
const BASE_FORMAT = 4;   // R2-22: what _todo.json says until the first reminder is written in that folder (so older builds keep working)
const CONFIG_FILE = '_todo.json';
const KNOWN = ['id','title','status','prefix','collections','parent','order','due','remind','remind_text','repeat','series','completed','demoted_into'];
const STATUSES = ['open','active','done','archived'];
const PREFIXES = ['checkbox','bullet','none'];
const DEFAULT_CLIENT_ID = '18f50dc2-e8ba-4b12-8735-1cf7d6c873cd';   // Azure registration "HTML-ToDo-App PoC" (not a secret)
const DEFAULT_FOLDER = 'HTML-ToDo-App';
const LOCAL_FOLDER = 'data';             // R2-4: from disk, the task folder sits next to the build folder: <root>\data
const GRAPH = 'https://graph.microsoft.com/v1.0';
const SCOPES = ['Files.ReadWrite', 'User.Read'];
const REDIRECT = location.origin + location.pathname.replace(/index\.html$/, '');
/* Phone or PC? (R1-15) The browser's label says "phone" normally, but Chrome's "Desktop site" mode sends a PC label.
   So also check the hardware: touch-only (no mouse/trackpad) + a phone-sized screen = phone. Touch laptops have a
   trackpad or mouse, so they stay PCs. R2-6: some Android phones report a fine pointer too (any-pointer: fine), but
   nothing on them can hover, while a laptop's trackpad or mouse always can — so "touch + nothing hovers" also counts. */
const MOBILE_UA = /Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent) || navigator.userAgentData?.mobile === true;
const TOUCH_ONLY = matchMedia('(pointer: coarse)').matches &&
  (!matchMedia('(any-pointer: fine)').matches || (navigator.maxTouchPoints > 0 && !matchMedia('(any-hover: hover)').matches));
const PHONE_SCREEN = Math.min(screen.width, screen.height) <= 600;   // phones are ~360–480 px on the short side
const IS_PHONE = MOBILE_UA || (TOUCH_ONLY && PHONE_SCREEN);
/* Phone in Chrome's "Desktop site" mode: Chrome lays the page out ~980 px wide, so everything looks tiny.
   Scale the page back up so it fits the phone's real screen width. */
const DESKTOP_SITE_ON_PHONE = IS_PHONE && !MOBILE_UA && innerWidth > screen.width * 1.3;
const PAGE_ZOOM = DESKTOP_SITE_ON_PHONE ? innerWidth / screen.width : 1;
if (PAGE_ZOOM !== 1) document.documentElement.style.zoom = String(PAGE_ZOOM);
document.documentElement.classList.toggle('phone', IS_PHONE);
/* R2-6 diagnostics: what the browser reports and what the app decided (⋯ → Settings → Diagnostics). A short line
   is logged on every load and every return to the screen, so an overnight switch to desktop mode leaves a trace. */
function deviceReport(){
  const mq = q => matchMedia(q).matches, nav = performance.getEntriesByType?.('navigation')?.[0];
  return {
    time: new Date().toISOString(), build: BUILD,
    decided: { phone: IS_PHONE, mobileLabel: MOBILE_UA, touchOnly: TOUCH_ONLY, phoneScreen: PHONE_SCREEN, desktopSiteOnPhone: DESKTOP_SITE_ON_PHONE, zoom: +PAGE_ZOOM.toFixed(3) },
    now: { mobileLabel: /Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent), uaMobile: navigator.userAgentData?.mobile ?? null, uaPlatform: navigator.userAgentData?.platform ?? null,
      pointerCoarse: mq('(pointer: coarse)'), pointerFine: mq('(pointer: fine)'), anyPointerFine: mq('(any-pointer: fine)'), anyPointerCoarse: mq('(any-pointer: coarse)'),
      hover: mq('(hover: hover)'), anyHover: mq('(any-hover: hover)'), maxTouchPoints: navigator.maxTouchPoints },
    sizes: { screen: screen.width + '×' + screen.height, avail: screen.availWidth + '×' + screen.availHeight, inner: innerWidth + '×' + innerHeight,
      outer: outerWidth + '×' + outerHeight, visualViewport: window.visualViewport ? Math.round(visualViewport.width) + '×' + Math.round(visualViewport.height) : null,
      dpr: devicePixelRatio, orientation: screen.orientation?.type ?? null },
    page: { installedApp: mq('(display-mode: standalone)'), visible: document.visibilityState, load: nav?.type ?? null, wasDiscarded: !!document.wasDiscarded },
    userAgent: navigator.userAgent,
  };
}
function logDevice(why){
  try { const r = deviceReport(); const line = `${r.time.slice(5, 16).replace('T', ' ')} ${why}: ${r.decided.phone ? 'PHONE' : 'PC'} zoom ${r.decided.zoom}` +
      ` · label ${r.now.mobileLabel ? 'mobile' : 'desktop'} · coarse ${r.now.pointerCoarse} fine ${r.now.anyPointerFine} · screen ${r.sizes.screen} inner ${r.sizes.inner} · ${r.page.installedApp ? 'app' : 'tab'} ${r.page.load}${r.page.wasDiscarded ? ' (discarded)' : ''}`;
    pushLog(line); } catch {}
}
function logNote(msg){ try { pushLog(`${new Date().toISOString().slice(5, 16).replace('T', ' ')} ${msg}`); } catch {} }   // sign-in steps (R2-6 C)
function pushLog(line){ const log = JSON.parse(localStorage.getItem('todo.deviceLog') || '[]'); log.push(line);
  localStorage.setItem('todo.deviceLog', JSON.stringify(log.slice(-40))); }
logDevice('load');
document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') logDevice('back'); });
const DEVICE = IS_PHONE ? 'Phone' : 'PC';
const $ = s => document.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const ls = { get(k, d){ try{ const v = localStorage.getItem(k); return v==null ? d : JSON.parse(v); }catch{ return d; } },
             set(k, v){ try{ localStorage.setItem(k, JSON.stringify(v)); }catch{} },
             del(k){ try{ localStorage.removeItem(k); }catch{} } };
const POLL_MS = ls.get('todo.pollMs', IS_PHONE ? 10000 : 5000);   // S-4: ~10 s phone, ~5 s PC
const TEXT_SIZES = [100, 125, 150, 175];
function textSize(){ return ls.get('todo.textSize', IS_PHONE ? 125 : 100); }   // R1-4: per device; phones default 125%
function applyTextSize(pct){ document.documentElement.style.setProperty('--z', String(pct / 100)); if (typeof fitListName === 'function' && document.readyState !== 'loading') fitListName(); }
applyTextSize(textSize());

const S = {
  tasks: new Map(), lists: [], tooNew: 0, cfgVersion: null, cfgExtra: {}, store: null, auth: null,
  view: ls.get('todo.view2', 'list'), list: ls.get('todo.list', ''), showDone: ls.get('todo.showDone', false), showArchived: false, q: '',
  expanded: new Set(ls.get('todo.expanded', [])), editing: null, snapshot: null, addSub: null,
  busy: 0, syncing: false, offline: false, conflict: false, signedOut: false, redirecting: false, editor: null,
  flt: fltLoad(), details: ls.get('todo.details', true) !== false,     // R2-27 filter, R2-28 Details (this device)
};

/* ---------------- errors ---------------- */
class ConflictError extends Error { constructor(path){ super('Changed elsewhere: ' + path); this.path = path; } }
class ExistsError extends Error { constructor(path){ super('Already exists: ' + path); this.path = path; } }
class NotFoundError extends Error { constructor(path){ super('Not found: ' + path); this.path = path; } }
class OfflineError extends Error {}
class AuthError extends Error {}
class FolderError extends Error {}
class FolderGone extends FolderError { constructor(msg, other){ super(msg); this.other = other || null; } }   // R3-8: the task folder itself is gone; other = the id of a folder that now has its name
class ReadOnlyError extends Error {}               // R2-5 step 0: the folder needs a newer build

