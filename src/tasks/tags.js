/* R2-26: sort "By tags". Each task's tags are put in order, then compared one by one like words in a dictionary:
   numbers as numbers (2 before 10) and before words, case ignored, untagged last; equal → 0 (the caller keeps its
   order). Pure (rule 15). */
const tagNat = (a, b) => String(a).localeCompare(String(b), undefined, { numeric:true, sensitivity:'base' });
function tagCmpL(a0, b0){
  const a = [...(a0 || [])].sort(tagNat), b = [...(b0 || [])].sort(tagNat);
  if (!a.length || !b.length) return (a.length ? 0 : 1) - (b.length ? 0 : 1);
  for (let i = 0; i < Math.min(a.length, b.length); i++){ const c = tagNat(a[i], b[i]); if (c) return c; }
  return a.length - b.length;
}
const isNumTag = g => /^\d+$/.test(String(g));
const cleanTag = s => String(s ?? '').trim().replace(/^#+/, '').trim();          // a typed # is dropped (it would start a YAML comment)
function cleanTags(list){ const out = []; for (const g of (list || []).map(cleanTag)) if (g && !out.some(x => x.toLowerCase() === g.toLowerCase())) out.push(g); return out; }
function normBody(md){ md = (md || '').trim(); return md ? '\n' + md + '\n' : ''; }

