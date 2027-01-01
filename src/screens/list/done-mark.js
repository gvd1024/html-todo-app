/* ---------------- R4-12: show that Done worked on a repeating task ----------------
   A repeating task is open again at once, for its next date, so its row looked as if nothing had happened. For a moment
   its checkbox shows a checkmark and its new date is highlighted, also on the subtasks that moved along. Meanwhile the row
   stays where it was (Today view, sort by Date), and another click on that checkbox does nothing. Only on screen: nothing
   of this is saved. */
const DONE_SHOWN_MS = 500;                             // Geoff, 2027-01-01: 1.5 s was too long
const DONE_MARKS = new Map();                          // task id → { id, main, d: the date it was listed under before Done }
const doneMark = t => DONE_MARKS.get(t.id);
const listDate = (t, day) => doneMark(t)?.d ?? mainDate(t, day).d;      // the date that decides where a row is
/* Mark these tasks. → a function to call with the result: saved = the marks go once they were up long enough, else at once */
function showDone(marks){
  const t0 = performance.now(); for (const m of marks) DONE_MARKS.set(m.id, m);
  const clear = () => { const mine = marks.filter(m => DONE_MARKS.get(m.id) === m); for (const m of mine) DONE_MARKS.delete(m.id); if (mine.length) render(); };
  return saved => { if (saved) setTimeout(clear, Math.max(0, DONE_SHOWN_MS - (performance.now() - t0))); else clear(); };
}
const doneMarkOf = (t, main) => ({ id:t.id, main, d:mainDate(t, today()).d });
