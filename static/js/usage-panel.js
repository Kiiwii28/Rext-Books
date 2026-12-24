// Settings → Usage tab (admins only).
//
// Shows the LLM token totals recorded from the usage blocks the providers
// already return with their normal streaming responses (see llm.py and
// config.record_llm_usage). Nothing here contacts DeepSeek or Gemini — the
// panel only reads the server's local settings file.

import { getAdminUsage, resetAdminUsage } from "./api.js";

let els = {};
let loaded = false;
let report = null;
let loading = null;

export function mountUsagePanel(refs) {
  els = refs;
  els.resetBtn.addEventListener("click", reset);
}

/** Called the first time the Usage tab is opened. Safe to call repeatedly:
 *  a successful load happens once per page, later opens just repaint. */
export function ensureUsageLoaded() {
  if (loaded) return;
  if (!loading) {
    loading = load().finally(() => { loading = null; });
  }
  return loading;
}

/** Forget everything loaded — called when admin access is lost, so the
 *  panel's data doesn't linger on screen for a non-admin session. */
export function resetUsagePanel() {
  loaded = false;
  report = null;
  if (!els.providers) return;
  els.providers.innerHTML = "";
  els.summary.textContent = "";
  els.status.textContent = "";
  els.resetBtn.disabled = true;
}

async function load() {
  setStatus("Loading usage…");
  try {
    report = await getAdminUsage();
    loaded = true;
    render();
    setStatus("");
  } catch (err) {
    setStatus(String(err.message || err), true);
  }
}

async function reset() {
  if (!confirm("Reset your recorded token counters?\n\n" +
               "This only clears the numbers shown in this panel — it does not " +
               "change anything at DeepSeek or Google.")) return;
  els.resetBtn.disabled = true;
  try {
    report = await resetAdminUsage();
    render();
    setStatus("Usage counters reset.", false, true);
  } catch (err) {
    setStatus(String(err.message || err), true);
  } finally {
    els.resetBtn.disabled = false;
  }
}

function setStatus(msg, isErr = false, isOk = false) {
  els.status.textContent = msg || "";
  els.status.style.color = isErr ? "var(--err)" : isOk ? "var(--ok)" : "";
}

function n(value) {
  return Number(value || 0).toLocaleString();
}

function when(ts) {
  if (!ts) return "—";
  try { return new Date(ts * 1000).toLocaleString(); } catch { return "—"; }
}

function render() {
  const providers = (report && report.providers) || [];
  els.providers.innerHTML = "";

  const totalCalls = providers.reduce((a, p) => a + Number(p.calls || 0), 0);
  els.summary.textContent = totalCalls
    ? `Recorded ${n(totalCalls)} model call${totalCalls === 1 ? "" : "s"} on this machine` +
      (report && report.since ? ` since ${when(report.since)}.` : ".")
    : "No token usage recorded on this machine yet.";

  for (const p of providers) {
    const card = document.createElement("section");
    card.className = "usage-card";

    const head = document.createElement("div");
    head.className = "usage-card-head";
    const title = document.createElement("span");
    title.className = "usage-card-title";
    title.textContent = p.label || p.id;
    const total = document.createElement("span");
    total.className = "usage-total";
    total.textContent = n(p.total_tokens);
    total.title = `${n(p.total_tokens)} total tokens`;
    head.append(title, total);
    card.appendChild(head);

    const sub = document.createElement("div");
    sub.className = "usage-card-sub";
    sub.textContent = p.calls
      ? `${n(p.calls)} call${Number(p.calls) === 1 ? "" : "s"} · last used ${when(p.lastAt)}`
      : "No usage reported yet";
    card.appendChild(sub);

    if (p.calls) {
      const stats = document.createElement("div");
      stats.className = "usage-stats";
      const cells = [
        ["Prompt", p.prompt_tokens],
        ["Completion", p.completion_tokens],
        ["Cached prompt", p.cached_tokens],
        ["Reasoning", p.reasoning_tokens],
        ["Today", (p.today && p.today.total_tokens) || 0],
      ];
      for (const [label, value] of cells) {
        const cell = document.createElement("div");
        cell.className = "usage-stat";
        const b = document.createElement("b");
        b.textContent = n(value);
        const span = document.createElement("span");
        span.textContent = label;
        cell.append(b, span);
        stats.appendChild(cell);
      }
      card.appendChild(stats);

      if ((p.models || []).length) {
        const modelWrap = document.createElement("div");
        modelWrap.className = "usage-models-wrap";
        const table = document.createElement("table");
        table.className = "usage-models";
        table.innerHTML =
          "<thead><tr><th>Model</th><th>Calls</th><th>Prompt</th>" +
          "<th>Completion</th><th>Total</th></tr></thead>";
        const tbody = document.createElement("tbody");
        for (const m of p.models) {
          const tr = document.createElement("tr");
          for (const value of [m.model, n(m.calls), n(m.prompt_tokens),
                               n(m.completion_tokens), n(m.total_tokens)]) {
            const td = document.createElement("td");
            td.textContent = value;
            tr.appendChild(td);
          }
          tbody.appendChild(tr);
        }
        table.appendChild(tbody);
        modelWrap.appendChild(table);
        card.appendChild(modelWrap);
      }
    }
    els.providers.appendChild(card);
  }

  els.resetBtn.disabled = !totalCalls;
}
