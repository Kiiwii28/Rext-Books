// Render <pre class="vega"> blocks (Vega-Lite JSON specs) to SVG, themed to
// match the app. Loaded lazily from a CDN the first time a chart appears —
// the same pattern mermaid-render.js uses.

const VEGA_URL = "https://cdn.jsdelivr.net/npm/vega-embed@8/+esm";

let embed = null;
let loading = null;
let idc = 0;
const svgCache = new Map();   // spec source -> rendered SVG (successes only)
let chain = Promise.resolve();

function enqueue(fn) {
  const run = chain.then(fn, fn);
  chain = run.then(() => {}, () => {});
  return run;
}

function vegaConfig() {
  const s = getComputedStyle(document.documentElement);
  const g = (name, fallback) => (s.getPropertyValue(name).trim() || fallback);
  const accent = g("--accent", "#1f817c");
  const accent2 = g("--accent-2", accent);
  const ink = g("--ink", "#2b2a28");
  const soft = g("--ink-soft", "#6b6a66");
  const faint = g("--ink-faint", "#6b6a66");
  const ok = g("--ok", "#2a8a56");
  const err = g("--err", "#c0492f");
  return {
    background: "transparent",
    title: { color: ink, fontSize: 13 },
    axis: { labelColor: soft, titleColor: faint, gridColor: "rgba(120,120,120,.22)", domainColor: faint },
    legend: { labelColor: soft, titleColor: faint },
    range: { category: [accent, err, ok, soft, accent2, faint] },
    mark: { color: accent },
  };
}

async function ensureVega() {
  if (embed) return embed;
  if (!loading) {
    loading = import(VEGA_URL)
      .then((m) => { embed = m.default || m; return embed; })
      .catch(() => { embed = null; });
  }
  await loading;
  return embed;
}

function normaliseSvg(svg) {
  if (!svg) return null;
  if (!svg.getAttribute("viewBox")) {
    const w = parseFloat(svg.getAttribute("width") || "600") || 600;
    const h = parseFloat(svg.getAttribute("height") || "300") || 300;
    svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
  }
  svg.removeAttribute("height");
  svg.style.maxWidth = "100%";
  svg.style.maxHeight = "72vh";
  svg.style.height = "auto";
  return svg;
}

/** Render every not-yet-done <pre.vega> inside `root`. */
export async function renderVegaIn(root) {
  const blocks = root.querySelectorAll("pre.vega:not([data-vega])");
  if (!blocks.length) return;

  const ve = await ensureVega();
  if (!ve) return;   // offline / blocked — leave the source visible

  for (const pre of blocks) {
    const raw = pre.textContent.trim();
    if (!raw) continue;
    pre.dataset.vega = "1";

    if (svgCache.has(raw)) {
      pre.innerHTML = svgCache.get(raw);
      pre.classList.add("rendered");
      pre.classList.remove("vega-error");
      continue;
    }

    await enqueue(async () => {
      try {
        let spec;
        try { spec = JSON.parse(raw); }
        catch { throw new Error("invalid JSON"); }
        await ve(pre, spec, { actions: false, renderer: "svg", config: vegaConfig() });
        const svg = normaliseSvg(pre.querySelector("svg"));
        if (!svg) throw new Error("vega produced no SVG");
        const html = svg.outerHTML;
        svgCache.set(raw, html);
        pre.innerHTML = html;
        pre.classList.add("rendered");
        pre.classList.remove("vega-error");
      } catch (err) {
        console.warn("[vega] render failed", err, raw.slice(0, 300));
        pre.classList.add("vega-error");
        delete pre.dataset.vega;                  // allow a later retry
        const tries = Number(pre.dataset.vegaTries || 0) + 1;
        pre.dataset.vegaTries = String(tries);
        if (tries <= 2) setTimeout(() => renderVegaIn(root), 700);
        if (!pre.dataset.vegaClick) {
          pre.dataset.vegaClick = "1";
          pre.title = "Click to try rendering this chart again";
          pre.addEventListener("click", () => {
            pre.classList.remove("vega-error");
            delete pre.dataset.vega;
            renderVegaIn(root);
          });
        }
      }
    });
  }
}
