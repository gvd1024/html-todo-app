# The SQLite engine for the R4-3 trial
Not part of HTA. Official build `@sqlite.org/sqlite-wasm` 3.55.0-build1 (license: Apache-2.0, `LICENSE.md`; SQLite itself is in the public domain).

- `sqlite.js`: the package's code as one plain script, because a page opened from disk can't load modules.
- `sqlite-wasm.js`: the package's `sqlite3.wasm`, as text in a script, because the Network lock and pages opened from disk can't download it.

**Made with:**
```
npm pack @sqlite.org/sqlite-wasm@3.55.0-build1     # sha256 cb8a26df81c9f9673922d58c09af23454ca6c38a4f0910db09ce38d5f3c1cacb
esbuild entry.mjs --bundle --minify --format=iife --legal-comments=inline --define:import.meta.url=document.baseURI --loader:.wasm=empty --outfile=sqlite.js     # esbuild 0.28.2
sqlite-wasm.js = window.SQLITE_WASM="<sqlite3.wasm as base64>";
```

**SHA-256:** `sqlite.js` `3f2257d58808194b823643e51e8bf8e80f932c3eef7895a3a801aac16ce7b89d` · `sqlite-wasm.js` `1e579c1077f37f845a2adb5808781765711834c3fd9860b362cd4486fde796be`
