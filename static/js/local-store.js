// A copy of every book this browser has opened or edited, kept in IndexedDB.
//
// The server's /api/books is still the shared, authoritative copy — but on a
// hosted instance its disk is wiped by every redeploy and (on the free tier)
// every spin-down, which silently deletes work. This vault is the safety net
// underneath that: saves are written here *before* the network call, and a
// book that the server has lost is pushed back on the next page load.
//
// Everything degrades to a no-op when IndexedDB is unavailable (private mode,
// storage disabled), so the app behaves exactly as it did before.

const DB_NAME = "rextbooks-vault";
const DB_VERSION = 4;
const STORE = "books";
const PALETTE_STORE = "palettes";
const ASSET_STORE = "assets";
const TONE_STORE = "tones";

let dbPromise = null;

function openDb() {
  if (dbPromise) return dbPromise;
  dbPromise = new Promise((resolve) => {
    if (typeof indexedDB === "undefined") return resolve(null);
    let req;
    try {
      req = indexedDB.open(DB_NAME, DB_VERSION);
    } catch {
      return resolve(null);
    }
    let settled = false;
    const done = (value) => {
      if (settled) return;
      settled = true;
      resolve(value);
    };
    // A stale tab open on an older DB version can hold the upgrade open; never
    // let that stall app boot — fall back to the server-only path and retry on
    // the next page load.
    const timer = setTimeout(() => done(null), 1200);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(STORE)) {
        db.createObjectStore(STORE, { keyPath: "id" });
      }
      if (!db.objectStoreNames.contains(PALETTE_STORE)) {
        db.createObjectStore(PALETTE_STORE, { keyPath: "key" });
      }
      if (!db.objectStoreNames.contains(ASSET_STORE)) {
        db.createObjectStore(ASSET_STORE, { keyPath: "id" });
      }
      if (!db.objectStoreNames.contains(TONE_STORE)) {
        db.createObjectStore(TONE_STORE, { keyPath: "key" });
      }
    };
    req.onsuccess = () => { clearTimeout(timer); done(req.result); };
    req.onerror = () => { clearTimeout(timer); done(null); };
    req.onblocked = () => { clearTimeout(timer); done(null); };
  });
  return dbPromise;
}

/** Run one request in its own transaction; resolves to its result (or null). */
async function run(mode, fn, storeName = STORE) {
  const db = await openDb();
  if (!db) return null;
  return new Promise((resolve) => {
    let tx;
    try {
      tx = db.transaction(storeName, mode);
    } catch {
      return resolve(null);
    }
    let value = null;
    const req = fn(tx.objectStore(storeName));
    if (req) req.onsuccess = () => { value = req.result ?? null; };
    tx.oncomplete = () => resolve(value);
    tx.onerror = () => resolve(null);
    tx.onabort = () => resolve(null);
  });
}

/** Cache a book (the whole object, as the server would store it).
 *
 * ``dirty`` marks a copy the server has not confirmed: an edit was mirrored
 * here but the PUT that should have followed it failed (redeploy, spin-down,
 * dropped connection). On the next load a dirty record is pushed back to the
 * server even when the server still has an older copy of the same book —
 * otherwise a failed save would silently revert to that older copy. */
export async function putBook(book, { dirty = false } = {}) {
  if (!book || !book.id) return false;
  const record = {
    id: book.id,
    title: book.title || "Untitled",
    updatedAt: book.updatedAt || "",
    cachedAt: new Date().toISOString(),
    dirty,
    book,
  };
  return (await run("readwrite", (os) => os.put(record))) !== null;
}

export async function getBook(id) {
  const rec = await run("readonly", (os) => os.get(id));
  return (rec && rec.book) || null;
}

/** Every cached record, newest first — `{ id, title, updatedAt, book }`. */
export async function listBooks() {
  const all = (await run("readonly", (os) => os.getAll())) || [];
  return all.sort((a, b) => String(b.cachedAt).localeCompare(String(a.cachedAt)));
}

export async function removeBook(id) {
  await removeAssetsForBook(id);
  return (await run("readwrite", (os) => os.delete(id))) !== null;
}

/** Cache a custom export palette in this browser. Same idea as books: the
 *  server's local_settings.json is wiped on a redeploy, so a palette the user
 *  made here is mirrored locally and pushed back on the next Export-panel open. */
export async function putPalette(key, palette) {
  if (!key || !palette) return false;
  const record = {
    key,
    cachedAt: new Date().toISOString(),
    palette: { ...palette, custom: true },
  };
  return (await run("readwrite", (os) => os.put(record), PALETTE_STORE)) !== null;
}

/** Every cached custom palette as `{key, ...palette}` objects. */
export async function listPalettes() {
  const all = (await run("readonly", (os) => os.getAll(), PALETTE_STORE)) || [];
  return all.map((rec) => ({ ...(rec.palette || {}), key: rec.key }));
}


/** Mirror a custom AI tone in this browser. Same safety net as palettes:
 *  local_settings.json is wiped on a hosted redeploy, and the AI dock pushes
 *  any cached tone the server lost back through /api/tones/restore. */
export async function putTone(key, tone) {
  if (!key || !tone) return false;
  const record = {
    key,
    cachedAt: new Date().toISOString(),
    tone: { ...tone, custom: true },
  };
  return (await run("readwrite", (os) => os.put(record), TONE_STORE)) !== null;
}

/** Every cached custom tone as `{key, ...tone}` objects. */
export async function listTones() {
  const all = (await run("readonly", (os) => os.getAll(), TONE_STORE)) || [];
  return all.map((rec) => ({ ...(rec.tone || {}), key: rec.key }));
}

export async function removeTone(key) {
  return (await run("readwrite", (os) => os.delete(key), TONE_STORE)) !== null;
}
export async function removePalette(key) {
  return (await run("readwrite", (os) => os.delete(key), PALETTE_STORE)) !== null;
}

/** Mirror generated/uploaded imagesin this browser, same safety net as books.
 *  A hosted instance wipes `books/assets/` on redeploy/spin-down; the server
 *  still owns the authoritative files while they exist, but every image the
 *  app shows is copied here so a lost `books/assets/` folder can be filled
 *  back in (see main.js's restoreMissingAssets / app.py's restore endpoint). */
export function localAssetInfo(url) {
  if (!url) return null;
  let parsed;
  try {
    const base = typeof location !== "undefined" && location.href
      ? location.href : "http://localhost/";
    parsed = new URL(String(url), base);
    if (parsed.origin !== new URL(base).origin) return null;
  } catch {
    return null;
  }
  const m = parsed.pathname.match(/^\/assets\/([a-f0-9]{32})\/([^/]+)$/);
  if (!m) return null;
  let filename;
  try { filename = decodeURIComponent(m[2]); } catch { return null; }
  if (!/^[A-Za-z0-9][A-Za-z0-9._-]*$/.test(filename) || filename.includes("..")) return null;
  return { bookId: m[1], filename, path: parsed.pathname };
}

const _assetFetches = new Map();

async function _getAssetRecord(path) {
  return await run("readonly", (os) => os.get(path), ASSET_STORE);
}

export async function putAsset(url, blob) {
  const info = localAssetInfo(url);
  if (!info || !blob || !blob.size) return false;
  const record = {
    id: info.path,
    bookId: info.bookId,
    filename: info.filename,
    type: blob.type || "",
    size: blob.size,
    cachedAt: new Date().toISOString(),
    blob,
  };
  return (await run("readwrite", (os) => os.put(record), ASSET_STORE)) !== null;
}

/** The cached Blob for a local `/assets/<book>/<file>` URL, or null. */
export async function getAssetBlob(url) {
  const info = localAssetInfo(url);
  if (!info) return null;
  const rec = await _getAssetRecord(info.path);
  return (rec && rec.blob) || null;
}

/** Every cached image record for one book: `{ id, bookId, filename, blob, ... }`.
 *  Records are newest first only for deterministic iteration; callers sort if needed. */
export async function listAssets(bookId) {
  const all = (await run("readonly", (os) => os.getAll(), ASSET_STORE)) || [];
  return all
    .filter((rec) => rec && rec.bookId === bookId)
    .sort((a, b) => String(a.filename).localeCompare(String(b.filename)));
}

export async function removeAsset(url) {
  const info = localAssetInfo(url);
  if (!info) return false;
  return (await run("readwrite", (os) => os.delete(info.path), ASSET_STORE)) !== null;
}

export async function removeAssetsForBook(bookId) {
  const items = await listAssets(bookId);
  for (const rec of items) {
    await run("readwrite", (os) => os.delete(rec.id), ASSET_STORE);
  }
  return items.length;
}

/** Copy a local `/assets/...` image into the vault. No-op for external URLs,
 *  non-images, or URLs that fail to load; concurrent calls for the same URL
 *  share one fetch. */
export async function cacheAssetFromUrl(url) {
  const info = localAssetInfo(url);
  if (!info) return false;
  const key = info.path;
  if (_assetFetches.has(key)) return _assetFetches.get(key);
  const job = (async () => {
    try {
      if (await _getAssetRecord(key)) return true;
      const res = await fetch(key);
      if (!res.ok) return false;
      const blob = await res.blob();
      if (!blob || !blob.size) return false;
      if (blob.type && !blob.type.startsWith("image/")) return false;
      return await putAsset(key, blob);
    } catch {
      return false;
    } finally {
      _assetFetches.delete(key);
    }
  })();
  _assetFetches.set(key, job);
  return job;
}

export async function cacheAssetsFromText(text) {
  const urls = new Set();
  const re = /\/assets\/[a-f0-9]{32}\/[A-Za-z0-9._-]+/g;
  for (const m of String(text || "").matchAll(re)) urls.add(m[0]);
  if (!urls.size) return 0;
  const results = await Promise.all([...urls].map((u) => cacheAssetFromUrl(u)));
  return results.filter(Boolean).length;
}

/** Cache every local image referenced anywhere in a book's content (including
 *  collapsed sections that may not have rendered yet). */
export async function cacheBookAssets(book) {
  if (!book) return 0;
  const parts = [];
  const walk = (nodes) => {
    for (const n of nodes || []) {
      if (n && typeof n.content === "string" && n.content) parts.push(n.content);
      walk(n && n.children);
    }
  };
  walk(book.nodes);
  return cacheAssetsFromText(parts.join("\n"));
}
