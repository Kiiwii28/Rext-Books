// The right-hand AI panel. Mode is derived from the selected block.

import * as store from "./store.js";
import * as vault from "./local-store.js";
import {
  streamGenerate, getTones, createTone, restoreTone, previewGenerationPrompt, getSettings,
} from "./api.js";
import {
  resolveMode, hasSubTopics, fillTemplate, parseList, COUNT_LABEL, TONES, DEPTHS, FREQUENCIES,
} from "./prompts.js";

// A ```image-search block is a request the model makes for the server to
// resolve into a real image (app.py's resolve_images_book_id path) — never
// content meant to be saved as-is. It's supposed to always be replaced
// before a generation finishes, but strip any that slipped through here
// too (e.g. a server-side resolution crash, or the model echoing a stray
// unresolved block it saw in picked "extra context") so it can never
// actually reach the book's stored content — mirrors rendering.py's
// strip_unresolved_image_placeholders, the same last-line-of-defense
// pattern applied on the read side (render/export).
const _UNRESOLVED_IMAGE_SEARCH = /```image-search\s*\n[\s\S]*?```\n?/gi;
const stripUnresolvedPlaceholders = (text) => (text || "").replace(_UNRESOLVED_IMAGE_SEARCH, "");

let els = {};
let promptDirty = false;
let current = { mode: null, targetId: undefined };
let lastSig = null;   // book + selection signature; when it changes we refresh the prompt
let refineMode = "replace";
let subMode = "content";   // for a selected subheading: "content" | "subheadings"
let subModeUserSet = false;
let ctrl = null;
let renderThrottle = 0;
let wasBulk = false;
let bulkRunning = false;
let advOpen = false;        // "Advanced" disclosure (overarching prompt + image options) — collapsed by default
let oaLastBookId = undefined;   // re-seed the textarea only when the book actually changes
let oaSaveTimer = null;
let toneEntries = {};       // built-in labels + custom tone keys -> {key,label,description,custom,created}
let isAdmin = false;        // admin-only full-prompt debug dropdown visibility
let promptPreviewOpen = false;
let toneSaving = false;

const TONE_EXAMPLE =
  "Write in a vivid, story-driven voice. Open with a concrete scene or surprising fact, " +
  "use short punchy sentences and direct questions, explain ideas through everyday analogies, " +
  "and end paragraphs with a memorable line.";

function builtinToneEntries() {
  const out = {};
  for (const label of TONES) {
    out[label] = { key: label, label, description: "", custom: false };
  }
  return out;
}

// A bulk queue is "in view" (prompt box = shared instruction, dock shows the
// N-block summary) whenever the picker is open OR there's a queued selection
// left over from switching to the context picker. It's "armed" — Generate
// actually runs it — once there are 2+ queued blocks.
const bulkInView = () => store.isBulkPick() || store.getBulkIds().length >= 1;
const bulkArmed = () => store.getBulkIds().length >= 2;

export function mountDock(refs) {
  els = refs;

  toneEntries = builtinToneEntries();
  renderToneChips();
  loadTones();
  refreshPromptAdmin();
  buildChips(els.depths, DEPTHS, "depth");
  buildChips(els.diagramFreq, FREQUENCIES, "diagramFrequency");
  buildChips(els.length, FREQUENCIES, "length");
  buildChips(els.imageFreq, FREQUENCIES, "imageFrequency");
  buildChips(els.calloutFreq, FREQUENCIES, "calloutFrequency");

  els.toneAdd?.addEventListener("click", openToneModal);
  els.toneClose?.addEventListener("click", closeToneModal);
  els.toneCancel?.addEventListener("click", closeToneModal);
  els.toneSave?.addEventListener("click", saveTone);
  els.toneModal?.addEventListener("click", (e) => {
    if (e.target === els.toneModal) closeToneModal();
  });
  els.toneName?.addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); els.toneDescription?.focus(); }
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && els.toneModal && !els.toneModal.hidden && !toneSaving) closeToneModal();
  });

  els.promptPreviewToggle?.addEventListener("click", () => {
    setPromptPreviewOpen(!promptPreviewOpen);
  });
  els.promptPreviewRefresh?.addEventListener("click", () => {
    if (promptPreviewOpen) loadPromptPreview();
  });

  els.useDiagrams.addEventListener("change", () => {
    store.setSetting("useDiagrams", els.useDiagrams.checked);
    syncDiagramsEnabled();
  });
  els.kindMermaid.addEventListener("change", () => {
    store.setSetting("useMermaid", els.kindMermaid.checked);
  });
  els.kindBlocks.addEventListener("change", () => {
    store.setSetting("useStructuredBlocks", els.kindBlocks.checked);
  });
  els.kindVega.addEventListener("change", () => {
    store.setSetting("useVegaLite", els.kindVega.checked);
  });
  els.useCallouts.addEventListener("change", () => {
    store.setSetting("useCallouts", els.useCallouts.checked);
    syncCalloutEnabled();
  });

  els.useImages.addEventListener("change", () => {
    store.setSetting("useImages", els.useImages.checked);
    syncImageSourcesEnabled();
  });
  els.srcWikimedia.addEventListener("change", () => {
    store.setSetting("useWikimedia", els.srcWikimedia.checked);
  });
  els.srcPexels.addEventListener("change", () => {
    store.setSetting("usePexels", els.srcPexels.checked);
  });
  els.summarySection.addEventListener("change", () => {
    store.setSetting("summarySection", els.summarySection.checked);
  });
  els.terminologySection.addEventListener("change", () => {
    store.setSetting("terminologySection", els.terminologySection.checked);
  });

  els.refineRow.querySelectorAll(".seg-btn").forEach((b) => {
    b.addEventListener("click", () => {
      refineMode = b.dataset.refine;
      els.refineRow.querySelectorAll(".seg-btn")
        .forEach((x) => x.classList.toggle("active", x === b));
    });
  });

  els.subModeRow.querySelectorAll(".seg-btn").forEach((b) => {
    b.addEventListener("click", () => {
      subMode = b.dataset.sub;
      subModeUserSet = true;
      updateDock(store.getState());
      if (!promptDirty && !bulkInView()) refreshPrompt();
    });
  });

  els.prompt.addEventListener("input", () => { promptDirty = true; });
  els.count.addEventListener("input", () => { if (!promptDirty) refreshPrompt(); });
  els.resetBtn.addEventListener("click", () => {
    promptDirty = false;
    if (bulkInView()) els.prompt.value = "";
    else refreshPrompt();
  });
  els.generateBtn.addEventListener("click", run);
  els.stopBtn.addEventListener("click", stop);
  els.addContextBtn.addEventListener("click", () => {
    if (!store.getBook()) return;
    // While a bulk queue is armed, there's no single "target" node to exclude
    // from picking — each queued block excludes only itself, at generate time.
    store.startContextPick(store.getBulkIds().length >= 2 ? null : current.targetId);
  });
  els.contextAllBtn?.addEventListener("click", () => {
    if (!store.getBook()) return;
    store.selectAllContext();
  });
  els.sparkBtn.addEventListener("click", () => {
    if (!store.getBook()) return;
    store.startSparkPick(store.getSelectedId());
  });
  els.bulkBtn?.addEventListener("click", () => {
    if (!store.getBook()) return;
    store.startBulkPick();
  });
  els.bulkClearBtn?.addEventListener("click", () => store.clearBulk());
  els.bulkDeleteBtn?.addEventListener("click", deleteBulkSelection);

  els.advToggle.addEventListener("click", () => setAdvOpen(!advOpen));
  els.oaInput.addEventListener("input", () => {
    updateOaBadge();
    clearTimeout(oaSaveTimer);
    oaSaveTimer = setTimeout(commitOa, 600);   // debounced — typing shouldn't re-render the tree on every keystroke
  });
  els.oaInput.addEventListener("blur", commitOa);
  els.oaClear.addEventListener("click", () => {
    els.oaInput.value = "";
    updateOaBadge();
    commitOa();
  });
}

/** Persist the textarea's current value to the book's settings (debounced
 *  while typing, flushed immediately on blur/Clear). A no-op if nothing
 *  actually changed, so it doesn't mark the book dirty for free. */
function commitOa() {
  clearTimeout(oaSaveTimer);
  const v = els.oaInput.value;
  if (v !== store.getSetting("overarchingPrompt")) store.setSetting("overarchingPrompt", v);
}

function updateOaBadge() {
  els.oaBadge.hidden = !(els.oaInput.value || "").trim();
}

function setAdvOpen(open) {
  advOpen = open;
  els.advBody.hidden = !open;
  els.advToggle.setAttribute("aria-expanded", String(open));
  els.advToggle.classList.toggle("is-open", open);
}

/** Image frequency + the two source checkboxes only make sense while "Use
 *  images" itself is on — dimmed and inert otherwise, rather than hidden
 *  outright, so their own state stays visible even while the whole feature
 *  is off. */
function syncImageSourcesEnabled() {
  const on = els.useImages.checked;
  els.imageOptions.classList.toggle("is-disabled", !on);
  els.srcWikimedia.disabled = !on;
  els.srcPexels.disabled = !on;
  els.imageFreq.querySelectorAll(".chip").forEach((c) => { c.disabled = !on; });
}

/** Same treatment for diagrams: frequency + engine checkboxes dim while the
 *  master diagram toggle is off. */
function syncDiagramsEnabled() {
  const on = els.useDiagrams.checked;
  els.diagramOptions.classList.toggle("is-disabled", !on);
  els.kindMermaid.disabled = !on;
  els.kindBlocks.disabled = !on;
  els.kindVega.disabled = !on;
  els.diagramFreq.querySelectorAll(".chip").forEach((c) => { c.disabled = !on; });
}

function syncCalloutEnabled() {
  const on = els.useCallouts.checked;
  els.calloutOptions.classList.toggle("is-disabled", !on);
  els.calloutFreq.querySelectorAll(".chip").forEach((c) => { c.disabled = !on; });
}

function buildChips(container, values, settingKey) {
  container.innerHTML = "";
  for (const v of values) {
    const chip = document.createElement("button");
    chip.className = "chip toggle";
    chip.textContent = v;
    chip.dataset.value = v;
    chip.setAttribute("role", "radio");
    chip.addEventListener("click", () => {
      store.setSetting(settingKey, v);
      syncChips(container, v);
      if (!promptDirty) refreshPrompt();
    });
    container.append(chip);
  }
}

function syncChips(container, value) {
  container.querySelectorAll(".chip").forEach((c) => {
    const on = c.dataset.value === value;
    c.classList.toggle("active", on);
    c.setAttribute("aria-checked", String(on));
  });
}

// ---- custom tones ---------------------------------------------------------

function renderToneChips() {
  if (!els.tones) return;
  els.tones.innerHTML = "";
  const builtIns = TONES.map((label) => toneEntries[label] || { key: label, label, description: "", custom: false });
  const custom = Object.entries(toneEntries)
    .filter(([key]) => !TONES.includes(key) && toneEntries[key])
    .map(([key, t]) => ({ ...t, key: t.key || key }))
    .sort((a, b) => (a.created || 0) - (b.created || 0));
  for (const t of [...builtIns, ...custom]) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "chip toggle";
    if (t.custom) btn.classList.add("is-custom-tone");
    btn.textContent = t.label || t.key;
    btn.dataset.value = t.key;
    btn.setAttribute("role", "radio");
    if (t.description) btn.title = t.custom ? `Custom tone — ${t.description}` : t.description;
    btn.addEventListener("click", () => {
      store.setSetting("tone", t.key);
      syncChips(els.tones, t.key);
    });
    els.tones.append(btn);
  }
}

async function loadTones() {
  let server = {};
  try {
    const res = await getTones();
    if (res && typeof res === "object") server = { ...res };
  } catch { server = {}; }
  // Restore browser-cached custom tones the server lost on a redeploy, then
  // mirror any server-side customs this browser hasn't seen yet.
  const cached = await vault.listTones().catch(() => []);
  for (const t of cached) {
    if (!t.key || server[t.key] || TONES.includes(t.key)) continue;
    try {
      const res = await restoreTone(t.key, { label: t.label, description: t.description, created: t.created });
      if (res && res.tone) server[t.key] = { key: t.key, ...res.tone };
    } catch { /* vault restore unavailable */ }
  }
  toneEntries = { ...builtinToneEntries(), ...server };
  for (const [key, t] of Object.entries(toneEntries)) {
    if (t && t.custom) {
      try { await vault.putTone(key, t); } catch { /* vault unavailable */ }
    }
  }
  renderToneChips();
  syncChips(els.tones, store.getSetting("tone"));
}

function setToneError(msg) {
  if (!els.toneError) return;
  els.toneError.hidden = !msg;
  els.toneError.textContent = msg || "";
}

function openToneModal() {
  if (!els.toneModal) return;
  els.toneName.value = "";
  els.toneDescription.value = TONE_EXAMPLE;
  setToneError("");
  els.toneModal.hidden = false;
  els.toneModal.querySelector(".modal")?.scrollTo?.(0, 0);
  setTimeout(() => els.toneName?.focus(), 0);
}

function closeToneModal() {
  if (toneSaving || !els.toneModal) return;
  els.toneModal.hidden = true;
  setToneError("");
}

async function saveTone() {
  if (toneSaving || !els.toneModal) return;
  const label = els.toneName.value.trim();
  const description = els.toneDescription.value.trim();
  if (!label) { setToneError("Give the tone a name."); els.toneName.focus(); return; }
  if (!description) { setToneError("Describe how the tone should sound."); els.toneDescription.focus(); return; }
  toneSaving = true;
  els.toneSave.disabled = true;
  setToneError("");
  try {
    const res = await createTone({ label, description });
    const key = res.key;
    const tone = res.tone || { label, description, custom: true };
    toneEntries[key] = { key, ...tone };
    try { await vault.putTone(key, tone); } catch { /* vault unavailable */ }
    renderToneChips();
    if (store.getBook()) {
      store.setSetting("tone", key);
      syncChips(els.tones, key);
    }
    toneSaving = false;
    els.toneModal.hidden = true;
  } catch (err) {
    setToneError(String(err.message || err));
  } finally {
    toneSaving = false;
    els.toneSave.disabled = false;
  }
}

// ---- admin-only full prompt debug preview ---------------------------------

export function setPromptPreviewAdmin(admin) {
  isAdmin = !!admin;
  if (els.promptPreview) els.promptPreview.hidden = !isAdmin;
  if (!isAdmin && promptPreviewOpen) setPromptPreviewOpen(false);
}

async function refreshPromptAdmin() {
  try {
    const s = await getSettings();
    setPromptPreviewAdmin(!!s?.admin);
  } catch {
    setPromptPreviewAdmin(false);
  }
}

function setPromptPreviewOpen(open) {
  promptPreviewOpen = !!open && isAdmin;
  if (els.promptPreviewBody) els.promptPreviewBody.hidden = !promptPreviewOpen;
  if (els.promptPreviewToggle) {
    els.promptPreviewToggle.setAttribute("aria-expanded", String(promptPreviewOpen));
    els.promptPreviewToggle.classList.toggle("is-open", promptPreviewOpen);
  }
  if (promptPreviewOpen) loadPromptPreview();
}

function previewStatus(message, kind = "") {
  if (!els.promptPreviewStatus) return;
  els.promptPreviewStatus.hidden = !message;
  els.promptPreviewStatus.textContent = message || "";
  els.promptPreviewStatus.className = `ai-status ${kind}`;
}

async function loadPromptPreview() {
  if (!isAdmin || !els.promptPreviewMessages) return;
  const payload = previewPayload();
  if (!payload) {
    previewStatus("No book or target selected to preview.", "err");
    return;
  }
  previewStatus("Building the exact prompt…", "busy");
  try {
    // Make sure unsaved book settings (overarching prompt, tone, etc.) are on
    // the server before it reads the book to assemble the prompt.
    await store.flush();
    const res = await previewGenerationPrompt(payload);
    renderPromptPreview(res);
    previewStatus("");
  } catch (err) {
    previewStatus(String(err.message || err), "err");
  }
}

function renderPromptPreview(res) {
  if (!els.promptPreviewMessages) return;
  els.promptPreviewMessages.innerHTML = "";
  const metaBits = [
    `${res.providerLabel || res.provider || "model"} · ${res.model || ""}`.trim(),
    `${res.messages?.length || 0} message${(res.messages?.length || 0) === 1 ? "" : "s"}`,
    `~${Number(res.approxTokens || 0).toLocaleString()} tokens`,
    `${Number(res.totalChars || 0).toLocaleString()} chars`,
    `mode: ${res.mode}`,
  ];
  if (res.refine) metaBits.push("refine draft included");
  if (res.contextCount) metaBits.push(`${res.contextCount} context block${res.contextCount === 1 ? "" : "s"}`);
  const qt = res.quotaTargets || {};
  const qbits = Object.entries(qt).map(([k, v]) => `${k} ${v[0]}-${v[1]}`);
  if (qbits.length) metaBits.push(`quotas: ${qbits.join(", ")}`);
  if (res.minWords) metaBits.push(`prose floor: ${res.minWords} words`);
  if (els.promptPreviewMeta) els.promptPreviewMeta.textContent = metaBits.join(" · ");
  for (const msg of res.messages || []) {
    const wrap = document.createElement("div");
    wrap.className = `ai-full-prompt-msg role-${msg.role || "user"}`;
    const head = document.createElement("div");
    head.className = "ai-full-prompt-role";
    head.textContent = msg.role === "system" ? "SYSTEM MESSAGE" : `${(msg.role || "user").toUpperCase()} MESSAGE`;
    const pre = document.createElement("pre");
    pre.className = "ai-full-prompt-text";
    pre.textContent = msg.content || "";
    wrap.append(head, pre);
    els.promptPreviewMessages.append(wrap);
  }
}

/** The exact request body /api/ai/generate would receive for the current dock
 *  state. Used by run() and by the admin prompt preview so they cannot drift. */
function collectGenerationPayload() {
  const book = store.getBook();
  if (!book) return null;
  return {
    mode: current.mode,
    bookId: book.id,
    nodeId: current.targetId,
    count: Number(els.count.value) || 3,
    prompt: els.prompt.value.trim(),
    tone: store.getSetting("tone"),
    depth: store.getSetting("depth"),
    refine: current.mode === "content" && sectionHasContent() && refineMode === "refine",
    contextIds: store.getContextIds().slice(),
    useImages: current.mode === "content" && store.getSetting("useImages"),
    useWikimedia: store.getSetting("useWikimedia"),
    usePexels: store.getSetting("usePexels"),
    imageFrequency: store.getSetting("imageFrequency"),
    diagramFrequency: store.getSetting("diagramFrequency"),
    useDiagrams: store.getSetting("useDiagrams") !== false,
    useMermaid: store.getSetting("useMermaid") !== false,
    useStructuredBlocks: !!store.getSetting("useStructuredBlocks"),
    useVegaLite: !!store.getSetting("useVegaLite"),
    useCallouts: current.mode === "content" && !!store.getSetting("useCallouts"),
    calloutFrequency: store.getSetting("calloutFrequency"),
    length: store.getSetting("length"),
    summarySection: store.getSetting("summarySection"),
    terminologySection: store.getSetting("terminologySection"),
  };
}

function previewPayload() {
  const base = collectGenerationPayload();
  if (!base) return null;
  if (!bulkArmed()) return base;
  // Bulk runs one request per queued block; inspect the first one (with the
  // shared instruction appended exactly the way runBulk() does).
  const ids = store.getBulkIds();
  const bt = store.getBulkType();
  const hit = ids.length ? store.findNode(ids[0]) : null;
  if (!hit || !bt) return base;
  const mode = bt === "heading" ? "subheadings"
    : bt === "subheading" ? (subMode === "subheadings" ? "subheadings" : "content")
    : "content";
  const targetId = bt === "section" ? (hit.parent?.id ?? null) : hit.node.id;
  const topic = store.getBook()?.topic || store.getBook()?.title || "";
  let prompt = fillTemplate(mode, { topic, count: base.count, selectedId: ids[0] });
  const shared = els.prompt.value.trim();
  if (shared) prompt += `\n\n${shared}`;
  return { ...base, mode, nodeId: targetId, prompt, refine: false };
}

export function updateDock(state) {
  const bookId = state.book?.id || "";
  if (lastSig !== null && !lastSig.startsWith(bookId + "|")) promptDirty = false;

  // Re-seed the overarching-prompt textarea only when the book itself changes
  // (never on every re-render — that would stomp on what the user is typing).
  if (bookId !== oaLastBookId) {
    oaLastBookId = bookId;
    clearTimeout(oaSaveTimer);
    els.oaInput.value = state.book ? (store.getSetting("overarchingPrompt") || "") : "";
    updateOaBadge();
    setAdvOpen(false);
  }

  const sig = `${bookId}|${state.book?.topic || ""}|${state.selectedId || ""}`;
  const changed = sig !== lastSig;

  // The selected node — is it a subheading? decide the default Sub-topics/Content.
  const selHit = state.selectedId ? store.findNode(state.selectedId) : null;
  const onSubheading = selHit?.node?.type === "subheading";
  if (changed) {
    subModeUserSet = false;
    subMode = onSubheading && hasSubTopics(selHit.node) ? "subheadings" : "content";
  }

  const { mode, targetId } = resolveMode(state.selectedId, onSubheading ? subMode : undefined);
  current = { mode, targetId };

  if (changed) {
    lastSig = sig;
    refineMode = "replace";
    els.refineRow.querySelectorAll(".seg-btn")
      .forEach((x) => x.classList.toggle("active", x.dataset.refine === "replace"));
    if (!promptDirty && !ctrl) refreshPrompt();
  }

  syncChips(els.tones, store.getSetting("tone"));
  syncChips(els.depths, store.getSetting("depth"));
  els.refineRow.hidden = !(mode === "content" && sectionHasContent());

  els.contentOptions.hidden = mode !== "content";
  els.useDiagrams.checked = store.getSetting("useDiagrams") !== false;
  els.kindMermaid.checked = store.getSetting("useMermaid") !== false;
  els.kindBlocks.checked = !!store.getSetting("useStructuredBlocks");
  els.kindVega.checked = !!store.getSetting("useVegaLite");
  syncChips(els.diagramFreq, store.getSetting("diagramFrequency"));
  syncDiagramsEnabled();
  syncChips(els.length, store.getSetting("length"));
  els.summarySection.checked = store.getSetting("summarySection") !== false;
  els.terminologySection.checked = !!store.getSetting("terminologySection");

  els.imagesBlock.hidden = mode !== "content";
  els.useImages.checked = !!store.getSetting("useImages");
  syncChips(els.imageFreq, store.getSetting("imageFrequency"));
  els.srcWikimedia.checked = store.getSetting("useWikimedia") !== false;
  els.srcPexels.checked = store.getSetting("usePexels") !== false;
  syncImageSourcesEnabled();

  els.calloutsBlock.hidden = mode !== "content";
  els.useCallouts.checked = !!store.getSetting("useCallouts");
  syncChips(els.calloutFreq, store.getSetting("calloutFrequency"));
  syncCalloutEnabled();

  els.subModeRow.hidden = !onSubheading;
  els.subModeRow.querySelectorAll(".seg-btn")
    .forEach((x) => x.classList.toggle("active", x.dataset.sub === subMode));

  renderContextChips(state);

  els.modeChip.textContent = mode;
  els.modeChip.dataset.mode = mode;

  els.targetPath.textContent =
    mode === "outline"
      ? "Whole textbook"
      : store.pathTo(state.selectedId).map((n) => n.title || "(untitled)").join("  ›  ");

  const label = COUNT_LABEL[mode];
  els.countRow.hidden = !label;
  if (label) els.countRow.querySelector("span").textContent = label;

  const busy = !!ctrl;
  els.generateBtn.disabled = busy || !state.book;
  els.generateBtn.textContent =
    mode === "outline" ? "Generate outline"
    : mode === "subheadings" ? (onSubheading ? "Generate sub-topics" : "Generate subheadings")
    : sectionHasContent() ? "Regenerate content"
    : "Generate content";

  applyBulkView(state);
}

/** Whenever there's a bulk queue — being picked, or just sitting there while
 *  the user switched over to add context — the dock drives N sequential
 *  generations instead of one. Overrides what `updateDock` just set. */
function applyBulkView(state) {
  renderBulkChips(state);

  const nowBulk = bulkInView();

  if (nowBulk && !wasBulk) {
    promptDirty = false;
    els.prompt.value = "";
    els.prompt.placeholder =
      "Optional — one extra instruction applied to every selected block (e.g. “add more diagrams”)";
    subMode = "content";
    subModeUserSet = false;
  } else if (!nowBulk && wasBulk && !bulkRunning) {
    els.prompt.placeholder = "";
    promptDirty = false;
    refreshPrompt();
  }
  wasBulk = nowBulk;
  if (!nowBulk) return;

  const ids = store.getBulkIds();
  const bt = store.getBulkType();
  const n = ids.length;
  const bmode = bt === "heading" ? "subheadings"
    : bt === "subheading" ? (subMode === "subheadings" ? "subheadings" : "content")
    : "content";

  els.subModeRow.hidden = bt !== "subheading";
  els.subModeRow.querySelectorAll(".seg-btn")
    .forEach((x) => x.classList.toggle("active", x.dataset.sub === subMode));
  els.refineRow.hidden = true;
  els.contentOptions.hidden = bmode !== "content";
  els.imagesBlock.hidden = bmode !== "content";
  els.calloutsBlock.hidden = bmode !== "content";
  els.countRow.hidden = bmode !== "subheadings";
  if (bmode === "subheadings") els.countRow.querySelector("span").textContent = "Subheadings per block";

  els.modeChip.textContent = "bulk";
  els.modeChip.dataset.mode = bmode;
  els.targetPath.textContent = n
    ? `${n} ${bt}${n > 1 ? "s" : ""} — generated one at a time`
    : "Pick sibling blocks in the outline";

  const verb = bmode === "subheadings"
    ? (bt === "heading" ? "subheadings" : "sub-topics") : "content";
  els.generateBtn.textContent = n >= 2 ? `Generate ${verb} ×${n}` : "Pick 2 or more blocks";
  els.generateBtn.disabled = !!ctrl || !state.book || n < 2;
}

/** The queued bulk-generation blocks — shown as removable chips regardless of
 *  which picker (bulk or context) is currently open, so switching over to add
 *  context doesn't make the queue disappear from view. */
function renderBulkChips(state) {
  const ids = store.getBulkIds();
  if (els.bulkQueue) els.bulkQueue.hidden = ids.length === 0;
  if (!els.bulkChips) return;
  els.bulkChips.innerHTML = "";
  for (const id of ids) {
    const hit = store.findNode(id);
    if (!hit) continue;
    const chip = document.createElement("span");
    chip.className = "ctx-chip bulk-chip";
    chip.innerHTML =
      `<b>${TYPE_ICON[hit.node.type] || "·"}</b>` +
      `<span>${escapeHtml(hit.node.title || "(untitled)")}</span>` +
      `<button title="Remove from bulk" aria-label="Remove">✕</button>`;
    chip.querySelector("button").addEventListener("click", () => store.removeBulk(id));
    els.bulkChips.append(chip);
  }
}

/** Delete every currently-queued bulk block (and everything inside it) from
 *  the book itself — distinct from "Clear", which just empties the queue
 *  without touching the tree. */
function deleteBulkSelection() {
  const ids = store.getBulkIds().slice();
  if (!ids.length) return;
  const n = ids.length;
  const ok = confirm(
    n === 1
      ? "Delete this block and everything inside it? This can't be undone from here."
      : `Delete these ${n} blocks and everything inside them? This can't be undone from here.`,
  );
  if (!ok) return;
  for (const id of ids) store.removeNode(id);
  store.clearBulk();
}

const TYPE_ICON = { heading: "H", subheading: "S", section: "¶" };

function nodeOwnLen(node) {
  return (node.content || "").length + (node.title || "").length + 6;
}

function renderContextChips(state) {
  const ctxPick = store.isContextPick();
  const sparkPick = store.isSparkPick();
  const bulkPick = store.isBulkPick();
  const bulkQueued = store.getBulkIds().length;
  const ids = store.getContextIds();
  const roots = store.contextRootIds();
  const idSet = new Set(ids);

  // Context and bulk are meant to be combined — picking one no longer locks
  // out the other. Spark is a separate, exclusive flow.
  els.addContextBtn.textContent = ctxPick ? "Done" : "＋ Add context";
  els.addContextBtn.classList.toggle("active", ctxPick);
  els.addContextBtn.disabled = !state.book || sparkPick;
  if (els.contextAllBtn) els.contextAllBtn.disabled = !state.book || sparkPick;
  els.sparkBtn.classList.toggle("active", sparkPick || store.isSparkModalOpen());
  els.sparkBtn.disabled = !state.book || ctxPick || bulkPick || bulkQueued > 0;
  if (els.bulkBtn) {
    els.bulkBtn.classList.toggle("active", bulkPick);
    els.bulkBtn.disabled = !state.book || sparkPick;
    els.bulkBtn.textContent = bulkPick ? "Done"
      : bulkQueued ? `⧉ Bulk (${bulkQueued})`
      : "⧉ Bulk";
  }

  els.contextChips.innerHTML = "";
  els.contextChips.hidden = ids.length === 0;

  let bytes = 0;
  for (const id of ids) {
    const hit = store.findNode(id);
    if (hit) bytes += nodeOwnLen(hit.node);
  }
  for (const id of roots) {
    const hit = store.findNode(id);
    if (!hit) continue;
    let nested = 0;
    store.walk(hit.node.children || [], (n) => { if (idSet.has(n.id)) nested++; });
    const base = hit.node.type === "section"
      ? (hit.parent?.title ? `${hit.parent.title} · content` : "Section content")
      : (hit.node.title || "(untitled)");
    const chip = document.createElement("span");
    chip.className = "ctx-chip";
    chip.innerHTML =
      `<b>${TYPE_ICON[hit.node.type] || "·"}</b>` +
      `<span>${escapeHtml(base)}${nested ? ` <i>+${nested}</i>` : ""}</span>` +
      `<button title="Remove" aria-label="Remove">✕</button>`;
    chip.querySelector("button").addEventListener("click", () => store.removeContext(id));
    els.contextChips.append(chip);
  }
  if (ids.length) {
    const hint = document.createElement("span");
    hint.className = "ctx-hint";
    const approx = bytes > 1200 ? `~${Math.round(bytes / 1000)}k chars` : `~${bytes} chars`;
    hint.textContent = `${ids.length} block${ids.length > 1 ? "s" : ""} · ${approx}`;
    els.contextChips.append(hint);
    const clearAll = document.createElement("button");
    clearAll.type = "button";
    clearAll.className = "mini-link ctx-clear-all";
    clearAll.textContent = "Clear all";
    clearAll.addEventListener("click", () => store.clearContext());
    els.contextChips.append(clearAll);
  }
}

function escapeHtml(s) {
  return s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}

function sectionHasContent() {
  if (current.mode !== "content" || !current.targetId) return false;
  const hit = store.findNode(current.targetId);
  const node = hit?.node;
  if (!node) return false;
  if (node.type === "section") return (node.content || "").trim().length > 0;
  const sec = (node.children || []).find((c) => c.type === "section");
  return !!(sec && (sec.content || "").trim());
}

function refreshPrompt() {
  if (bulkInView()) return;   // the prompt box is a shared instruction here
  const book = store.getBook();
  els.prompt.value = fillTemplate(current.mode, {
    topic: book?.topic || book?.title || "",
    count: Number(els.count.value) || 3,
    selectedId: store.getSelectedId(),
  });
}

function setStatus(msg, kind = "") {
  els.status.hidden = !msg;
  els.status.textContent = msg || "";
  els.status.className = `ai-status ${kind}`;
}

/** The provider-reported token usage for this generation (if it arrived) as a
 *  short suffix for the status line. The detailed breakdown lives in the
 *  admin Usage tab; here it's just a quiet cost signal. */
function usageNote(usage) {
  const total = Number(usage?.total_tokens || 0);
  if (!total) return "";
  const fmt = (x) => Number(x || 0).toLocaleString();
  return ` · ${fmt(total)} tokens (${fmt(usage.prompt_tokens)} in / ${fmt(usage.completion_tokens)} out)`;
}

async function run() {
  const book = store.getBook();
  if (!book || ctrl) return;
  if (bulkArmed()) { runBulk(); return; }

  const refine = current.mode === "content" && sectionHasContent() && refineMode === "refine";

  const contextIds = store.getContextIds().slice();
  store.endPick();

  const payload = collectGenerationPayload();

  els.stream.hidden = current.mode === "content";
  els.stream.textContent = "";
  const ctxNote = contextIds.length ? ` with ${contextIds.length} context block${contextIds.length > 1 ? "s" : ""}` : "";
  setStatus((refine ? "Refining draft" : "Contacting the model") + ctxNote + "…", "busy");
  toggleBusy(true);

  let sectionId = null;
  let lastRendered = null;

  ctrl = streamGenerate(payload, {
    onStart: (info) => setStatus(
      (refine ? "Refining" : "Generating") +
        (info?.label ? ` with ${info.label}` : "") + "…",
      "busy",
    ),
    onDelta: (_piece, full) => {
      if (current.mode === "content") {
        if (!sectionId) {
          const sec = store.ensureSection(current.targetId);
          sectionId = sec?.id ?? null;
          if (sectionId) store.select(sectionId);
        }
        throttledRenderSection(sectionId, full);
      } else {
        els.stream.textContent = full;
        els.stream.scrollTop = els.stream.scrollHeight;
      }
    },
    onStatus: (msg) => setStatus(msg, "busy"),
    onRevise: (full) => {
      // The server just resolved ```image-search placeholders into real
      // images (or dropped ones with no match) — an unthrottled render so
      // this final correction can never be swallowed by throttledRenderSection.
      vault.cacheAssetsFromText(full);
      if (current.mode === "content" && sectionId) { renderSection(sectionId, full); lastRendered = full; }
    },
    onDone: async (full, info) => {
      if (current.mode === "content") {
        full = stripUnresolvedPlaceholders(full);
        vault.cacheAssetsFromText(full);
        if (!sectionId) {
          const sec = store.ensureSection(current.targetId);
          sectionId = sec?.id ?? null;
        }
        if (sectionId) {
          // Let this section's images finish loading before setContent()
          // triggers a full tree re-render that would tear them down mid-flight.
          await waitForBlockImages(sectionId);
          store.setContent(sectionId, full);
          // Skip re-rendering if onRevise already rendered this exact text —
          // re-inserting freshly-loading <img> elements a second time can
          // race with the browser's own image-load state and false-flag a
          // perfectly good image as broken.
          if (full !== lastRendered) renderSection(sectionId, full);
        }
        const note = usageNote(info?.usage);
        if (!full.trim()) {
          setStatus("The model returned nothing." + note, "err");
        } else if (info?.truncated) {
          // The server already asked the model to continue (see
          // MAX_CONTINUATIONS in app.py) and it still stopped mid-thought —
          // Gemini drops the stream without a finish_reason sometimes, so the
          // text ends mid-sentence and must not be reported as a clean success.
          setStatus(
            "Content saved, but the reply stopped before it finished — the ending may " +
            "be missing. Try generating again, or a shorter Length setting." + note,
            "err",
          );
        } else {
          setStatus("Content updated ✓" + note, "ok");
        }
      } else {
        const titles = parseList(full);
        if (titles.length && current.mode === "outline") {
          store.appendChildren(null, "heading", titles);
        } else if (titles.length) {
          store.appendChildren(current.targetId, "subheading", titles);
        }
        setStatus(
          (titles.length
            ? `Added ${titles.length} ${current.mode === "outline" ? "headings" : "subheadings"} ✓`
            : "No list items found in the response.") + usageNote(info?.usage),
          titles.length ? "ok" : "err",
        );
        els.stream.hidden = true;
      }
      finish();
    },
    onError: (msg) => { setStatus(msg, "err"); finish(); },
  });
}

// ---- bulk generate: N sibling blocks, one independent request each ----------

/** Run one generation to completion. Resolves with `{ text, truncated }` —
 *  text is "" if aborted, and `truncated` is true when the server's own
 *  continuation rounds still ended at the model's output limit. Writes into
 *  the tree exactly like the single-node flow. */
function streamOnce(payload, mode, targetId) {
  return new Promise((resolve, reject) => {
    let sectionId = null;
    let lastRendered = null;
    const c = streamGenerate(payload, {
      onDelta: (_piece, full) => {
        if (mode === "content") {
          if (!sectionId) {
            const sec = store.ensureSection(targetId);
            sectionId = sec?.id ?? null;
            if (sectionId) store.select(sectionId);
          }
          throttledRenderSection(sectionId, full);
        } else {
          els.stream.textContent = full;
          els.stream.scrollTop = els.stream.scrollHeight;
        }
      },
      onStatus: (msg) => setStatus(msg, "busy"),
      onRevise: (full) => {
        if (mode === "content" && sectionId) { renderSection(sectionId, full); lastRendered = full; }
      },
      onDone: async (full, info) => {
        if (mode === "content") {
          full = stripUnresolvedPlaceholders(full);
          vault.cacheAssetsFromText(full);
          if (!sectionId) {
            const sec = store.ensureSection(targetId);
            sectionId = sec?.id ?? null;
          }
          if (sectionId) {
            await waitForBlockImages(sectionId);
            store.setContent(sectionId, full);
            if (full !== lastRendered) renderSection(sectionId, full);
          }
        } else {
          const titles = parseList(full);
          if (titles.length) store.appendChildren(targetId, "subheading", titles);
        }
        resolve({ text: full, truncated: !!info?.truncated, usage: info?.usage || null });
      },
      onError: (msg) => reject(new Error(msg)),
    });
    ctrl = c;
    c.signal.addEventListener("abort", () => resolve({ text: "", truncated: false, usage: null }), { once: true });
  });
}

async function runBulk() {
  const book = store.getBook();
  const ids = store.getBulkIds().slice();
  const bt = store.getBulkType();
  if (!book || ctrl || ids.length < 2 || !bt) return;

  const mode = bt === "heading" ? "subheadings"
    : bt === "subheading" ? (subMode === "subheadings" ? "subheadings" : "content")
    : "content";
  const count = Number(els.count.value) || 3;
  const tone = store.getSetting("tone");
  const depth = store.getSetting("depth");
  // Snapshot the context set now — it may include some of the very blocks
  // about to be generated (picked as context for one another); the backend
  // excludes each block from its own context automatically as it's generated.
  const contextIds = store.getContextIds().slice();
  const shared = els.prompt.value.trim();
  const topic = book.topic || book.title || "";

  store.clearBulk();             // the queue is consumed — drop it
  store.endPick();                // and close whichever picker was open
  toggleBusy(true);
  bulkRunning = true;
  els.stream.hidden = mode === "content";
  els.stream.textContent = "";

  let done = 0;
  let cutShort = 0;
  let bulkTokens = 0;
  for (let i = 0; i < ids.length && bulkRunning; i++) {
    const hit = store.findNode(ids[i]);
    if (!hit) continue;
    const targetId = bt === "section" ? (hit.parent?.id ?? null) : hit.node.id;
    if (!targetId) continue;

    const label = hit.node.title || "(untitled)";
    setStatus(`Generating ${i + 1} of ${ids.length}: ${label}…`, "busy");

    let prompt = fillTemplate(mode, { topic, count, selectedId: ids[i] });
    if (shared) prompt += `\n\n${shared}`;

    // Flush first: if an earlier block in this same run is picked as context
    // for this one, the server needs its freshly-generated content on disk.
    await store.flush();

    try {
      const { text: full, truncated, usage } = await streamOnce(
        { mode, bookId: book.id, nodeId: targetId, count, prompt,
          tone, depth, refine: false, contextIds,
          useImages: mode === "content" && store.getSetting("useImages"),
          useWikimedia: store.getSetting("useWikimedia"),
          usePexels: store.getSetting("usePexels"),
          imageFrequency: store.getSetting("imageFrequency"),
          diagramFrequency: store.getSetting("diagramFrequency"),
          useDiagrams: store.getSetting("useDiagrams") !== false,
          useMermaid: store.getSetting("useMermaid") !== false,
          useStructuredBlocks: !!store.getSetting("useStructuredBlocks"),
          useVegaLite: !!store.getSetting("useVegaLite"),
          useCallouts: mode === "content" && !!store.getSetting("useCallouts"),
          calloutFrequency: store.getSetting("calloutFrequency"),
          length: store.getSetting("length"),
          summarySection: store.getSetting("summarySection"),
          terminologySection: store.getSetting("terminologySection") },
        mode, targetId,
      );
      if (full && full.trim()) done += 1;
      bulkTokens += Number(usage?.total_tokens || 0);
      if (truncated) cutShort += 1;
      else if (!bulkRunning) break;   // aborted
    } catch (err) {
      setStatus(`Stopped at “${label}”: ${err.message || err}`, "err");
      bulkRunning = false;
      break;
    }
  }

  const total = ids.length;
  bulkRunning = false;
  ctrl = null;
  toggleBusy(false);
  els.stream.hidden = true;
  lastSig = null;
  updateDock(store.getState());
  store.flush();
  setStatus(
    `Bulk generate: ${done} of ${total} done${done === total ? " ✓" : ""}`
      + (cutShort ? ` — ${cutShort} stopped early and may be cut short` : "")
      + (bulkTokens ? ` · ${bulkTokens.toLocaleString()} tokens` : ""),
    cutShort ? "err" : done === total ? "ok" : done ? "" : "err",
  );
}

function stop() {
  if (bulkRunning) { bulkRunning = false; ctrl?.abort(); setStatus("Stopping…", ""); return; }
  ctrl?.abort();
  finish();
  setStatus("Stopped.", "");
}

function finish() {
  ctrl = null;
  toggleBusy(false);
  lastSig = null;
  updateDock(store.getState());
  store.flush();
}

function toggleBusy(busy) {
  els.generateBtn.hidden = busy;
  els.stopBtn.hidden = !busy;
}

function throttledRenderSection(id, text) {
  const now = Date.now();
  if (now - renderThrottle < 400) return;
  renderThrottle = now;
  renderSection(id, text, false);   // skip Mermaid on partial streamed text
}

function renderSection(id, text, mermaid = true) {
  const block = document.querySelector(`.block[data-id="${id}"]`);
  if (block && block._renderBody) block._renderBody(text, { mermaid });
}

// store.setContent() always triggers a full tree re-render (tree.js tears
// down and rebuilds every block on every store change — see CLAUDE.md), which
// destroys and recreates any <img> elements this exact section just rendered
// via onRevise's renderSection call a moment earlier. If that recreation
// interrupts an in-flight image load, the browser can hand the fresh <img>
// a false failure. Waiting here for the currently-rendered images to settle
// (load or error) means the teardown always happens *after* the browser has
// already cached the result, so the recreated <img> resolves instantly and
// correctly. Capped so one hung request can't stall saving indefinitely.
function waitForBlockImages(id, timeoutMs = 4000) {
  const block = document.querySelector(`.block[data-id="${id}"]`);
  if (!block) return Promise.resolve();
  const pending = Array.from(block.querySelectorAll("img")).filter((img) => !img.complete);
  if (!pending.length) return Promise.resolve();
  return Promise.race([
    Promise.all(pending.map((img) => new Promise((resolve) => {
      img.addEventListener("load", resolve, { once: true });
      img.addEventListener("error", resolve, { once: true });
    }))),
    new Promise((resolve) => setTimeout(resolve, timeoutMs)),
  ]);
}
