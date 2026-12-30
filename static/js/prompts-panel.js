// Settings → Advanced: edit the prompt text the app sends to the model.
//
// The canonical text lives in prompts.defaults.json (golden); this panel edits
// sparse overrides in prompts.local.json. "Reset" deletes an override so the
// block falls back to whatever the golden file currently says.

import {
  getPrompts, savePrompts, resetPrompts, previewPrompt,
  exportPrompts, exportAllPrompts, importPrompts,
} from "./api.js";
import { TONES, DEPTHS } from "./prompts.js";
import { openPromptTest } from "./prompt-test.js";

let els = {};
let blocks = [];
let loaded = false;
let activeGroup = "";
let filterText = "";

// Groups shown as sub-tabs, in the order they're most useful rather than the
// file's alphabetical order; any group not listed here still gets a tab, at
// the end, so a new group in prompts.defaults.json never goes missing.
const GROUP_ORDER = [
  "Content", "Tone & depth", "Outline & subheadings", "Context & task",
  "Shared", "Spark", "Spark modes",
];

export function mountPromptsPanel(refs) {
  els = refs;

  els.saveBtn.addEventListener("click", save);
  els.resetAll.addEventListener("click", resetAll);
  els.exportBtn.addEventListener("click", exportConfig);
  els.exportAllBtn.addEventListener("click", exportAll);
  els.importBtn.addEventListener("click", () => els.importFile.click());
  els.importFile.addEventListener("change", onImportFile);
  els.filter.addEventListener("input", () => { filterText = els.filter.value.trim().toLowerCase(); render(); });
  els.previewRun.addEventListener("click", runPreview);

  for (const t of TONES) els.previewTone.appendChild(new Option(t, t));
  for (const d of DEPTHS) els.previewDepth.appendChild(new Option(d, d));
  els.previewTone.insertBefore(new Option("(no tone)", ""), els.previewTone.firstChild);
  els.previewDepth.insertBefore(new Option("(no depth)", ""), els.previewDepth.firstChild);
}

/** Called when the Prompts tab is first opened — the blocks are only fetched
 *  once, on demand, since most sessions never open this tab at all. */
export function ensurePromptsLoaded() {
  if (!loaded) load();
}

function setStatus(msg, kind = "") {
  els.status.hidden = !msg;
  els.status.textContent = msg || "";
  els.status.className = `ai-status ${kind}`;
}

async function load() {
  setStatus("Loading prompts…", "busy");
  try {
    const res = await getPrompts();
    blocks = res.blocks || [];
    loaded = true;
    fillGroups();
    render();
    setStatus("");
  } catch (err) {
    setStatus(String(err.message || err), "err");
  }
}

function fillGroups() {
  const present = [...new Set(blocks.map((b) => b.group))];
  const order = [
    ...GROUP_ORDER.filter((g) => present.includes(g)),
    ...present.filter((g) => !GROUP_ORDER.includes(g)),
  ];
  els.groups.innerHTML = "";
  for (const g of order) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "seg-btn";
    btn.setAttribute("role", "tab");
    btn.dataset.group = g;
    btn.textContent = g;
    btn.addEventListener("click", () => { activeGroup = g; paintGroupTabs(); render(); });
    els.groups.appendChild(btn);
  }
  if (!order.includes(activeGroup)) activeGroup = order[0] || "";
  paintGroupTabs();
}

function paintGroupTabs() {
  for (const btn of els.groups.querySelectorAll(".seg-btn")) {
    const on = btn.dataset.group === activeGroup;
    btn.classList.toggle("active", on);
    btn.setAttribute("aria-selected", String(on));
  }
}

function render() {
  els.list.innerHTML = "";
  const shown = blocks.filter((b) =>
    (b.group === activeGroup)
    && (!filterText || (b.label + " " + b.key + " " + b.help).toLowerCase().includes(filterText)));

  for (const b of shown) els.list.appendChild(blockRow(b));
  if (!shown.length) {
    const p = document.createElement("p");
    p.className = "export-note";
    p.textContent = "No prompts match that filter.";
    els.list.appendChild(p);
  }
}

function blockRow(b) {
  const row = document.createElement("div");
  row.className = "prompt-block";
  row.dataset.key = b.key;

  const head = document.createElement("div");
  head.className = "prompt-block-head";

  const label = document.createElement("span");
  label.className = "prompt-block-label";
  label.textContent = b.label;
  head.appendChild(label);

  if (b.tier === "careful") {
    const warn = document.createElement("span");
    warn.className = "prompt-tier";
    warn.textContent = "⚠ parsed";
    warn.title = "The app parses this text's shape — editing it can break that feature.";
    head.appendChild(warn);
  }
  if (b.modified) {
    const badge = document.createElement("span");
    badge.className = "prompt-badge";
    badge.textContent = "edited";
    head.appendChild(badge);
  }

  const reset = document.createElement("button");
  reset.type = "button";
  reset.className = "mini-link";
  reset.textContent = "Reset";
  reset.disabled = !b.modified;
  reset.addEventListener("click", () => resetOne(b.key));

  const actions = document.createElement("div");
  actions.className = "prompt-block-actions";

  // Only prose-style blocks can be tried on a sample request (see
  // prompt_demo.py); the app-parsed ones get no button at all.
  if (b.testable) {
    const test = document.createElement("button");
    test.type = "button";
    test.className = "mini-link prompt-test-btn";
    test.textContent = "🧪 Test";
    test.title = b.demoScenario || "Try this prompt on a sample request";
    test.addEventListener("click", () => {
      const ta = row.querySelector("textarea.prompt-text");
      openPromptTest(b, ta.value, (text) => { ta.value = text; });
    });
    actions.appendChild(test);
  }
  actions.appendChild(reset);
  head.appendChild(actions);
  row.appendChild(head);

  if (b.help) {
    const help = document.createElement("p");
    help.className = "export-note";
    help.textContent = b.help;
    row.appendChild(help);
  }

  const ta = document.createElement("textarea");
  ta.className = "prompt-text";
  ta.rows = Math.min(10, Math.max(3, Math.ceil(b.value.length / 110)));
  ta.value = b.value;
  ta.dataset.key = b.key;
  ta.spellcheck = false;
  row.appendChild(ta);
  const orig = document.createElement("details");
  orig.className = "prompt-orig";
  const sum = document.createElement("summary");
  sum.textContent = "Golden text";
  orig.appendChild(sum);
  const pre = document.createElement("pre");
  pre.textContent = b.default;
  orig.appendChild(pre);
  row.appendChild(orig);

  return row;
}

function collectChanges() {
  const byKey = new Map(blocks.map((b) => [b.key, b.value]));
  const changes = {};
  for (const ta of els.list.querySelectorAll("textarea.prompt-text")) {
    const key = ta.dataset.key;
    if (ta.value !== byKey.get(key)) changes[key] = ta.value;
  }
  return changes;
}

async function save() {
  const changes = collectChanges();
  if (!Object.keys(changes).length) { setStatus("Nothing changed.", ""); return; }
  els.saveBtn.disabled = true;
  setStatus("Saving…", "busy");
  try {
    const res = await savePrompts(changes);
    blocks = res.blocks || [];
    render();
    const warn = (res.warnings || []).length
      ? " — note: " + res.warnings.join("; ") : "";
    setStatus(`Saved ${Object.keys(changes).length} prompt(s). Applies to the next generation.${warn}`,
              res.warnings && res.warnings.length ? "err" : "ok");
  } catch (err) {
    setStatus(String(err.message || err), "err");
  } finally {
    els.saveBtn.disabled = false;
  }
}

async function resetOne(key) {
  try {
    const res = await resetPrompts([key]);
    blocks = res.blocks || [];
    render();
    setStatus("Reset to the golden text.", "ok");
  } catch (err) {
    setStatus(String(err.message || err), "err");
  }
}

async function resetAll() {
  if (!confirm("Reset every prompt to the golden defaults in prompts.defaults.json?")) return;
  try {
    const res = await resetPrompts(null);
    blocks = res.blocks || [];
    render();
    setStatus("All prompts reset to the golden text.", "ok");
  } catch (err) {
    setStatus(String(err.message || err), "err");
  }
}

function downloadJson(config, filename) {
  const blob = new Blob([JSON.stringify(config, null, 2) + "\n"], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

async function exportConfig() {
  els.exportBtn.disabled = true;
  setStatus("Preparing prompt export…", "busy");
  try {
    const config = await exportPrompts();
    const count = Object.keys(config.blocks || {}).length;
    downloadJson(config, `rextbooks-prompts-${new Date().toISOString().slice(0, 10)}.json`);
    const unsaved = Object.keys(collectChanges()).length > 0;
    setStatus(
      `Exported ${count} modified prompt${count === 1 ? "" : "s"}`
      + (unsaved ? " (saved config only — click Save prompts to include unsaved edits)." : "."),
      unsaved ? "err" : "ok",
    );
  } catch (err) {
    setStatus(String(err.message || err), "err");
  } finally {
    els.exportBtn.disabled = false;
  }
}

async function exportAll() {
  els.exportAllBtn.disabled = true;
  setStatus("Preparing full prompt export…", "busy");
  try {
    const config = await exportAllPrompts();
    const total = Object.keys(config.blocks || {}).length;
    const modified = Number(config.counts?.modified || 0);
    downloadJson(config, `rextbooks-prompts-all-${new Date().toISOString().slice(0, 10)}.json`);
    const unsaved = Object.keys(collectChanges()).length > 0;
    setStatus(
      `Exported all ${total} prompt${total === 1 ? "" : "s"} (current + golden source; `
      + `${modified} modified)`
      + (unsaved ? " — saved config only, click Save prompts to include unsaved edits." : "."),
      unsaved ? "err" : "ok",
    );
  } catch (err) {
    setStatus(String(err.message || err), "err");
  } finally {
    els.exportAllBtn.disabled = false;
  }
}

async function onImportFile(e) {
  const file = e.target.files[0];
  e.target.value = "";      // allow re-importing the same file
  if (!file) return;
  let config;
  try {
    config = JSON.parse(await file.text());
  } catch {
    setStatus("That file is not valid JSON.", "err");
    return;
  }
  if (!confirm(`Import prompt configuration from “${file.name}”? This replaces all current prompt overrides.`)) return;
  els.importBtn.disabled = true;
  setStatus("Importing prompts…", "busy");
  try {
    const res = await importPrompts(config);
    blocks = res.blocks || [];
    loaded = true;
    fillGroups();
    render();
    const notes = [];
    if ((res.warnings || []).length) notes.push(res.warnings.join("; "));
    if ((res.unknown || []).length) {
      const shown = res.unknown.slice(0, 5).join(", ");
      notes.push(`ignored ${res.unknown.length} unknown block${res.unknown.length === 1 ? "" : "s"}: ${shown}${res.unknown.length > 5 ? "…" : ""}`);
    }
    setStatus(
      `Imported ${res.imported || 0} prompt override${res.imported === 1 ? "" : "s"}. Applies to the next generation.`
      + (notes.length ? " Note: " + notes.join(" | ") : ""),
      notes.length ? "err" : "ok",
    );
  } catch (err) {
    setStatus(String(err.message || err), "err");
  } finally {
    els.importBtn.disabled = false;
  }
}

async function runPreview() {
  els.previewOut.textContent = "Building…";
  try {
    const res = await previewPrompt({
      mode: els.previewMode.value,
      tone: els.previewTone.value,
      depth: els.previewDepth.value,
      length: els.previewLength.value,
    });
    els.previewOut.textContent = (res.messages || [])
      .map((m) => `--- ${m.role} ---\n${m.content}`)
      .join("\n\n");
  } catch (err) {
    els.previewOut.textContent = String(err.message || err);
  }
}
