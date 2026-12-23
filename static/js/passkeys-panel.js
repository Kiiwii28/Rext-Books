// Settings → Passkeys tab (admins only).
//
// A form for the key bundles ("passkeys") the server is configured with:
// pick one from the dropdown, change its label/passcode, its provider keys,
// which models it may use (a checkbox tree per provider), whether it is an
// admin, then press "Generate key string" to get the one-line JSON for
// REXTBOOKS_KEY_BUNDLES (or key_bundles.json). Nothing here writes anything
// on the server — the server's copy is the env var / file the admin pastes
// the generated string into. The admin-only endpoint that seeds this form
// returns the keys themselves, which is why the tab only exists for an
// unlocked admin bundle.

import { getAdminBundles } from "./api.js";

let els = {};
let loaded = false;
let data = { bundles: [], providers: [] };
let index = 0;

export function mountPasskeysPanel(refs) {
  els = refs;

  els.select.addEventListener("change", () => {
    commitForm();
    index = Number(els.select.value) || 0;
    showBundle();
  });
  els.newBtn.addEventListener("click", newPasskey);
  els.deleteBtn.addEventListener("click", deletePasskey);
  els.generate.addEventListener("click", generate);
  els.copy.addEventListener("click", copyOutput);
  els.show.addEventListener("change", () => {
    const type = els.show.checked ? "text" : "password";
    for (const el of [els.gemini, els.deepseek, els.pexels]) el.type = type;
  });
  els.models.addEventListener("change", onModelsChange);
  els.out.addEventListener("focus", () => els.out.select());
}

/** Called when the Passkeys tab is first opened — the list is only fetched on
 *  demand (and only an admin session is allowed to fetch it at all). */
export async function ensurePasskeysLoaded() {
  if (loaded) return;
  try {
    const res = await getAdminBundles();
    data = { bundles: res.bundles || [], providers: res.providers || [] };
    loaded = true;
    index = Math.max(0, Math.min(index, data.bundles.length - 1));
    paintProviders();
    paintSelect();
    showBundle();
  } catch (err) {
    setStatus(String(err.message || err), "err");
  }
}

/** Forget the loaded keys — called when an admin bundle is locked, so the
 *  secrets don't linger in the page for a non-admin session. */
export function resetPasskeys() {
  loaded = false;
  data = { bundles: [], providers: [] };
  index = 0;
  if (!els.select) return;
  els.select.innerHTML = "";
  els.models.innerHTML = "";
  for (const el of [els.label, els.code, els.gemini, els.deepseek, els.pexels, els.out]) {
    if (el) el.value = "";
  }
  els.admin.checked = false;
  els.show.checked = false;
  for (const el of [els.gemini, els.deepseek, els.pexels]) el.type = "password";
  els.out.hidden = true;
  els.copy.hidden = true;
  els.warnings.hidden = true;
  els.warnings.innerHTML = "";
  els.status.textContent = "";
}

// ---- painting ------------------------------------------------------------

function paintProviders() {
  els.provider.innerHTML = "";
  for (const p of data.providers) {
    const opt = document.createElement("option");
    opt.value = p.id;
    opt.textContent = p.label;
    els.provider.appendChild(opt);
  }
}

function paintSelect() {
  els.select.innerHTML = "";
  data.bundles.forEach((b, i) => {
    const opt = document.createElement("option");
    opt.value = String(i);
    const name = b.label || b.passcode || "Untitled";
    opt.textContent = `${name}  ·  ${b.passcode || "no passcode"}${b.admin ? "  ·  admin" : ""}`;
    els.select.appendChild(opt);
  });
  if (!data.bundles.length) {
    const opt = document.createElement("option");
    opt.value = "";
    opt.textContent = "No passkeys yet";
    els.select.appendChild(opt);
  }
  els.select.value = data.bundles.length ? String(index) : "";
  els.deleteBtn.disabled = !data.bundles.length;
}

function showBundle() {
  const b = data.bundles[index];
  els.out.hidden = true;
  els.copy.hidden = true;
  els.warnings.hidden = true;
  els.warnings.innerHTML = "";
  setStatus("");
  if (!b) {
    for (const el of [els.label, els.code, els.gemini, els.deepseek, els.pexels]) el.value = "";
    els.admin.checked = false;
    els.models.innerHTML = "";
    return;
  }
  els.label.value = b.label || "";
  els.code.value = b.passcode || "";
  els.provider.value = b.provider || (data.providers[0] ? data.providers[0].id : "");
  els.admin.checked = !!b.admin;
  els.gemini.value = (b.keys && b.keys.gemini) || "";
  els.deepseek.value = (b.keys && b.keys.deepseek) || "";
  els.pexels.value = (b.keys && b.keys.pexels) || "";
  paintModels(b);
}

/** Copy what's in the form back into the working bundle (called before
 *  switching bundles, generating, etc.). */
function commitForm() {
  const b = data.bundles[index];
  if (!b) return;
  b.label = els.label.value.trim();
  b.passcode = els.code.value.trim();
  b.provider = els.provider.value;
  b.admin = els.admin.checked;
  b.keys = {
    gemini: els.gemini.value.trim(),
    deepseek: els.deepseek.value.trim(),
    pexels: els.pexels.value.trim(),
  };
  b.enabledModels = readModelsFromTree();
}

// ---- model tree ----------------------------------------------------------

function paintModels(bundle) {
  els.models.innerHTML = "";
  for (const p of data.providers) {
    const ticked = new Set(
      (bundle.enabledModels && bundle.enabledModels[p.id]) || p.models);
    const wrap = document.createElement("div");
    wrap.className = "pm-provider";
    wrap.dataset.provider = p.id;

    const parent = document.createElement("label");
    parent.className = "pm-parent";
    const parentBox = document.createElement("input");
    parentBox.type = "checkbox";
    parentBox.className = "pm-parent-box";
    parentBox.setAttribute("aria-label", `All ${p.label} models`);
    const name = document.createElement("span");
    name.textContent = p.label;
    const state = document.createElement("span");
    state.className = "pm-state";
    parent.append(parentBox, name, state);
    wrap.appendChild(parent);

    const kids = document.createElement("div");
    kids.className = "pm-children";
    for (const m of p.models) {
      const row = document.createElement("label");
      row.className = "pm-child";
      const box = document.createElement("input");
      box.type = "checkbox";
      box.className = "pm-box";
      box.value = m;
      box.checked = ticked.has(m);
      const code = document.createElement("code");
      code.textContent = m;
      row.append(box, code);
      kids.appendChild(row);
    }
    wrap.appendChild(kids);
    els.models.appendChild(wrap);
    syncProvider(wrap);
  }
}

function onModelsChange(e) {
  const wrap = e.target.closest(".pm-provider");
  if (!wrap) return;
  if (e.target.classList.contains("pm-parent-box")) {
    const on = e.target.checked;
    wrap.querySelectorAll(".pm-box").forEach((box) => { box.checked = on; });
  }
  syncProvider(wrap);
}

/** Tie the provider's parent box and its summary text to its children. */
function syncProvider(wrap) {
  const boxes = [...wrap.querySelectorAll(".pm-box")];
  const checked = boxes.filter((b) => b.checked).length;
  const parent = wrap.querySelector(".pm-parent-box");
  const state = wrap.querySelector(".pm-state");
  parent.checked = boxes.length > 0 && checked === boxes.length;
  parent.indeterminate = checked > 0 && checked < boxes.length;
  state.textContent = (checked === 0 || checked === boxes.length)
    ? "all models allowed"
    : `${checked} of ${boxes.length} models allowed`;
}

function readModelsFromTree() {
  const out = {};
  for (const wrap of els.models.querySelectorAll(".pm-provider")) {
    out[wrap.dataset.provider] = [...wrap.querySelectorAll(".pm-box")]
      .filter((b) => b.checked)
      .map((b) => b.value);
  }
  return out;
}

// ---- add / delete --------------------------------------------------------

function randomHex(bytes) {
  const buf = new Uint8Array(bytes);
  crypto.getRandomValues(buf);
  return [...buf].map((b) => b.toString(16).padStart(2, "0")).join("");
}

function newPasskey() {
  commitForm();
  const bundle = {
    passcode: "rk-" + randomHex(8),
    label: "New passkey",
    provider: (data.providers[0] && data.providers[0].id) || "gemini",
    keys: { gemini: "", deepseek: "", pexels: "" },
    enabledModels: {},
    admin: false,
  };
  // Nothing ticked means "all models allowed", so an empty map works as the
  // starting point for a brand-new passkey.
  data.bundles.push(bundle);
  index = data.bundles.length - 1;
  paintSelect();
  showBundle();
}

function deletePasskey() {
  const b = data.bundles[index];
  if (!b) return;
  const name = b.label || b.passcode;
  if (!confirm(`Remove the "${name}" passkey from this working copy?\n\n` +
               "Nothing changes on the server until you paste the newly generated " +
               "string into REXTBOOKS_KEY_BUNDLES.")) return;
  data.bundles.splice(index, 1);
  index = Math.max(0, Math.min(index, data.bundles.length - 1));
  paintSelect();
  showBundle();
}

// ---- generate the env string ---------------------------------------------

function buildEnvObject() {
  const warnings = [];
  const obj = {};
  const seen = new Set();
  const providerLabels = Object.fromEntries(data.providers.map((p) => [p.id, p.label]));

  for (const b of data.bundles) {
    const passcode = (b.passcode || "").trim();
    const label = (b.label || "").trim() || "Key bundle";
    const name = label || passcode || "passkey";
    if (passcode.length < 8) {
      warnings.push(`"${name}": the passcode is shorter than 8 characters — the server ignores that bundle.`);
    }
    if (passcode && seen.has(passcode)) {
      warnings.push(`"${name}": this passcode is used by more than one passkey — only the last one counts.`);
    }
    seen.add(passcode);

    const keys = {};
    for (const k of ["gemini", "deepseek", "pexels"]) {
      const v = (b.keys && b.keys[k] ? String(b.keys[k]) : "").trim();
      if (v) keys[k] = v;
    }
    if (!keys.gemini && !keys.deepseek) {
      warnings.push(`"${name}": no Gemini or DeepSeek key — the server ignores a bundle with no model key.`);
    }
    if (b.provider && !keys[b.provider]) {
      warnings.push(`"${name}": default provider "${providerLabels[b.provider] || b.provider}" ` +
                    "has no key — it will fall back to whichever provider does.");
    }

    const entry = { label };
    if (b.provider) entry.provider = b.provider;
    entry.keys = keys;

    const models = {};
    for (const p of data.providers) {
      const ticked = (b.enabledModels && b.enabledModels[p.id]) || [];
      const total = p.models.length;
      if (ticked.length > 0 && ticked.length < total) models[p.id] = [...ticked];
    }
    if (Object.keys(models).length) entry.models = models;
    if (b.admin) entry.admin = true;
    if (passcode) obj[passcode] = entry;
  }

  if (data.bundles.length && !data.bundles.some((b) => b.admin)) {
    warnings.push("No passkey is marked Admin — once this string is live nobody can reach " +
                  "the Prompts or Passkeys tabs. Tick Admin on your own passkey.");
  }
  return { obj, warnings };
}

function generate() {
  commitForm();
  const { obj, warnings } = buildEnvObject();
  const text = JSON.stringify(obj);
  els.out.value = text;
  els.out.hidden = false;
  els.copy.hidden = false;
  const n = Object.keys(obj).length;
  els.status.textContent = `Generated for ${n} passkey${n === 1 ? "" : "s"}.`;
  els.warnings.hidden = !warnings.length;
  els.warnings.innerHTML = "";
  if (warnings.length) {
    const ul = document.createElement("ul");
    for (const w of warnings) {
      const li = document.createElement("li");
      li.textContent = w;
      ul.appendChild(li);
    }
    els.warnings.appendChild(ul);
  }
}

async function copyOutput() {
  const text = els.out.value;
  if (!text) return;
  try {
    await navigator.clipboard.writeText(text);
    flash("Copied ✓");
  } catch {
    els.out.focus();
    els.out.select();
    let ok = false;
    try { ok = document.execCommand("copy"); } catch { ok = false; }
    flash(ok ? "Copied ✓" : "Couldn't copy automatically — the text is selected, press Ctrl+C.");
  }
}

let flashTimer = null;
function flash(msg) {
  els.status.textContent = msg;
  clearTimeout(flashTimer);
  flashTimer = setTimeout(() => { els.status.textContent = ""; }, 2500);
}

function setStatus(msg, kind = "") {
  els.status.textContent = msg || "";
  els.status.style.color = kind === "err" ? "var(--err)" : "";
}
