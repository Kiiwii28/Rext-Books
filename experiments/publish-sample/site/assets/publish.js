/* Rextbooks — published book skin interactions.
   Static, dependency-light: book picker, collapsible outline, scroll-spy
   reading pane, themed Mermaid/Vega rendering, and figure lightbox. */
(() => {
  "use strict";

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const prefersReduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const OUTLINE_BREAKPOINT = 980;

  /* ============================================================
     Book picker (same custom combobox behaviour as the app)
     ============================================================ */
  function initBookPicker(root) {
    const btn = $(".book-picker-btn", root);
    const list = $(".book-picker-list", root);
    if (!btn || !list) return;
    let isOpen = false;

    function positionList() {
      const r = btn.getBoundingClientRect();
      list.style.left = r.left + "px";
      list.style.minWidth = Math.min(360, Math.max(r.width, 200)) + "px";
      list.style.top = (r.bottom + 6) + "px";
    }

    function openList() {
      if (isOpen) return;
      isOpen = true;
      document.body.append(list);
      list.hidden = false;
      positionList();
      window.addEventListener("resize", positionList);
      btn.setAttribute("aria-expanded", "true");
      const current = $(".book-picker-opt.active", list) || $(".book-picker-opt", list);
      current?.focus();
    }

    function close() {
      if (!isOpen) return;
      isOpen = false;
      list.hidden = true;
      window.removeEventListener("resize", positionList);
      root.append(list);
      btn.setAttribute("aria-expanded", "false");
    }

    function choose(opt) {
      if (!opt) return;
      const href = opt.dataset.href;
      close();
      btn.focus();
      if (opt.classList.contains("active")) return;
      if (href) window.location.href = href;
    }

    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      isOpen ? close() : openList();
    });
    btn.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown" || e.key === "ArrowUp" || e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        openList();
      } else if (e.key === "Escape") {
        close();
      }
    });
    list.addEventListener("click", (e) => {
      const opt = e.target.closest(".book-picker-opt");
      if (opt) choose(opt);
    });
    list.addEventListener("keydown", (e) => {
      const items = $$(".book-picker-opt", list);
      const i = items.indexOf(document.activeElement);
      if (e.key === "ArrowDown") {
        e.preventDefault();
        (items[i + 1] || items[0])?.focus();
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        (items[i - 1] || items[items.length - 1])?.focus();
      } else if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        choose(document.activeElement);
      } else if (e.key === "Escape") {
        e.preventDefault();
        close();
        btn.focus();
      } else if (e.key === "Tab") {
        close();
      }
    });
    document.addEventListener("click", (e) => {
      if (isOpen && !root.contains(e.target) && !list.contains(e.target)) close();
    });
  }
  $$("[data-book-picker]").forEach(initBookPicker);

  /* ============================================================
     Outline collapse + mobile drawer
     ============================================================ */
  const outlineRoot = $("#outline-tree");
  const outlinePane = $("#outline-pane");
  const outlineToggle = $("#outline-toggle");
  const outlineScrim = $("#outline-scrim");

  function closeMobileOutline() {
    document.body.classList.remove("outline-open");
    outlineToggle?.setAttribute("aria-expanded", "false");
  }

  function setCollapsed(block, collapsed) {
    block.classList.toggle("is-collapsed", collapsed);
    const btn = $(":scope > .block-row > .b-chevron[data-toggle]", block);
    if (btn) btn.setAttribute("aria-expanded", String(!collapsed));
    if (btn) btn.title = collapsed ? "Expand" : "Collapse";
  }

  outlineToggle?.addEventListener("click", () => {
    const open = document.body.classList.toggle("outline-open");
    outlineToggle.setAttribute("aria-expanded", String(open));
  });
  outlineScrim?.addEventListener("click", closeMobileOutline);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeMobileOutline();
  });

  $$(".b-chevron[data-toggle]", outlineRoot || document).forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      const block = btn.closest(".block");
      if (block) setCollapsed(block, !block.classList.contains("is-collapsed"));
    });
  });
  $("#btn-expand-all")?.addEventListener("click", () => {
    $$(".block", outlineRoot).forEach((b) => {
      if (b.querySelector(":scope > .block-children")) setCollapsed(b, false);
    });
  });
  $("#btn-collapse-all")?.addEventListener("click", () => {
    $$(".block", outlineRoot).forEach((b) => {
      if (b.querySelector(":scope > .block-children")) setCollapsed(b, true);
    });
  });

  /* ============================================================
     Reader: outline jump, scroll spy, crumbs, progress
     ============================================================ */
  const reader = $("#reader");
  const readerPath = $("#reader-path");
  const progressBar = $("#reader-progress-bar");
  const sectionCards = reader ? $$(".section-card", reader) : [];
  let lastActiveId = "";

  function setActive(anchorId) {
    if (!outlineRoot) return;
    $$(".block", outlineRoot).forEach((b) => b.classList.remove("is-active"));
    if (!anchorId) return;
    const link = $$(".b-title", outlineRoot).find((a) => a.getAttribute("href") === "#" + anchorId);
    const block = link?.closest(".block");
    if (block) block.classList.add("is-active");
  }

  function updateCrumb(card) {
    if (!readerPath || !card) return;
    readerPath.textContent = card.dataset.crumb || "";
  }

  function updateScrollState() {
    if (!reader) return;
    const readerTop = reader.getBoundingClientRect().top;
    let current = null;
    for (const card of sectionCards) {
      if (card.getBoundingClientRect().top - readerTop <= 150) current = card;
      else break;
    }
    if (!current && sectionCards.length) current = sectionCards[0];
    if (current) {
      if (current.id !== lastActiveId) {
        lastActiveId = current.id;
        setActive(current.id);
        updateCrumb(current);
      }
    }
    const max = reader.scrollHeight - reader.clientHeight;
    if (progressBar) {
      progressBar.style.width = (max > 0 ? Math.min(100, Math.max(0, reader.scrollTop / max * 100)) : 0) + "%";
    }
  }

  let scrollTicking = false;
  reader?.addEventListener("scroll", () => {
    if (scrollTicking) return;
    scrollTicking = true;
    requestAnimationFrame(() => {
      scrollTicking = false;
      updateScrollState();
    });
  }, { passive: true });
  window.addEventListener("resize", updateScrollState);

  function scrollToTarget(target, smooth = true) {
    if (!reader || !target) return;
    const top = target.getBoundingClientRect().top - reader.getBoundingClientRect().top + reader.scrollTop - 14;
    reader.scrollTo({
      top: Math.max(0, top),
      behavior: smooth && !prefersReduced ? "smooth" : "auto",
    });
  }

  outlineRoot?.addEventListener("click", (e) => {
    const link = e.target.closest("a.b-title");
    if (!link) return;
    const href = link.getAttribute("href") || "";
    if (!href.startsWith("#")) return;
    const target = document.getElementById(href.slice(1));
    if (!target) return;
    e.preventDefault();
    scrollToTarget(target, true);
    setActive(target.id);
    history.replaceState(null, "", "#" + target.id);
    const card = target.classList.contains("section-card")
      ? target
      : target.closest(".reader-chapter, .reader-topic")?.querySelector(".section-card");
    if (card) updateCrumb(card);
    if (window.innerWidth <= OUTLINE_BREAKPOINT) closeMobileOutline();
  });

  $("#btn-reader-top")?.addEventListener("click", () => {
    reader?.scrollTo({ top: 0, behavior: prefersReduced ? "auto" : "smooth" });
  });

  /* ============================================================
     Themed Mermaid diagrams
     ============================================================ */
  const MERMAID_URL = "https://cdn.jsdelivr.net/npm/mermaid@12.4.1/dist/mermaid.esm.min.mjs";
  let mermaidPromise = null;
  let mermaidId = 0;

  function hexToRgb(hex) {
    const h = String(hex || "").trim().replace("#", "");
    if (h.length === 6) return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)];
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
  function mermaidThemeVars() {
    const s = getComputedStyle(document.documentElement);
    const g = (name, fallback) => (s.getPropertyValue(name).trim() || fallback);
    const ink = g("--ink", "#2b2a28");
    const soft = g("--ink-soft", "#6b6a66");
    const faint = g("--ink-faint", "#6f9092");
    const accent = g("--accent", "#3b7f7a");
    const accent2 = g("--accent-2", accent);
    const accentBright = g("--accent-bright", accent);
    const bg = g("--bg", "#f4f4f2");
    const ok = g("--ok", "#2a8a56");
    const err = g("--err", "#c0492f");
    const series = [...new Set([accent, err, ok, accent2, accentBright, soft, faint].filter(Boolean))];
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
  function mermaidSemanticCss(v) {
    const shapes = (cls) => `.node.${cls} rect, .node.${cls} polygon, .node.${cls} circle, .node.${cls} ellipse`;
    const label = (cls) => `.node.${cls} .nodeLabel, .node.${cls} text`;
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
  function sweepStrayMermaidNodes() {
    $$(':scope > div[id^="dmmd-"], :scope > div[id^="mmd-"]', document.body).forEach((el) => el.remove());
  }
  function fitMermaidSvg(pre) {
    // Render at the diagram's natural viewBox width so wide flowcharts stay
    // legible (the figure scrolls sideways if needed). Only scale down when a
    // tall diagram would exceed the viewport-height cap.
    const svg = $("svg", pre);
    if (!svg) return;
    const vb = svg.viewBox && svg.viewBox.baseVal;
    let w = vb && vb.width ? vb.width : 600;
    let h = vb && vb.height ? vb.height : 300;
    const maxH = Math.max(260, Math.round(window.innerHeight * 0.72));
    if (h > maxH) w = w * (maxH / h);
    svg.removeAttribute("width");
    svg.removeAttribute("height");
    svg.style.maxWidth = "";
    svg.style.maxHeight = "";
    svg.style.width = Math.round(w) + "px";
    svg.style.height = "auto";
  }
  function ensureMermaid() {
    if (!mermaidPromise) {
      mermaidPromise = import(MERMAID_URL)
        .then((mod) => {
          const mermaid = mod.default || mod;
          mermaid.initialize({
            startOnLoad: false,
            securityLevel: "strict",
            theme: "base",
            themeVariables: mermaidThemeVars(),
            flowchart: { curve: "basis", useMaxWidth: true, rankSpacing: 34, nodeSpacing: 26, padding: 6 },
            sequence: { useMaxWidth: true },
            mindmap: { padding: 8 },
          });
          return mermaid;
        })
        .catch((err) => {
          console.warn("[published] Mermaid failed to load", err);
          mermaidPromise = null;
          return null;
        });
    }
    return mermaidPromise;
  }
  async function renderMermaid() {
    const blocks = $$("pre.mermaid:not([data-published-mmd])");
    if (!blocks.length) return;
    sweepStrayMermaidNodes();
    const mermaid = await ensureMermaid();
    if (!mermaid) return;
    for (const pre of blocks) {
      const code = pre.textContent.trim();
      if (!code) continue;
      pre.dataset.publishedMmd = "1";
      try {
        const { svg } = await mermaid.render(`rb-pub-mmd-${Date.now()}-${mermaidId++}`, code);
        pre.innerHTML = injectSvgCss(svg, mermaidSemanticCss(mermaidThemeVars()));
        pre.classList.add("rendered");
        pre.classList.remove("mermaid-error");
        fitMermaidSvg(pre);
      } catch (err) {
        console.warn("[published] Mermaid render failed", err, code.slice(0, 200));
        pre.classList.add("mermaid-error");
        delete pre.dataset.publishedMmd;
        pre.title = "Click to retry rendering this diagram";
        pre.addEventListener("click", () => {
          pre.classList.remove("mermaid-error");
          renderMermaid();
        }, { once: true });
      } finally {
        sweepStrayMermaidNodes();
      }
    }
    updateScrollState();
  }

  /* ============================================================
     Themed Vega-Lite charts (supported if a book includes one)
     ============================================================ */
  const VEGA_URL = "https://cdn.jsdelivr.net/npm/vega-embed@8/+esm";
  let vegaPromise = null;
  function vegaConfig() {
    const s = getComputedStyle(document.documentElement);
    const g = (name, fallback) => (s.getPropertyValue(name).trim() || fallback);
    const accent = g("--accent", "#3b7f7a");
    const accent2 = g("--accent-2", accent);
    const ink = g("--ink", "#2b2a28");
    const soft = g("--ink-soft", "#5c635f");
    const faint = g("--ink-faint", "#7c827c");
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
  function ensureVega() {
    if (!vegaPromise) {
      vegaPromise = import(VEGA_URL)
        .then((m) => m.default || m)
        .catch((err) => {
          console.warn("[published] Vega failed to load", err);
          vegaPromise = null;
          return null;
        });
    }
    return vegaPromise;
  }
  function normaliseVegaSvg(svg) {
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
  async function renderVega() {
    const blocks = $$("pre.vega:not([data-published-vega])");
    if (!blocks.length) return;
    const embed = await ensureVega();
    if (!embed) return;
    for (const pre of blocks) {
      const raw = pre.textContent.trim();
      if (!raw) continue;
      pre.dataset.publishedVega = "1";
      try {
        const spec = JSON.parse(raw);
        await embed(pre, spec, { actions: false, renderer: "svg", config: vegaConfig() });
        const svg = normaliseVegaSvg($("svg", pre));
        if (!svg) throw new Error("Vega produced no SVG");
        pre.innerHTML = svg.outerHTML;
        pre.classList.add("rendered");
        pre.classList.remove("vega-error");
      } catch (err) {
        console.warn("[published] Vega render failed", err);
        pre.classList.add("vega-error");
        delete pre.dataset.publishedVega;
        pre.title = "Click to retry rendering this chart";
        pre.addEventListener("click", () => {
          pre.classList.remove("vega-error");
          renderVega();
        }, { once: true });
      }
    }
    updateScrollState();
  }

  /* ============================================================
     Figure lightbox
     ============================================================ */
  let lightbox = null;
  function ensureLightbox() {
    if (lightbox) return lightbox;
    lightbox = document.createElement("div");
    lightbox.className = "figure-lightbox";
    lightbox.hidden = true;
    lightbox.innerHTML = `
      <div class="figure-lightbox-panel" role="dialog" aria-modal="true" aria-label="Figure preview">
        <button type="button" class="figure-lightbox-close" aria-label="Close figure preview">✕</button>
        <div class="figure-lightbox-body"></div>
      </div>`;
    lightbox.addEventListener("click", (e) => {
      if (e.target === lightbox || e.target.closest(".figure-lightbox-close")) closeLightbox();
    });
    document.body.append(lightbox);
    return lightbox;
  }
  function openLightbox(node) {
    const box = ensureLightbox();
    const body = $(".figure-lightbox-body", box);
    body.innerHTML = "";
    if (node.tagName === "IMG") {
      const img = document.createElement("img");
      img.src = node.currentSrc || node.src;
      img.alt = node.alt || "";
      body.append(img);
    } else {
      const svg = $("svg", node);
      if (svg) body.append(svg.cloneNode(true));
    }
    box.hidden = false;
  }
  function closeLightbox() {
    if (lightbox) lightbox.hidden = true;
  }
  reader?.addEventListener("click", (e) => {
    const img = e.target.closest(".img-figure img");
    if (img) {
      openLightbox(img);
      return;
    }
    const diagram = e.target.closest(".mermaid-figure pre.mermaid.rendered, .vega-figure pre.vega.rendered");
    if (diagram) openLightbox(diagram);
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && lightbox && !lightbox.hidden) closeLightbox();
  });

  /* ============================================================
     Boot
     ============================================================ */
  function boot() {
    if (reader) {
      updateScrollState();
      if (location.hash) {
        const target = document.getElementById(location.hash.slice(1));
        if (target) {
          requestAnimationFrame(() => {
            scrollToTarget(target, false);
            updateScrollState();
          });
        }
      }
    }
    renderMermaid();
    renderVega();
  }
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
