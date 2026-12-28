// Publish dialog: builds the static Rextbooks reading pages and pushes them
// to the configured GitHub Pages repository. Admin-only on hosted instances;
// the topbar button only appears when publishing is configured and unlocked.

import * as store from "./store.js";
import * as vault from "./local-store.js";
import {
  getPublishStatus, getPublishInfo, publishBookToPages,
  getPalettes, restorePalette,
} from "./api.js";

const DEFAULT_PALETTE = "popular";

let els = {};
let status = null;       // /api/publish/status response
let info = null;         // /api/books/<id>/publish-info response
let palettes = {};
let selectedPalette = DEFAULT_PALETTE;
let busy = false;
let loadToken = 0;

export function mountPublish(refs) {
  els = refs;
  els.openBtn.addEventListener("click", open);
  els.closeBtn.addEventListener("click", close);
  els.cancelBtn.addEventListener("click", close);
  els.backdrop.addEventListener("click", (e) => { if (e.target === els.backdrop) close(); });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !els.backdrop.hidden && !busy) close();
  });
  els.slugInput.addEventListener("input", updateUrlPreview);
  els.goBtn.addEventListener("click", go);
  store.subscribe(() => syncButton());
  refreshAvailability();
  return { refreshAvailability, close };
}

export async function refreshAvailability() {
  try {
    status = await getPublishStatus();
  } catch {
    status = null;
  }
  const available = !!(status && status.configured && status.admin);
  els.openBtn.hidden = !available;
  if (els.mobileItem) els.mobileItem.hidden = !available;
  syncButton();
  if (!available && els.backdrop && !els.backdrop.hidden) close();
}

function syncButton() {
  if (!els.openBtn) return;
  const hasBook = !!store.getBook();
  els.openBtn.disabled = !hasBook || busy;
  if (status && status.configured) {
    els.openBtn.title = `Publish this book to ${status.repo}`;
  }
}

function close() {
  if (busy) return;
  els.backdrop.hidden = true;
}

function setStatus(message, kind = "") {
  els.status.hidden = !message;
  els.status.textContent = message || "";
  els.status.className = `ai-status ${kind}`;
}

function setBusy(on) {
  busy = on;
  els.goBtn.disabled = on;
  els.closeBtn.disabled = on;
  els.cancelBtn.disabled = on;
  els.slugInput.disabled = on;
  els.paletteGrid.querySelectorAll("button").forEach((b) => { b.disabled = on; });
  if (on) {
    els.goBtn.textContent = "Publishing…";
  } else {
    els.goBtn.textContent = stateHasPublished() ? "Update published copy" : "Publish book";
  }
  syncButton();
}

function stateHasPublished() {
  return !!(info && info.published);
}

function orderedPalettes() {
  const entries = Object.entries(palettes);
  const builtIn = entries.filter(([, p]) => !p.custom);
  const custom = entries.filter(([, p]) => p.custom)
    .sort(([, a], [, b]) => (a.created || 0) - (b.created || 0));
  return [...builtIn, ...custom];
}

async function loadPalettes() {
  let list = {};
  try { list = await getPalettes(); } catch { list = {}; }
  // Restore browser-cached custom palettes after a server wipe, same as the
  // Export dialog does, so a published palette stays selectable.
  const cached = await vault.listPalettes().catch(() => []);
  for (const p of cached) {
    if (!p.key || list[p.key]) continue;
    try {
      const res = await restorePalette(p.key, p);
      if (res && res.palette) list[p.key] = res.palette;
    } catch { /* unavailable */ }
  }
  return list || {};
}

function renderTarget(meta) {
  els.target.innerHTML = "";
  const rows = [
    ["Repository", meta.repo || "—"],
    ["Branch", meta.branch || "—"],
    ["Folder", meta.path ? `/${meta.path}` : "/ (repo root)"],
  ];
  if (meta.baseUrl) rows.push(["Library URL", `${meta.baseUrl.replace(/\/$/, "")}/`]);
  for (const [label, value] of rows) {
    const row = document.createElement("div");
    row.className = "publish-target-row";
    const l = document.createElement("span");
    l.className = "publish-target-label";
    l.textContent = label;
    const v = document.createElement("span");
    v.className = "publish-target-value";
    v.textContent = value;
    v.title = value;
    row.append(l, v);
    els.target.append(row);
  }
}

function normaliseSlugForPreview(raw) {
  const text = String(raw || "").trim().toLowerCase()
    .replace(/[^a-z0-9]+/g, "-").replace(/-{2,}/g, "-").replace(/^-+|-+$/g, "").slice(0, 64);
  return text || "book";
}

function updateUrlPreview() {
  const base = (info && info.baseUrl) ? info.baseUrl.replace(/\/$/, "") : "";
  const slug = normaliseSlugForPreview(els.slugInput.value);
  els.slugPrefix.textContent = base ? `${base}/books/` : "/books/";
  els.urlPreview.textContent = base
    ? `${base}/books/${slug}/`
    : `${slug}`;
}

function markSelected() {
  els.paletteGrid.querySelectorAll(".swatch").forEach((s) => {
    s.classList.toggle("selected", s.dataset.key === selectedPalette);
  });
}

function renderPalettes() {
  els.paletteGrid.innerHTML = "";
  for (const [key, p] of orderedPalettes()) {
    const wrap = document.createElement("div");
    wrap.className = "swatch-wrap" + (p.custom ? " is-custom" : "");
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "swatch";
    btn.dataset.key = key;
    btn.title = p.label || key;
    const strip = document.createElement("span");
    strip.className = "sw-strip";
    for (const c of [p.bg, p.heading, p.accent, p.text]) {
      const i = document.createElement("i");
      i.style.background = c;
      strip.append(i);
    }
    const name = document.createElement("span");
    name.className = "sw-name";
    name.textContent = p.label || key;
    btn.append(strip, name);
    btn.addEventListener("click", () => {
      selectedPalette = key;
      markSelected();
    });
    wrap.append(btn);
    els.paletteGrid.append(wrap);
  }
  if (!els.paletteGrid.children.length) {
    const note = document.createElement("p");
    note.className = "export-note";
    note.textContent = "No colour palettes available.";
    els.paletteGrid.append(note);
  }
  markSelected();
}

function countBook(book) {
  let chapters = 0, sections = 0;
  (function walk(nodes) {
    for (const n of nodes || []) {
      if (n.type === "section") { sections += 1; continue; }
      if (n.type === "heading") chapters += 1;
      walk(n.children || []);
    }
  })(book.nodes || []);
  return { chapters, sections };
}

function renderSummary() {
  const book = store.getBook();
  if (!book) { els.summary.textContent = ""; return; }
  const { chapters, sections } = countBook(book);
  const bits = [];
  if (chapters) bits.push(`${chapters} chapter${chapters === 1 ? "" : "s"}`);
  if (sections) bits.push(`${sections} section${sections === 1 ? "" : "s"}`);
  els.summary.textContent =
    `Publishes the whole book as a static Rextbooks page (${bits.join(" · ") || "no sections yet"}). ` +
    "Republishing updates this same book in place; other published books are left untouched.";
}

function showResult(url, res) {
  els.result.hidden = false;
  els.resultLink.href = url;
  els.resultLink.textContent = url;
  const bits = [];
  if (res && res.changed === false) {
    bits.push("Already up to date");
  } else if (res && res.commitSha) {
    bits.push(`Commit ${String(res.commitSha).slice(0, 7)}`);
  }
  if (res && res.updatedAt) bits.push(`Updated ${res.updatedAt}`);
  bits.push("GitHub Pages can take a minute to refresh");
  els.resultMeta.textContent = bits.join(" · ");
}

function populate(nextInfo) {
  info = nextInfo;
  selectedPalette = (info.published && info.published.palette && info.published.palette.key)
    || store.getSetting("palette") || DEFAULT_PALETTE;
  // If a published book's palette was a custom palette later deleted on this
  // server, keep a synthetic swatch from the manifest snapshot so republishing
  // it doesn't silently change its skin.
  if (info.published && info.published.palette && info.published.palette.roles
      && !palettes[info.published.palette.key]) {
    palettes[info.published.palette.key] = {
      label: info.published.palette.label || "Published palette",
      ...info.published.palette.roles,
      custom: true,
      created: 0,
    };
  }
  if (!palettes[selectedPalette]) selectedPalette = palettes[DEFAULT_PALETTE] ? DEFAULT_PALETTE : (orderedPalettes()[0]?.[0] || DEFAULT_PALETTE);
  renderTarget(info);
  renderPalettes();
  renderSummary();
  els.slugInput.disabled = false;
  els.slugInput.value = info.suggestedSlug || "";
  updateUrlPreview();
  els.goBtn.disabled = false;
  els.goBtn.textContent = stateHasPublished() ? "Update published copy" : "Publish book";
  if (info.published && info.publishedUrl) {
    showResult(info.publishedUrl, { updatedAt: info.published.updatedAt });
  } else {
    els.result.hidden = true;
  }
}

async function open() {
  const book = store.getBook();
  if (!book || busy) return;
  if (!status || !status.configured || !status.admin) {
    await refreshAvailability();
    if (!status || !status.configured || !status.admin) return;
  }
  const token = ++loadToken;
  els.backdrop.hidden = false;
  els.status.hidden = true;
  els.result.hidden = true;
  els.goBtn.disabled = true;
  els.goBtn.textContent = "Publish book";
  els.closeBtn.disabled = false;
  els.cancelBtn.disabled = false;
  els.slugInput.disabled = true;
  els.slugInput.value = "";
  els.paletteGrid.innerHTML = "";
  els.summary.textContent = "";
  els.target.innerHTML = '<div class="publish-target-loading">Loading publishing target…</div>';
  try {
    const [nextInfo, loadedPalettes] = await Promise.all([
      getPublishInfo(book.id), loadPalettes(),
    ]);
    if (token !== loadToken || els.backdrop.hidden) return;
    palettes = loadedPalettes || {};
    populate(nextInfo);
  } catch (err) {
    if (token !== loadToken) return;
    setStatus(String(err.message || err), "err");
    els.goBtn.disabled = true;
  }
}

async function go() {
  const book = store.getBook();
  if (!book || busy || !info || !selectedPalette) return;
  const raw = els.slugInput.value.trim().toLowerCase();
  els.slugInput.value = raw;
  if (!raw || !/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(raw) || raw.length > 64) {
    setStatus("Use a web address of lowercase letters, numbers and hyphens (max 64 characters).", "err");
    els.slugInput.focus();
    return;
  }
  setBusy(true);
  setStatus("Building the static pages and publishing to GitHub Pages…", "busy");
  try {
    const res = await publishBookToPages(book.id, { slug: raw, palette: selectedPalette });
    store.setSetting("palette", selectedPalette);
    info.published = res.published;
    info.publishedUrl = res.url;
    info.suggestedSlug = res.slug;
    els.slugInput.value = res.slug;
    updateUrlPreview();
    showResult(res.url, res);
    setStatus(
      res.changed === false
        ? "Already published and up to date."
        : "Published — GitHub Pages usually updates within a minute.",
      "ok",
    );
    els.goBtn.textContent = "Update published copy";
  } catch (err) {
    setStatus(String(err.message || err), "err");
  } finally {
    setBusy(false);
  }
}
