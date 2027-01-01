/* The demo as a place to open (see storage/shared/places.js): sample tasks, nothing is saved. */
PLACES.push({
  id:'demo', name:'the demo', icon:'demo', tip: () => 'Demo data — not saved',
  open: () => useStore(new MemStore(sampleFiles())),
  startButton: () => ({ label:'Try the demo data', run(){ choosePlace(placeById('demo')); return useStore(new MemStore(sampleFiles())); } }),
  settingsLabel:'Demo data (nothing is saved)', settingsOff: () => false,
  restoreHint:'', deleteNote:'', renameNote:'',
});
