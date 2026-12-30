// Thin fetch wrappers around the Flask API, plus an SSE reader for generation.

async function j(res) {
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try { msg = (await res.json()).error || msg; } catch {}
    throw new Error(msg);
  }
  return res.json();
}

export const listBooks = () => fetch("/api/books").then(j);
export const getBook = (id) => fetch(`/api/books/${id}`).then(j);
export const createBook = (topic, title = "") =>
  fetch("/api/books", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ topic, title }),
  }).then(j);
export const saveBook = (id, book) =>
  fetch(`/api/books/${id}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(book),
  }).then(j);
export const deleteBook = (id) =>
  fetch(`/api/books/${id}`, { method: "DELETE" }).then(j);

/** Put a browser-cached book back after the server's disk was wiped (redeploy
 *  or spin-down). Idempotent: a server copy always wins, so this can only
 *  fill a gap, never roll back real work. */
export const restoreBook = (book) =>
  fetch("/api/books/restore", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(book),
  }).then(j);

/** Names of the image files currently on the server for a book (used to
 *  decide which browser-cached images need restoring after a disk wipe). */
export const listAssets = (id) => fetch(`/api/books/${id}/assets`).then(j);
/** Gap-fill one browser-cached image back to the server under its original
 *  filename. The server keeps any copy it already has. */
export const restoreAsset = (id, filename, blob) =>
  fetch(`/api/books/${id}/assets/${encodeURIComponent(filename)}`, {
    method: "POST",
    headers: { "Content-Type": blob.type || "application/octet-stream" },
    body: blob,
  }).then(j);

export const renderMarkdown = (text) =>
  fetch("/render", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  }).then(j).then((d) => d.html);

export const getPalettes = () => fetch("/api/palettes").then(j);
export const createPalette = (palette) =>
  fetch("/api/palettes", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(palette),
  }).then(j);
export const deletePalette = (key) =>
  fetch(`/api/palettes/${encodeURIComponent(key)}`, { method: "DELETE" }).then(j);
export const restorePalette = (key, palette) =>
  fetch("/api/palettes/restore", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ key, palette }),
  }).then(j);

// --- custom AI tones (Tone + button in the AI dock) -----------------------
export const getTones = () => fetch("/api/tones").then(j);
export const createTone = (tone) =>
  fetch("/api/tones", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(tone),
  }).then(j);
export const restoreTone = (key, tone) =>
  fetch("/api/tones/restore", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ key, tone }),
  }).then(j);
export const deleteTone = (key) =>
  fetch(`/api/tones/${encodeURIComponent(key)}`, { method: "DELETE" }).then(j);

export const getHealth = () => fetch("/health").then(j);

export const getSettings = () => fetch("/api/settings").then(j);
export const saveSettings = (partial) =>
  fetch("/api/settings", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(partial),
  }).then(j);

/** Unlock a key bundle ("master key"): one passcode fills in every provider
 *  key. The server keeps only an opaque bundle id in the session cookie, so
 *  this is per-browser and never touches the shared settings file. */
export const unlockKeyBundle = (passcode) =>
  fetch("/api/settings/unlock", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ passcode }),
  }).then(j);
export const lockKeyBundle = () =>
  fetch("/api/settings/lock", { method: "POST" }).then(j);
export const testApiKey = (apiKey, provider, model) =>
  fetch("/api/settings/test", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ apiKey, provider, model }),
  }).then(j);
export const getSparkModes = () => fetch("/api/spark-modes").then(j);

// --- admin: recorded LLM token usage (local counters only) ----------------
export const getAdminUsage = () => fetch("/api/admin/usage").then(j);
export const resetAdminUsage = () =>
  fetch("/api/admin/usage/reset", { method: "POST" }).then(j);

// --- prompt text (Settings → Advanced) -----------------------------------
export const getPrompts = () => fetch("/api/prompts").then(j);
export const savePrompts = (blocks) =>
  fetch("/api/prompts", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ blocks }),
  }).then(j);
export const resetPrompts = (keys) =>
  fetch("/api/prompts/reset", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(keys ? { keys } : {}),
  }).then(j);
export const exportPrompts = () => fetch("/api/prompts/export").then(j);
export const exportAllPrompts = () => fetch("/api/prompts/export-all").then(j);
export const importPrompts = (config) =>
  fetch("/api/prompts/import", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(config),
  }).then(j);
export const previewPrompt = (payload) =>
  fetch("/api/prompts/preview", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  }).then(j);
/** Admin-only debug preview: exact messages a generation request would send. */
export const previewGenerationPrompt = (payload) =>
  fetch("/api/ai/prompt-preview", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  }).then(j);

/** Golden sample output for one prompt block (cached server-side per model). */
export const promptDemo = (key) =>
  fetch("/api/prompts/demo", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ key }),
  }).then(j);
/** Sample output for a candidate text for that same block (not saved). */
export const promptTest = (key, text) =>
  fetch("/api/prompts/test", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ key, text }),
  }).then(j);
export const getVersions = (id) => fetch(`/api/books/${id}/versions`).then(j);
export const restoreVersion = (id, file) =>
  fetch(`/api/books/${id}/restore`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ file }),
  }).then(j);

export function importBook(file) {
  const fd = new FormData();
  fd.append("file", file);
  return fetch("/api/books/import", { method: "POST", body: fd }).then(j);
}

/** Admin-only: the configured key bundles including their keys and passcodes,
 *  for the Passkeys editor. 403 unless an admin bundle is unlocked. */
export const getAdminBundles = () => fetch("/api/admin/bundles").then(j);

// --- publishing to GitHub Pages (admin-only for a book's publish routes) ---
export const getPublishStatus = () => fetch("/api/publish/status").then(j);
export const getPublishInfo = (id) =>
  fetch(`/api/books/${id}/publish-info`).then(j);
export const publishBookToPages = (id, payload) =>
  fetch(`/api/books/${id}/publish`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  }).then(j);

/** Search for images matching a caption/keyword. `source` is "wikimedia",
 *  "pexels", or "auto" (Wikimedia first, Pexels as a fallback if it comes up short). */
export const searchImages = (query, limit = 12, source = "wikimedia") =>
  fetch(`/api/image-search?q=${encodeURIComponent(query)}&limit=${limit}&source=${source}`).then(j);

/** Upload a section image. `payload` is one of {file}, {dataUrl}, {url}. */
export function uploadImage(bookId, payload) {
  const opts = { method: "POST" };
  if (payload.file) {
    const fd = new FormData();
    fd.append("image", payload.file);
    opts.body = fd;
  } else {
    opts.headers = { "Content-Type": "application/json" };
    opts.body = JSON.stringify(payload);
  }
  return fetch(`/api/books/${bookId}/images`, opts).then(j);
}

function withExclude(url, excludeIds) {
  if (!excludeIds || !excludeIds.length) return url;
  const sep = url.includes("?") ? "&" : "?";
  return url + sep + "exclude=" + encodeURIComponent(excludeIds.join(","));
}

/** `lite` only ever applies to pdf/epub/pages — the print fallback (see
 *  printHref) goes through the browser's own print dialog, so there's no
 *  export bytes on the server side for it to compress. `numbered` and
 *  `diagramsAsImages` only apply to pages; `pageNumbers` only to pdf. */
export const exportHref = (bookId, fmt, palette, excludeIds, opts = {}) => {
  const { lite, numbered, diagramsAsImages, pageNumbers } = opts;
  let url = withExclude(
    fmt === "md" ? `/api/books/${bookId}/export.md`
    : fmt === "json" ? `/api/books/${bookId}/export.json`
    : fmt === "epub" ? `/api/books/${bookId}/export.epub`
    : fmt === "pages" ? `/api/books/${bookId}/export.pages`
    : `/api/books/${bookId}/export.pdf?palette=${encodeURIComponent(palette || "")}`,
    excludeIds,
  );
  const add = (key) => { url += (url.includes("?") ? "&" : "?") + key + "=1"; };
  if (lite && (fmt === "pdf" || fmt === "epub" || fmt === "pages")) add("lite");
  if (numbered && fmt === "pages") add("number");
  if (diagramsAsImages && fmt === "pages") add("diagrams");
  if (pageNumbers && fmt === "pdf") add("pagenumbers");
  return url;
};

export const printHref = (bookId, palette, excludeIds) =>
  withExclude(`/api/books/${bookId}/preview?print=1&palette=${encodeURIComponent(palette || "")}`, excludeIds);

/**
 * Stream a generation. Returns a controller with `.abort()`.
 * Callbacks: onStart(info) (the server's start payload: mode, provider, model),
 * onDelta(text), onDone(fullText), onError(message),
 * onStatus(message) (an in-progress note, e.g. "Finding images…"), and
 * onRevise(fullText) — the server replacing the accumulated text wholesale
 * (image-search placeholders resolved into real Markdown, or dropped) after
 * the raw stream finishes but before "done". Kept separate from onDelta
 * rather than folded into it: onDelta is throttled by callers for the
 * partial-streamed-text case, and this final correction must never be the
 * thing that gets silently dropped by that throttle.
 */
export function streamGenerate(payload, { url = "/api/ai/generate", onStart, onDelta, onDone, onError, onStatus, onRevise } = {}) {
  const ctrl = new AbortController();
  let full = "";

  (async () => {
    let res;
    try {
      res = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        signal: ctrl.signal,
      });
    } catch (err) {
      if (ctrl.signal.aborted) return;
      onError?.(String(err));
      return;
    }
    if (!res.ok || !res.body) {
      let msg = `HTTP ${res.status}`;
      try { msg = (await res.json()).error || msg; } catch {}
      onError?.(msg);
      return;
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    try {
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        let sep;
        while ((sep = buffer.indexOf("\n\n")) !== -1) {
          const rawEvent = buffer.slice(0, sep);
          buffer = buffer.slice(sep + 2);
          handleEvent(rawEvent);
        }
      }
    } catch (err) {
      if (!ctrl.signal.aborted) onError?.(String(err));
      return;
    }

    function handleEvent(raw) {
      let event = "message";
      const dataLines = [];
      for (const line of raw.split("\n")) {
        if (line.startsWith("event:")) event = line.slice(6).trim();
        else if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
      }
      if (!dataLines.length) return;
      let data = {};
      try { data = JSON.parse(dataLines.join("\n")); } catch { return; }

      if (event === "start") onStart?.(data);
      else if (event === "delta") { full += data.text || ""; onDelta?.(data.text || "", full); }
      else if (event === "status") onStatus?.(data.message || "");
      else if (event === "revise") { full = data.text ?? full; onRevise?.(full); }
      else if (event === "done") onDone?.(full, data);
      else if (event === "error") onError?.(data.message || "generation failed");
    }
  })();

  return ctrl;
}
