// Click-to-zoom lightbox for rendered diagrams/charts in the live preview.
// One delegated listener on document, so it keeps working across the tree's
// full re-renders with nothing to rebind. Exports are unaffected.

let overlay = null;

function onKey(e) {
  if (e.key === "Escape") close();
}

function close() {
  if (!overlay) return;
  overlay.remove();
  overlay = null;
  document.removeEventListener("keydown", onKey);
}

function open(fig) {
  close();
  overlay = document.createElement("div");
  overlay.className = "figure-lightbox";
  overlay.setAttribute("role", "dialog");
  overlay.setAttribute("aria-modal", "true");
  overlay.setAttribute("aria-label", "Enlarged figure");

  const panel = document.createElement("div");
  panel.className = "figure-lightbox-panel";

  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "figure-lightbox-close";
  btn.setAttribute("aria-label", "Close");
  btn.textContent = "✕";

  const body = document.createElement("div");
  body.className = "markdown-body figure-lightbox-body";
  const clone = fig.cloneNode(true);
  // The clone is only for looking at; remove ids that could clash.
  clone.querySelectorAll("[id]").forEach((el) => el.removeAttribute("id"));
  body.appendChild(clone);

  panel.append(btn, body);
  overlay.appendChild(panel);
  overlay.addEventListener("click", (e) => { if (e.target === overlay) close(); });
  btn.addEventListener("click", close);
  document.body.appendChild(overlay);
  document.addEventListener("keydown", onKey);
}

/** Install the delegated zoom listener (call once at startup). */
export function mountFigureZoom() {
  document.addEventListener("click", (e) => {
    if (e.target.closest(".figure-lightbox")) return;
    if (e.target.closest("a, button")) return;
    const fig = e.target.closest(".markdown-body .mermaid-figure, .markdown-body .vega-figure");
    if (!fig || !fig.querySelector("svg")) return;
    // Only rendered section previews, never the editor textarea or sidebar.
    if (!fig.closest(".b-section-body, .b-edit-preview")) return;
    e.preventDefault();
    open(fig);
  });
}
