// Render <pre class="mermaid"> blocks to SVG, themed to match the app.
// Mermaid is loaded lazily from a CDN the first time a diagram appears.

// Use the package's own ESM entry (relative chunk imports) rather than
// jsDelivr's `+esm` bundle: `+esm` duplicates the config module inside each
// lazily-loaded diagram chunk, so pie/quadrant/XY diagrams read a stale
// default config and ignore `themeVariables` entirely.
const MERMAID_URL = "https://cdn.jsdelivr.net/npm/mermaid@12.4.1/dist/mermaid.esm.min.mjs";

let mermaid = null;
let loading = null;
let idc = 0;
const svgCache = new Map();   // diagram source -> rendered SVG (successes only)

// Two passes can run at once in practice — the block that is streaming and the
// full tree re-render that happens when generation finishes — and Mermaid's
// renderer keeps global state, so calls are serialised through one chain.
let chain = Promise.resolve();
function enqueue(fn) {
  const run = chain.then(fn, fn);
  chain = run.then(() => {}, () => {});
  return run;
}

function hexToRgb(hex) {
  const h = String(hex || "").trim().replace("#", "");
  if (h.length === 6) {
    return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)];
  }
  if (h.length === 3) return [...h].map((c) => parseInt(c + c, 16));
  return null;
}

function mixHex(fg, bg, alpha) {
  const a = hexToRgb(fg), b = hexToRgb(bg);
  if (!a || !b) return fg;
  const m = (i) => Math.round(alpha * a[i] + (1 - alpha) * b[i]);
  return "#" + [m(0), m(1), m(2)].map((v) => v.toString(16).padStart(2, "0")).join("");
}

function luma(hex) {
  const c = hexToRgb(hex);
  if (!c) return 0.5;
  return (0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]) / 255;
}

function pickText(on, ink, bg) {
  return Math.abs(luma(ink) - luma(on)) >= Math.abs(luma(bg) - luma(on)) ? ink : bg;
}

function themeVars() {
  const s = getComputedStyle(document.documentElement);
  const g = (name, fallback) => (s.getPropertyValue(name).trim() || fallback);
  const ink = g("--ink", "#2b2a28");
  const soft = g("--ink-soft", "#6b6a66");
  const faint = g("--ink-faint", "#6f9092");
  const accent = g("--accent", "#4b3f8f");
  const accent2 = g("--accent-2", accent);
  const bg = g("--bg", "#f4f4f2");
  const ok = g("--ok", "#2a8a56");
  const err = g("--err", "#c0492f");
  const series = [...new Set([accent, err, ok, accent2, soft, faint].filter(Boolean))];
  const pastel = series.map((c) => mixHex(c, bg, 0.55));
  const cyc = (n) => Array.from({ length: n }, (_, i) => pastel[i % pastel.length] || accent);
  const pick = (on) => pickText(on, ink, bg);

  const vars = {
    accent, ink, soft,
    warn: g("--callout-attention", "#d96c00"),
    fontFamily: '"Inter", -apple-system, "Segoe UI", system-ui, sans-serif',
    fontSize: "13px",
    primaryColor: accent + "1f",
    primaryTextColor: ink,
    primaryBorderColor: accent,
    secondaryColor: accent + "12",
    tertiaryColor: "#ffffff00",
    lineColor: accent,
    textColor: ink,
    mainBkg: accent + "1f",
    nodeBorder: accent,
    clusterBkg: accent + "0d",
    clusterBorder: accent + "55",
    titleColor: ink,
    edgeLabelBackground: bg,
    labelBoxBorderColor: accent,
    actorBorder: accent,
    actorBkg: accent + "1f",
    noteBkgColor: accent + "14",
    noteBorderColor: accent + "55",
    pieOpacity: "1",
    pieStrokeColor: bg,
    pieStrokeWidth: "1px",
    pieOuterStrokeWidth: "1px",
    pieOuterStrokeColor: soft,
    pieTitleTextColor: ink,
    pieSectionTextColor: ink,
    pieLegendTextColor: ink,
    quadrantPointFill: accent,
    quadrantPointTextFill: pick(accent),
    quadrantXAxisTextFill: ink,
    quadrantYAxisTextFill: ink,
    quadrantInternalBorderStrokeFill: soft,
    quadrantExternalBorderStrokeFill: soft,
    quadrantTitleFill: ink,
  };
  // Mermaid's multi-colour diagram families (pie, timeline, quadrant, git,
  // journey, XY chart) fall back to generic defaults unless every one of
  // their theme variables is supplied. Fills are tints of the palette series
  // mixed with the page background so the single ink text colour always reads.
  cyc(12).forEach((c, i) => {
    vars[`pie${i + 1}`] = c;
    vars[`cScale${i}`] = c;
    vars[`cScaleLabel${i}`] = pick(c);
  });
  cyc(4).forEach((c, i) => {
    vars[`quadrant${i + 1}Fill`] = c;
    vars[`quadrant${i + 1}TextFill`] = pick(c);
  });
  cyc(8).forEach((c, i) => {
    vars[`git${i}`] = c;
    vars[`gitInv${i}`] = pick(c);
    vars[`gitBranchLabel${i}`] = pick(c);
  });
  vars.xyChart = {
    backgroundColor: bg,
    titleColor: ink,
    dataLabelColor: ink,
    legendTextColor: ink,
    xAxisTitleColor: soft,
    xAxisLabelColor: ink,
    xAxisTickColor: soft,
    xAxisLineColor: soft,
    yAxisTitleColor: soft,
    yAxisLabelColor: ink,
    yAxisTickColor: soft,
    yAxisLineColor: soft,
    plotColorPalette: series.join(","),
  };
  return vars;
}

/** The diagram prompt lets the model tag nodes with class accent / muted / warn.
 *  Mermaid keeps those classes on the node <g>, but its own generated styles
 *  win for the shape fill — so the styling is injected into the SVG itself
 *  (self-contained: survives the EPUB rasterizer copying the SVG into a
 *  standalone screenshot page). */
function semanticCss(v) {
  const shapes = (cls) =>
    `.node.${cls} rect, .node.${cls} polygon, .node.${cls} circle, .node.${cls} ellipse`;
  const label = (cls) =>
    `.node.${cls} .nodeLabel, .node.${cls} text`;
  return [
    `${shapes("accent")} { fill: ${v.accent}30 !important; stroke: ${v.accent} !important; }`,
    `${label("accent")} { color: ${v.ink} !important; fill: ${v.ink} !important; }`,
    `${shapes("muted")} { fill: ${v.soft}1f !important; stroke: ${v.soft} !important; }`,
    `${label("muted")} { color: ${v.ink} !important; fill: ${v.ink} !important; }`,
    `${shapes("warn")} { fill: ${v.warn}30 !important; stroke: ${v.warn} !important; }`,
    `${label("warn")} { color: ${v.ink} !important; fill: ${v.ink} !important; }`,
  ].join("\n");
}

function injectSvgCss(svg, css) {
  const i = svg.indexOf(">");
  if (i < 0) return svg;
  return svg.slice(0, i + 1) + `<style>${css}</style>` + svg.slice(i + 1);
}

async function ensureMermaid() {
  if (mermaid) return mermaid;
  if (!loading) {
    loading = import(MERMAID_URL)
      .then((m) => {
        mermaid = m.default;
        mermaid.initialize({
          startOnLoad: false,
          securityLevel: "strict",
          theme: "base",
          themeVariables: themeVars(),
          flowchart: { curve: "basis", useMaxWidth: true, rankSpacing: 34, nodeSpacing: 26, padding: 6 },
          sequence: { useMaxWidth: true },
          mindmap: { padding: 8 },
        });
        return mermaid;
      })
      .catch(() => { mermaid = null; });
  }
  await loading;
  return mermaid;
}

// keep a tall diagram from dominating a section — cap its height, scale to fit
function fitSvg(pre) {
  const s = pre.querySelector("svg");
  if (!s) return;
  s.removeAttribute("height");
  s.style.maxWidth = "100%";
  s.style.maxHeight = "72vh";
}

// Mermaid renders each diagram inside a temporary <div id="dmmd-…"> appended to
// <body>, and normally removes it again. A render that throws — or two that
// overlap — can leave that node behind, and it is a real element in normal
// flow: it stacks *below* the app's flex layout, so the page (which can't
// scroll) squeezes the outline and AI panes shorter. Visually the whole UI
// "cuts short" and keeps shrinking with every diagram rendered. Sweep them.
function sweepStrayRenderings() {
  const strays = document.body.querySelectorAll(
    ':scope > div[id^="dmmd-"], :scope > div[id^="mmd-"]');
  for (const el of strays) el.remove();
}

/** Render every not-yet-done <pre.mermaid> inside `root`. */
export async function renderMermaidIn(root) {
  const blocks = root.querySelectorAll("pre.mermaid:not([data-mmd])");
  if (!blocks.length) return;

  sweepStrayRenderings();

  const mm = await ensureMermaid();
  if (!mm) return;   // offline / blocked — leave the source visible

  for (const pre of blocks) {
    const code = pre.textContent.trim();
    if (!code) continue;
    pre.dataset.mmd = "1";

    const cached = svgCache.get(code);
    if (cached) {
      pre.innerHTML = cached;
      pre.classList.add("rendered");
      fitSvg(pre);
      continue;
    }

    // Failures are deliberately NOT cached: a render can fail for a transient
    // reason (a re-render racing the DOM move, a font not loaded yet), and a
    // cached failure made one bad moment permanent for that diagram.
    await enqueue(async () => {
      try {
        const { svg } = await mm.render(`mmd-${Date.now()}-${idc++}`, code);
        const styled = injectSvgCss(svg, semanticCss(themeVars()));
        svgCache.set(code, styled);
        pre.innerHTML = styled;
        pre.classList.add("rendered");
        pre.classList.remove("mermaid-error");
        fitSvg(pre);
      } catch (err) {
        console.warn("[mermaid] render failed", err, code.slice(0, 300));
        pre.classList.add("mermaid-error");
        delete pre.dataset.mmd;                  // allow the next pass to retry
        const tries = Number(pre.dataset.mmdTries || 0) + 1;
        pre.dataset.mmdTries = String(tries);
        if (tries <= 2) setTimeout(() => renderMermaidIn(root), 700);
        if (!pre.dataset.mmdClick) {
          // Clicking the error box retries immediately — a diagram that failed
          // once (e.g. mid-generation) should never be stuck forever.
          pre.dataset.mmdClick = "1";
          pre.title = "Click to try rendering this diagram again";
          pre.addEventListener("click", () => {
            pre.classList.remove("mermaid-error");
            delete pre.dataset.mmd;
            renderMermaidIn(root);
          });
        }
      } finally {
        sweepStrayRenderings();
      }
    });
  }
}
