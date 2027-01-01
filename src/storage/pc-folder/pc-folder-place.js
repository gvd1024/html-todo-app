/* ---------------- a folder on the PC as a place to open (R4-2; see storage/shared/places.js) ----------------
   Choosing the folder, and opening the same one again next time. */
const LOCAL_FOLDER = 'data';             // R2-4: from disk, the task folder sits next to the build folder: <root>\data
/* R2-4: the default local task folder is <root>\data, next to the build folder (<root>\html-todo-app-<build>\app\index.html).
   A page can't open a folder by path, so the app shows the path to paste into the folder dialog, then checks the pick. */
function suggestedLocalPath(href = location.href){
  let u; try { u = new URL(href); } catch { return null; }
  if (u.protocol !== 'file:') return null;
  const parts = decodeURIComponent(u.pathname).split('/').filter(Boolean); parts.pop();          // drop index.html
  if ((parts[parts.length - 1] || '').toLowerCase() === 'app') parts.pop();                       // drop app
  parts.pop();                                                                                    // drop the build folder
  if (!parts.length) return null;
  const win = /^[a-z]:$/i.test(parts[0]);
  return win ? parts.concat(LOCAL_FOLDER).join('\\') : (u.host ? '\\\\' + u.host + '\\' + parts.concat(LOCAL_FOLDER).join('\\') : '/' + parts.concat(LOCAL_FOLDER).join('/'));
}
async function folderLooks(dir){                       // what's in a picked folder (top level only)
  const r = { tasks:false, app:false };
  try { for await (const [name, h] of dir.entries()){
    if (h.kind === 'file' && isStorePath(name)) r.tasks = true;
    if ((h.kind === 'file' && /^index\.html$/i.test(name)) || (h.kind === 'directory' && /^(app|vendor)$/i.test(name))) r.app = true;
  } } catch {}
  return r;
}
function pickLocalFolder(){
  if (!window.showDirectoryPicker) return toast("This browser can't open local folders — use Chrome or Edge on desktop.");
  const path = suggestedLocalPath();
  modal(`<h3>Choose your task folder</h3>
    ${path ? `<p>Your tasks go in a folder named <b>${LOCAL_FOLDER}</b> next to the app's build folder:</p>
      <p><input type="text" id="lf-path" readonly value="${esc(path)}" style="width:100%"></p>
      <p style="font-size:13px;color:var(--muted)">In the next window, paste this into the address bar and press Enter, then click <b>Select Folder</b>. The first time, go to the folder above it and use <b>New folder</b> to create <b>${LOCAL_FOLDER}</b>.</p>`
    : `<p>Pick the folder that holds your task files (for example one named <b>${LOCAL_FOLDER}</b>).</p>`}
    <div class="btns"><button data-a="cancel">Cancel</button>${path ? '<button data-a="copy">Copy path</button>' : ''}<button class="primary" data-a="pick">Choose folder…</button></div>`,
    async a => {
      if (a === 'copy'){ const i = $('#lf-path'); i.select();
        try { await navigator.clipboard.writeText(path); toast('Path copied'); } catch { document.execCommand?.('copy'); toast('Path selected — press Ctrl+C'); } return; }
      closeModal(); if (a !== 'pick'){ if (!S.store) showStart(); return; }
      let dir;
      try { dir = await window.showDirectoryPicker({ id:'task-board', mode:'readwrite' }); }
      catch (e){ if (e.name !== 'AbortError') toast('Could not open folder: ' + e.message); else if (!S.store) showStart(); return; }
      const looks = await folderLooks(dir);
      const named = dir.name.toLowerCase() === LOCAL_FOLDER;
      if (looks.app || (!named && !looks.tasks)){
        const why = looks.app ? `“${esc(dir.name)}” looks like the app's own folder, not a task folder.`
          : `“${esc(dir.name)}” has no task files and isn't named <b>${LOCAL_FOLDER}</b>.`;
        modal(`<h3>Use this folder?</h3><p>${why}</p>
          <div class="btns"><button data-a="again">Choose another</button><button data-a="use">Use it anyway</button></div>`,
          b => { closeModal(); if (b === 'use') openLocalDir(dir); else pickLocalFolder(); }, { noDismiss:true });
        return;
      }
      openLocalDir(dir);
    }, { sheet:true });
}
async function openLocalDir(dir){
  try { await idb.set('dir', dir); } catch {}
  try { await useStore(new FsStore(dir)); } catch (e){ toast('Could not open folder: ' + e.message); if (!S.store) showStart(); }
}
const idb = {
  open(){ return new Promise((res, rej) => { const r = indexedDB.open('task-board', 1); r.onupgradeneeded = () => r.result.createObjectStore('kv'); r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); }); },
  async get(k){ const db = await this.open(); return new Promise(res => { const q = db.transaction('kv').objectStore('kv').get(k); q.onsuccess = () => res(q.result); q.onerror = () => res(undefined); }); },
  async set(k, v){ const db = await this.open(); return new Promise(res => { const tx = db.transaction('kv','readwrite'); tx.objectStore('kv').put(v, k); tx.oncomplete = res; tx.onerror = res; }); },
};
async function tryRestoreFolder(){
  let dir; try { dir = await idb.get('dir'); } catch {}
  if (!dir) return false;
  const perm = await dir.queryPermission?.({ mode:'readwrite' });
  if (perm === 'granted'){ await useStore(new FsStore(dir)); return true; }
  showStart('Chrome needs your permission again to open the folder.');
  const b = document.createElement('button'); b.className = 'primary'; b.textContent = `Reconnect “${dir.name}”`;
  b.onclick = async () => { if (await dir.requestPermission({ mode:'readwrite' }) === 'granted') await useStore(new FsStore(dir)); };
  document.querySelector('.start .btns')?.prepend(b);
  return true;
}
PLACES.push({
  id:'local', name:'a folder on this PC', icon:'local', tip: store => 'Local folder: ' + store.name,
  async open(){ if (!(await tryRestoreFolder().catch(() => false))) showStart(); },
  startButton: () => window.showDirectoryPicker ? { label:'Open a local folder…', run(){ choosePlace(placeById('local')); pickLocalFolder(); } } : null,
  settingsLabel:'A local folder on this PC (desktop Chrome/Edge)', settingsOff: () => !window.showDirectoryPicker,
  afterSettings: () => pickLocalFolder(),
  restoreHint:'To get it back: restore the folder from the Recycle Bin (Windows) and it comes back here on its own.',
  deleteNote:'', renameNote:'',
});
