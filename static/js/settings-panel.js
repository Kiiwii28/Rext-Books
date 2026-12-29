// Settings modal: configure the generation provider, its model and its API
// key at runtime — no file editing, no restart needed. Every provider keeps
// its own model and key, so switching back and forth (or handing the same
// build to someone else, with their own key saved locally on their machine
// and never sent back to the browser once saved) costs nothing.

import { getSettings, saveSettings, testApiKey, unlockKeyBundle, lockKeyBundle } from "./api.js";
import * as store from "./store.js";
import { mountCombo, CUSTOM } from "./combo.js";

let els = {};
let blurbDefault = "";
let providers = [];   // last /api/settings provider list (browser-safe: no keys)
let modelCombo = null;
let activeTab = "ai";
let onTabChange = null;
let onAdminLost = null;
let onAdminChange = null;
let wasAdmin = false;
let lastReportedAdmin = null;

export async function mountSettings(refs, { onTab, onAdminLost: lostAdmin, onAdminChange: adminChanged } = {}) {
  els = refs;
  onTabChange = onTab || null;
  onAdminLost = lostAdmin || null;
  onAdminChange = adminChanged || null;

  // The three sections of the dialog (AI & keys / Book / Prompts). Kept as a
  // plain show/hide rather than routing: the dialog is opened from one button
  // and all three panels stay in the same DOM, so field state survives a
  // switch between tabs (typing a key, peeking at the prompt tab, coming
  // back).
  for (const btn of els.backdrop.querySelectorAll("[data-settings-tab]")) {
    btn.addEventListener("click", () => setSettingsTab(btn.dataset.settingsTab));
  }

  // The model is chosen from a themed dropdown (a native <select> renders its
  // open list in OS colours, and a <input list=datalist> only shows options
  // once the box is empty — neither matches the app). The hidden text input
  // stays the single source of the value, so Save/Test keep working unchanged;
  // "Custom model…" just reveals it for a free-form name.
  modelCombo = mountCombo(els.modelPicker, {
    onSelect: (value) => {
      if (value === CUSTOM) {
        els.modelInput.hidden = false;
        els.modelInput.value = "";
        modelCombo.setValue("");
        els.modelInput.focus();
        return;
      }
      els.modelInput.value = value;
      els.modelInput.hidden = true;
      modelCombo.setValue(value);
    },
  });
  els.modelInput.addEventListener("input", () => modelCombo.setValue(els.modelInput.value.trim()));

  els.openBtn.addEventListener("click", () => open());
  els.closeBtn.addEventListener("click", close);
  els.backdrop.addEventListener("click", (e) => { if (e.target === els.backdrop) close(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !els.backdrop.hidden) close(); });

  els.providerSelect.addEventListener("change", onProviderChange);

  els.toggleBtn.addEventListener("click", () => {
    const showing = els.keyInput.type === "text";
    els.keyInput.type = showing ? "password" : "text";
    els.toggleBtn.textContent = showing ? "👁" : "🙈";
  });

  els.pexelsToggle.addEventListener("click", () => {
    const showing = els.pexelsInput.type === "text";
    els.pexelsInput.type = showing ? "password" : "text";
    els.pexelsToggle.textContent = showing ? "👁" : "🙈";
  });
  els.pexelsClear.addEventListener("click", async () => {
    els.pexelsInput.value = "";
    try {
      await saveSettings({ pexelsApiKey: "" });
      setInline("Pexels key removed.", "ok");
      paintPexelsUsage(await refreshBadge());
    } catch (err) {
      setInline(String(err.message || err), "err");
    }
  });

  els.testBtn.addEventListener("click", onTest);
  els.saveBtn.addEventListener("click", onSave);
  els.removeBtn.addEventListener("click", onRemove);
  els.bundleUnlock.addEventListener("click", onUnlockBundle);
  els.bundleLock.addEventListener("click", onLockBundle);
  els.bundleInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); onUnlockBundle(); }
  });
  els.bundleToggle.addEventListener("click", () => toggleBundlePopover());
  els.bundlePopoverClose.addEventListener("click", () => toggleBundlePopover(false));
  document.addEventListener("click", (e) => {
    if (els.bundlePopover.hidden) return;
    if (!els.bundlePopover.contains(e.target) && !els.bundleToggle.contains(e.target)) {
      toggleBundlePopover(false);
    }
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !els.bundlePopover.hidden) {
      toggleBundlePopover(false);
      e.stopPropagation();
    }
  }, true);
  els.blurbReset.addEventListener("click", () => { els.blurbInput.value = blurbDefault; });

  // Pasting a key is enough: commit it on Enter or when the field is left, so
  // nothing depends on discovering that the Save button is a separate step.
  // (Typing a key and pressing Enter used to do nothing at all — the settings
  // form isn't a <form>, so the keystroke was simply dropped and the key was
  // lost on close.)
  els.keyInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); savePastedKey(); }
  });
  els.keyInput.addEventListener("change", () => { savePastedKey(); });

  await refreshBadge();
}

async function refreshBadge() {
  let s;
  try { s = await getSettings(); }
  catch {
    s = { hasApiKey: false, keySource: "none", provider: "", providerLabel: "",
          model: "", models: [], defaultModel: "", keyPlaceholder: "", keysUrl: "",
          providers: [], author: "", blurbTemplate: "", blurbDefault: "",
          hasPexelsKey: false };
  }
  els.openBtn.classList.toggle("needs-key", !s.hasApiKey);
  els.openBtn.title = s.hasApiKey ? "Settings" : "Settings — no API key set yet";
  return s;
}

/** Call once on startup — opens Settings automatically when nothing is
 *  configured at all (no .env, nothing saved), so a first launch isn't a
 *  dead end. Returns the settings so the caller can decide anything else. */
export async function openIfNoKey() {
  const s = await refreshBadge();
  if (!s.hasApiKey) await open(s);
  return s;
}

async function open(prefetched) {
  const s = prefetched || await refreshBadge();
  setSettingsTab(activeTab);
  applyLlmState(s);
  els.authorInput.value = s.author || "";
  blurbDefault = s.blurbDefault || "";
  els.blurbInput.value = s.blurbTemplate || blurbDefault;
  els.blurbInput.placeholder = blurbDefault;
  const book = store.getBook();
  els.titleField.hidden = !book;
  if (book) els.titleInput.value = book.title || "";
  els.pexelsInput.value = "";
  els.pexelsInput.type = "password";
  els.pexelsToggle.textContent = "👁";
  paintPexelsUsage(s);
  setInline("");
  els.backdrop.hidden = false;
  els.keyInput.focus();
}

/** Paint everything that depends on the selected provider. All of it comes
 *  from the server, so it shows what's actually saved rather than whatever
 *  happens to be typed into the form right now. */
function applyLlmState(s) {
  providers = s.providers || [];
  els.providerSelect.innerHTML = "";
  for (const p of providers) {
    const opt = document.createElement("option");
    opt.value = p.provider;
    opt.textContent = p.hasApiKey ? `${p.label} ✓` : p.label;
    els.providerSelect.appendChild(opt);
  }
  if (s.provider) els.providerSelect.value = s.provider;

  const info = providers.find((p) => p.provider === s.provider) || null;
  const label = s.providerLabel || (info ? info.label : "") || "this provider";

  // A key bundle may restrict which models this user can use — either by naming
  // the ones that are allowed ("models") or the ones that are not
  // ("excludeModels"). Read before the list is built: when a restriction
  // applies, the preset list — and "Custom model…" — must not be offered at
  // all, because the server refuses anything else. `allowed` is the server's
  // effective list, so both spellings arrive here the same way.
  const bundle = s.keyBundle || { configured: false, unlocked: false };
  const allowed = (bundle.unlocked && bundle.models && bundle.models[s.provider]) || [];
  const excluded = (bundle.unlocked && bundle.excludeModels && bundle.excludeModels[s.provider]) || [];

  els.modelInput.value = s.model || "";
  const known = allowed.length
    ? allowed.map((m) => ({ value: m, label: m }))
    : [
        { value: "", label: s.defaultModel ? `${s.defaultModel} (default)` : "Provider default" },
        ...(s.models || [])
          .filter((m) => m !== s.defaultModel)
          .map((m) => ({ value: m, label: m })),
        { value: CUSTOM, label: "Custom model…" },
      ];
  modelCombo.setItems(known);
  modelCombo.setValue(s.model || "");
  modelCombo.setDisabled(allowed.length === 1);
  // A saved name that isn't one of the presets (or a half-typed one) needs the
  // text input visible; a preset, including "default", doesn't.
  els.modelInput.hidden = allowed.length > 0 || known.some((k) => k.value === (s.model || ""));
  els.modelNote.textContent = allowed.length
    ? excluded.length
      ? `The "${bundle.label}" key bundle disallows ${excluded.join(", ")} — `
        + `you can use ${allowed.join(", ")}.`
      : `The "${bundle.label}" key bundle is limited to `
        + `${allowed.length === 1 ? "one model" : `${allowed.length} models`}: ${allowed.join(", ")}.`
    : info
      ? `${info.label} default: ${info.defaultModel}. Choose a model from the list, ` +
        `or pick "Custom model…" to type any name ${info.label} accepts.`
      : "";

  // A key bundle ("master key") supplies keys for this browser session only.
  // Any provider the bundle holds a key for stays selectable — switching is
  // stored in this browser's session, not in the shared settings file — while
  // a provider it has no key for is greyed out rather than silently failing.
  const managed = bundle.unlocked ? (bundle.providers || []) : [];
  const available = bundle.unlocked ? (bundle.availableProviders || []) : null;
  els.providerSelect.disabled = false;
  for (const opt of els.providerSelect.options) {
    opt.disabled = available ? !available.includes(opt.value) : false;
  }
  els.keyInput.disabled = managed.includes(s.provider);
  els.pexelsInput.disabled = managed.includes("pexels");
  paintKeyBundle(bundle);
  paintAdminTabs(bundle, s.admin);

  els.keyLabel.textContent = `${label} API key`;
  els.keyDest.textContent = label;
  els.keyInput.value = "";
  els.keyInput.type = "password";
  // Same convention as the Pexels field: a saved key is never echoed back, so
  // say one is saved rather than leaving the box looking empty. A bundle that
  // supplies the key says so instead (and loses that hint when it's locked or
  // when Settings is reopened without it).
  els.keyInput.placeholder = managed.includes(s.provider)
    ? `Supplied by the "${bundle.label}" key bundle`
    : s.keySource === "settings"
      ? "•••••••••••••• (saved — leave blank to keep)"
      : (s.keyPlaceholder || "");
  els.pexelsInput.placeholder = managed.includes("pexels")
    ? `Supplied by the "${bundle.label}" key bundle`
    : (s.hasPexelsKey
        ? "•••••••••••••• (saved — leave blank to keep)"
        : "Paste a Pexels API key…");
  els.toggleBtn.textContent = "👁";

  els.modelLine.textContent = `${label} · ${s.model || ""}`;
  paintStatus(s);
}

/** Pexels has no usage dashboard of its own — the only place this is ever
 *  visible is the response headers on each search call, which images.py
 *  records (config.py) every time it actually calls Pexels. Shows the
 *  last-known snapshot; nothing to show until a search has happened at
 *  least once. */
function paintPexelsUsage(s) {
  const u = s.pexelsUsage;
  if (!u || u.remaining == null || u.limit == null) { els.pexelsUsage.hidden = true; return; }
  const pct = u.limit ? Math.round((u.remaining / u.limit) * 100) : null;
  const resetIn = u.reset ? formatDuration(u.reset * 1000 - Date.now()) : null;
  const checkedAgo = u.checkedAt ? formatDuration(Date.now() - u.checkedAt * 1000) : null;
  els.pexelsUsage.textContent =
    `Usage: ${u.remaining.toLocaleString()} / ${u.limit.toLocaleString()} requests remaining` +
    (pct != null ? ` (${pct}%)` : "") +
    (resetIn ? ` · resets in ${resetIn}` : "") +
    (checkedAgo ? ` · as of ${checkedAgo} ago` : "");
  els.pexelsUsage.hidden = false;
}

function formatDuration(ms) {
  if (ms == null || !Number.isFinite(ms)) return null;
  const mins = Math.round(Math.abs(ms) / 60000);
  if (mins < 1) return "under a minute";
  const h = Math.floor(mins / 60);
  const m = mins % 60;
  if (h < 48) return h > 0 ? `${h}h ${m}m` : `${m}m`;
  const d = Math.floor(h / 24);
  return `${d}d ${h % 24}h`;
}

function close() {
  els.backdrop.hidden = true;
  toggleBundlePopover(false);   // never reopen Settings with a stray popover open
}

/** Switch between the dialog's sections. The footer follows: the prompts and
 *  passkeys tabs have their own buttons, and Remove/Test key only make sense
 *  next to the provider fields. */
function setSettingsTab(name) {
  const tabs = ["ai", "book", "prompts", "passkeys", "usage"];
  if (!tabs.includes(name)) name = "ai";
  // A hidden tab is an admin-only one the current key hasn't unlocked.
  const wanted = els.backdrop.querySelector(`[data-settings-tab="${name}"]`);
  if (wanted && wanted.hidden) name = "ai";
  activeTab = name;
  for (const btn of els.backdrop.querySelectorAll("[data-settings-tab]")) {
    const on = btn.dataset.settingsTab === name;
    btn.classList.toggle("active", on);
    btn.setAttribute("aria-selected", String(on));
  }
  for (const tab of tabs) {
    const panel = document.getElementById(`settings-tab-${tab}`);
    if (panel) panel.hidden = tab !== name;
  }
  if (els.foot) {
    els.foot.hidden = name === "prompts" || name === "passkeys" || name === "usage";
  }
  if (els.removeBtn) els.removeBtn.hidden = name !== "ai";
  if (els.testBtn) els.testBtn.hidden = name !== "ai";
  if (onTabChange) onTabChange(name);
}

/** Admin-only tabs (Prompts, Passkeys, Usage) appear only while an admin key
 *  bundle is unlocked in this browser. The server enforces the same rule on
 *  the endpoints — this just keeps the UI honest. */
const ADMIN_TABS = new Set(["prompts", "passkeys", "usage"]);

function paintAdminTabs(bundle, serverAdmin) {
  const admin = typeof serverAdmin === "boolean"
    ? serverAdmin
    : !!(bundle && bundle.unlocked && bundle.admin);
  for (const btn of els.backdrop.querySelectorAll("[data-settings-tab]")) {
    const t = btn.dataset.settingsTab;
    if (ADMIN_TABS.has(t)) btn.hidden = !admin;
  }
  if (admin !== lastReportedAdmin) {
    lastReportedAdmin = admin;
    if (onAdminChange) onAdminChange(admin);
  }
  if (wasAdmin && !admin && onAdminLost) onAdminLost();
  wasAdmin = admin;
  if (!admin && ADMIN_TABS.has(activeTab)) {
    setSettingsTab("ai");
  }
}

/** The "master key" popover behind the header's key icon. Hidden entirely
 *  unless the server has bundles configured, so most users never see it. */
function toggleBundlePopover(force) {
  const open = typeof force === "boolean" ? force : els.bundlePopover.hidden;
  els.bundlePopover.hidden = !open;
  els.bundleToggle.setAttribute("aria-expanded", String(open));
  if (open && !els.bundleLocked.hidden) els.bundleInput.focus();
}

/** The "master key" field: hidden entirely unless the server has bundles
 *  configured, so a normal single-user install never sees it. */
function paintKeyBundle(bundle) {
  const visible = !!bundle.configured;
  els.bundleToggle.hidden = !visible;
  if (!visible) return;
  const unlocked = !!bundle.unlocked;
  els.bundleToggle.classList.toggle("is-unlocked", unlocked);
  els.bundleToggle.title = unlocked ? `Key bundle: ${bundle.label}` : "Key bundle";
  els.bundleLocked.hidden = unlocked;
  els.bundleActive.hidden = !unlocked;
  els.bundleInput.value = "";
  if (unlocked) {
    els.bundleLabel.textContent = bundle.label || "Key bundle";
    const which = (bundle.providers || []).join(", ") || "none";
    const switchable = (bundle.availableProviders || []).length > 1;
    // A bundle can pin one model, allow a short list, or just exclude some;
    // say so here so the restricted model dropdown above has a visible reason.
    const lists = Object.entries(bundle.models || {}).filter(([, v]) => v && v.length);
    const denied = Object.entries(bundle.excludeModels || {}).filter(([, v]) => v && v.length);
    const limit = denied.length
      ? `, excluding ${denied.map(([p, v]) => `${p}: ${v.join(", ")}`).join("; ")}`
      : lists.length === 1 && lists[0][1].length === 1
        ? `, model fixed to ${lists[0][1][0]}`
        : lists.length
          ? `, models limited to ${lists.map(([p, v]) => `${p}: ${v.join(", ")}`).join("; ")}`
          : "";
    els.bundleNote.textContent =
      `Unlocks ${which} for this browser` + limit +
      (switchable ? ". You can switch between the providers it holds keys for." : ".");
  }
}

async function onUnlockBundle() {
  const passcode = els.bundleInput.value.trim();
  if (!passcode) return;
  els.bundleUnlock.disabled = true;
  setInline("Unlocking…", "busy");
  try {
    const s = await unlockKeyBundle(passcode);
    applyLlmState(s);
    paintPexelsUsage(s);
    els.bundleInput.value = "";
    setInline(`Unlocked — using the "${s.keyBundle.label}" keys.`, "ok");
  } catch (err) {
    setInline(String(err.message || err), "err");
  } finally {
    els.bundleUnlock.disabled = false;
  }
}

async function onLockBundle() {
  els.bundleLock.disabled = true;
  try {
    const s = await lockKeyBundle();
    applyLlmState(s);
    paintPexelsUsage(s);
    setInline("Locked — back to this machine's own keys.", "ok");
  } catch (err) {
    setInline(String(err.message || err), "err");
  } finally {
    els.bundleLock.disabled = false;
  }
}

function paintStatus(s) {
  const who = s.providerLabel || "the selected provider";
  const map = {
    bundle: `✓ Using the ${who} key from your key bundle.`,
    settings: `✓ Using the ${who} key saved here in Settings.`,
    env: `✓ Using the ${who} key from this machine's .env file.`,
    none: `⚠ No ${who} API key configured yet — generation won't work until you add one below.`,
  };
  els.status.textContent = map[s.keySource] || map.none;
  els.status.className = `ai-status ${s.keySource === "none" ? "err" : "ok"}`;
  els.status.hidden = false;
}

function setInline(msg, kind = "") {
  els.inline.hidden = !msg;
  els.inline.textContent = msg || "";
  els.inline.className = `ai-status ${kind}`;
}

/** Switching provider saves immediately — choosing a provider *is* the
 *  action, unlike the model/key fields, which are edits a Save commits.
 *  Leaves any typed-but-unsaved model/key behind, since both belong to the
 *  provider being switched away from. */
async function onProviderChange() {
  els.saveBtn.disabled = true;
  setInline("Switching provider…", "busy");
  try {
    const s = await saveSettings({ provider: els.providerSelect.value });
    applyLlmState(s);
    setInline(
      `Now using ${s.providerLabel}` +
        (s.hasApiKey ? "." : " — add a key for it below."),
      s.hasApiKey ? "ok" : "",
    );
  } catch (err) {
    setInline(String(err.message || err), "err");
    applyLlmState(await refreshBadge());   // revert the select to the real state
  } finally {
    els.saveBtn.disabled = false;
  }
}

/** Persist whatever is in the key box without touching the rest of the form.
 *  Deliberately not `applyLlmState()` afterwards: that repaints the model field
 *  from what's saved on the server, which would wipe a model name the user has
 *  typed but not yet saved. A very short value is presumed to be a half-typed
 *  paste and is ignored — the Save button still accepts anything.
 *  Returns true when a key was actually stored. */
async function savePastedKey({ silent = false } = {}) {
  const key = els.keyInput.value.trim();
  if (key.length < 20) return false;
  try {
    const s = await saveSettings({ apiKey: key, provider: els.providerSelect.value });
    els.keyInput.value = "";
    els.keyInput.type = "password";
    els.toggleBtn.textContent = "👁";
    els.keyInput.placeholder = "•••••••••••••• (saved — leave blank to keep)";
    els.openBtn.classList.toggle("needs-key", !s.hasApiKey);
    paintStatus(s);
    if (!silent) setInline("API key saved on this machine ✓", "ok");
    return true;
  } catch (err) {
    if (!silent) setInline(String(err.message || err), "err");
    return false;
  }
}

async function onTest() {
  // An empty field tests the key already saved for this provider — the server
  // falls back to it, so "does the key I stored earlier still work?" needs no
  // re-pasting.
  const key = els.keyInput.value.trim();
  setInline(key ? "Testing…" : "Testing the saved key…", "busy");
  els.testBtn.disabled = true;
  try {
    const res = await testApiKey(key, els.providerSelect.value, els.modelInput.value.trim());
    if (res.ok) {
      // Testing a key that works should also keep it — otherwise Test is a dead
      // end that silently throws away the paste.
      const saved = await savePastedKey({ silent: true });
      setInline((res.message || "Key works ✓") + (saved ? " — saved on this machine" : ""),
                "ok");
    } else {
      setInline(res.error || "Key test failed.", "err");
    }
  } catch (err) {
    setInline(String(err.message || err), "err");
  } finally {
    els.testBtn.disabled = false;
  }
}

async function onSave() {
  const key = els.keyInput.value.trim();
  const author = els.authorInput.value.trim();
  const blurbTemplate = els.blurbInput.value.trim();
  const pexelsKey = els.pexelsInput.value.trim();
  els.saveBtn.disabled = true;
  try {
    // author/blurb are never secret — always round-tripped. Provider and
    // model are ordinary choices, so they are always sent too.
    const payload = {
      author, blurbTemplate,
      provider: els.providerSelect.value,
      model: els.modelInput.value.trim(),
    };
    if (key) payload.apiKey = key;         // key input left blank means "leave the key alone"
    if (pexelsKey) payload.pexelsApiKey = pexelsKey;
    const s = await saveSettings(payload);
    if (store.getBook()) {
      const title = els.titleInput.value.trim();
      if (title && title !== store.getBook().title) store.setBookTitle(title);
    }
    els.pexelsInput.value = "";
    applyLlmState(s);
    paintPexelsUsage(s);
    setInline("Saved ✓", "ok");
  } catch (err) {
    setInline(String(err.message || err), "err");
  } finally {
    els.saveBtn.disabled = false;
  }
}

async function onRemove() {
  els.removeBtn.disabled = true;
  try {
    // Scoped to the provider on screen — removing DeepSeek's key must not
    // touch a Gemini key saved earlier.
    const s = await saveSettings({ apiKey: "", provider: els.providerSelect.value });
    applyLlmState(s);
    setInline(
      `Removed — ${s.providerLabel} now falls back to .env, if this machine has one.`,
      "ok",
    );
  } catch (err) {
    setInline(String(err.message || err), "err");
  } finally {
    els.removeBtn.disabled = false;
  }
}
