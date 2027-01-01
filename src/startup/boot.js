/* ---------------- boot ---------------- */
window.__todo = { taskDiff, CachedStore, devCache, TokenExpired, buildFrom, deviceReport, suggestedLocalPath, pickLocalFolder, QA, TODAY_OPEN, setDue, S, MemStore, FsStore, GraphStore, MsalAuth, ConflictError, ExistsError, NotFoundError, OfflineError, AuthError, FolderError, FolderGone, ReadOnlyError, oneDriveStore,
  useStore, parseTask, serializeTask, taskText, slug, uniqueFile, checklistBlocks, demoteLines, doDemote, promote, saveTask, saveConfig, get, all,
  trashPut, trashEntries, trashRestore, trashDrop, recentlyDeleted, folderNameError, fname, isFolderPath, dirOf, moveFile, offerDrafts, autoDraft, overdueCount, isTaskPath, TRASH, conflictDialog, removeTask,
  openDrawer, saveDrawer, closeDrawer, toggleDone, toggleActive, sampleFiles, loadAll, poll, applyChanges, render, listDiff, stashDraft, reauth, refreshAll, setDone, placeAt, moveToday, dayRank, dayCmp, moveId, toast, showUndo, hideUndo, numAt, parseRepeat, nextDue, BUILD, IS_PHONE, PAGE_ZOOM, APP_VERSION, DATA_FORMAT, BASE_FORMAT, remindPatch, remindMs, rmParse, rmFormat, remindAnswer, remindMoveDate, remindDue, remindDone, remindCount, remindTidy, remindWords, donePatch, fmSetKey, setDue, snoozeTo, isRemind, remindValue, cfgFormat, remindTick, pickReminder, pickWhen, rmdPopup, mainDate, setDate, bumpDate, twinDialog, newDayCheck, toggleDone, toggleActive, statusTap, remindEdit, remindMerge, saveAction, putBack, checksBack, setTags, pokeAlarms, alarmsIntent, toggleDone, IS_ANDROID };
/* installable app (home-screen icon, own window): register the no-cache service worker */
if ('serviceWorker' in navigator && !window.__NETLOCK__ && !window.__TEST_AUTH__ && !window.__TEST_NO_BOOT__ && location.protocol === 'https:')
  navigator.serviceWorker.register('sw.js').catch(e => console.warn('service worker', e));
(async () => {
  render();
  if (window.__TEST_NO_BOOT__) return;
  const src = ls.get('todo.source', 'onedrive');
  try {
    if (src === 'demo') await useStore(new MemStore(sampleFiles()));
    else if (src === 'local'){ if (!(await tryRestoreFolder().catch(() => false))) showStart(); }
    else if (window.__NETLOCK__) showStart('Network lock is on, so OneDrive is off. Open a local folder, or turn the lock off in Settings.');
    else await startOneDrive();
  } catch (e){ console.error(e); showStart('Start-up failed: ' + e.message); }
})();
