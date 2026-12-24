"""Server-rendered "structured blocks" from fenced code blocks.

The model writes one of four small, line-based formats inside a fenced code
block; this module turns a well-formed one into styled HTML and leaves a
malformed one exactly as it was (an ordinary code block) rather than guessing:

    ```stats     — value / label / note cards (2–4 per block)
    ```compare   — a titled two-column comparison (left/right bullet lists)
    ```steps     — a numbered procedure, each step "Title: description"
    ```timeline  — a dated sequence, each entry "Period: description"

No JavaScript is involved, so the same HTML works in the live preview, the
PDF (headless Chrome prints it), and EPUB (plain XHTML + CSS).
"""

from __future__ import annotations

import html as _html
import re

_BLOCK = re.compile(
    r'<pre><code class="language-(stats|compare|steps|timeline)">(.*?)</code></pre>',
    re.DOTALL,
)
_KEYVAL = re.compile(r"^\s*([A-Za-z][A-Za-z _-]{0,24})\s*:\s*(.*)$")
_BULLET = re.compile(r"^\s*(?:\d+[.)]|[-*•])\s+(.*)$")


def _esc(s: str) -> str:
    return _html.escape(str(s or ""), quote=False)


def _title_html(title: str) -> str:
    return f'<div class="structured-title">{_esc(title)}</div>' if title else ""


# --------------------------------------------------------------------------- #
#  stats                                                                       #
# --------------------------------------------------------------------------- #

_STAT_ALIASES = {
    "metric": "label", "label": "label", "title": "label", "name": "label",
    "detail": "note", "description": "note", "desc": "note", "note": "note",
    "sub": "note", "context": "note",
}


def _render_stats(body: str) -> str | None:
    records: list[dict] = []
    cur: dict = {}
    for raw in body.splitlines():
        line = raw.strip()
        if not line:
            if cur:
                records.append(cur)
                cur = {}
            continue
        m = _KEYVAL.match(line)
        if not m:
            return None
        key = re.sub(r"[\s-]+", "_", m.group(1).strip().lower())
        val = m.group(2).strip()
        if key == "value":
            field = "value"
        else:
            field = _STAT_ALIASES.get(key)
            if field is None:
                return None
        if field in cur:
            records.append(cur)
            cur = {}
        cur[field] = val
    if cur:
        records.append(cur)

    cards = []
    for rec in records:
        if not rec.get("value") and not rec.get("label"):
            continue
        value = _esc(rec.get("value", ""))
        label = _esc(rec.get("label", ""))
        note = rec.get("note", "")
        cards.append(
            '<div class="stat-card">'
            f'<div class="stat-value">{value}</div>'
            f'<div class="stat-label">{label}</div>'
            + (f'<div class="stat-note">{_esc(note)}</div>' if note else "")
            + "</div>"
        )
    if not cards:
        return None
    return (
        '<figure class="structured-figure structured-stats" data-block="stats">'
        f'<div class="stats-grid">{"".join(cards[:8])}</div>'
        "</figure>"
    )


# --------------------------------------------------------------------------- #
#  compare                                                                     #
# --------------------------------------------------------------------------- #

def _render_compare(body: str) -> str | None:
    title = ""
    labels = {"left": "", "right": ""}
    items: dict[str, list[str]] = {"left": [], "right": []}
    side: str | None = None
    for raw in body.splitlines():
        line = raw.strip()
        if not line:
            continue
        bm = _BULLET.match(line)
        if bm and side:
            items[side].append(bm.group(1).strip())
            continue
        km = _KEYVAL.match(line)
        if km:
            key = re.sub(r"[\s-]+", "_", km.group(1).strip().lower())
            val = km.group(2).strip()
            if key == "title":
                title = val
                continue
            if key in ("left", "left_title", "option_a", "a"):
                side = "left"
                labels["left"] = val
                continue
            if key in ("right", "right_title", "option_b", "b"):
                side = "right"
                labels["right"] = val
                continue
            if key in ("left_items", "right_items"):
                which = "left" if key.startswith("left") else "right"
                items[which].extend(p.strip() for p in val.split("|") if p.strip())
                continue
        return None

    if not items["left"] or not items["right"]:
        return None
    cols = []
    for which in ("left", "right"):
        label = _esc(labels[which] or ("Option A" if which == "left" else "Option B"))
        lis = "".join(f"<li>{_esc(x)}</li>" for x in items[which])
        cols.append(
            f'<div class="compare-col compare-{which}">'
            f'<div class="compare-head">{label}</div>'
            f"<ul>{lis}</ul></div>"
        )
    return (
        '<figure class="structured-figure structured-compare" data-block="compare">'
        + _title_html(title)
        + f'<div class="compare-grid">{"".join(cols)}</div>'
        "</figure>"
    )


# --------------------------------------------------------------------------- #
#  steps / timeline                                                            #
# --------------------------------------------------------------------------- #

def _split_title_desc(text: str) -> tuple[str, str]:
    for sep in (":", " — ", " – ", " - "):
        if sep in text:
            head, tail = text.split(sep, 1)
            if head.strip():
                return head.strip(), tail.strip()
    return text.strip(), ""


def _render_steps(body: str) -> str | None:
    title = ""
    steps: list[tuple[str, str]] = []
    for raw in body.splitlines():
        line = raw.strip()
        if not line:
            continue
        km = _KEYVAL.match(line)
        if km and re.sub(r"[\s-]+", "_", km.group(1).strip().lower()) == "title" and not steps:
            title = km.group(2).strip()
            continue
        bm = _BULLET.match(line)
        text = bm.group(1).strip() if bm else None
        if text is None:
            return None
        head, desc = _split_title_desc(text)
        steps.append((head, desc))
    if not steps:
        return None
    lis = []
    for i, (head, desc) in enumerate(steps, start=1):
        lis.append(
            '<li class="step-item">'
            f'<span class="step-num">{i}</span>'
            '<div class="step-body">'
            f'<b class="step-title">{_esc(head)}</b>'
            + (f'<span class="step-desc">{_esc(desc)}</span>' if desc else "")
            + "</div></li>"
        )
    return (
        '<figure class="structured-figure structured-steps" data-block="steps">'
        + _title_html(title)
        + f'<ol class="steps-list">{"".join(lis)}</ol>'
        "</figure>"
    )


def _render_timeline(body: str) -> str | None:
    title = ""
    entries: list[tuple[str, str]] = []
    for raw in body.splitlines():
        line = raw.strip()
        if not line:
            continue
        km = _KEYVAL.match(line)
        if km and re.sub(r"[\s-]+", "_", km.group(1).strip().lower()) == "title" and not entries:
            title = km.group(2).strip()
            continue
        bm = _BULLET.match(line)
        text = bm.group(1).strip() if bm else line
        period, desc = _split_title_desc(text)
        if not period:
            return None
        entries.append((period, desc))
    if not entries:
        return None
    lis = "".join(
        '<li class="timeline-item">'
        f'<span class="timeline-period">{_esc(period)}</span>'
        + (f'<span class="timeline-desc">{_esc(desc)}</span>' if desc else "")
        + "</li>"
        for period, desc in entries
    )
    return (
        '<figure class="structured-figure structured-timeline" data-block="timeline">'
        + _title_html(title)
        + f'<ol class="timeline-list">{lis}</ol>'
        "</figure>"
    )


_RENDERERS = {
    "stats": _render_stats,
    "compare": _render_compare,
    "steps": _render_steps,
    "timeline": _render_timeline,
}


def replace_blocks(html: str) -> str:
    """Replace well-formed structured code fences with their rendered HTML;
    malformed ones stay as ordinary code blocks (never an error page)."""
    if not html or "language-" not in html:
        return html

    def repl(m: re.Match) -> str:
        kind = m.group(1)
        body = _html.unescape(m.group(2))
        try:
            rendered = _RENDERERS[kind](body)
        except Exception:
            rendered = None
        return rendered or m.group(0)

    return _BLOCK.sub(repl, html)


# --------------------------------------------------------------------------- #
#  CSS for exports / EPUB                                                      #
# --------------------------------------------------------------------------- #

def _rgb(hex_color: str) -> tuple[int, int, int]:
    h = (hex_color or "#000000").lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    try:
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except (ValueError, IndexError):
        return 0x80, 0x80, 0x80


def _rgba(hex_color: str, alpha: float) -> str:
    r, g, b = _rgb(hex_color)
    return f"rgba({r},{g},{b},{alpha})"


def _mix(fg: str, bg: str, alpha: float) -> str:
    """Opaque blend of fg over bg (alpha = weight of fg), for print/EPUB."""
    fr, fg_, fb = _rgb(fg)
    br, bg_, bb = _rgb(bg)
    return "#{:02x}{:02x}{:02x}".format(
        max(0, min(255, round(alpha * fr + (1 - alpha) * br))),
        max(0, min(255, round(alpha * fg_ + (1 - alpha) * bg_))),
        max(0, min(255, round(alpha * fb + (1 - alpha) * bb))),
    )


def export_css(p: dict[str, str] | None = None) -> str:
    """CSS for structured blocks in the PDF/Pages and EPUB documents."""
    palette = p or {
        "bg": "#FFFFFF", "text": "#1F2430", "heading": "#111418",
        "accent": "#3355DD", "muted": "#6B7280",
    }
    bg = palette.get("bg", "#FFFFFF")
    text = palette.get("text", "#1F2430")
    accent = palette.get("accent", "#3355DD")
    muted = palette.get("muted", "#6B7280")
    # Mirrors style.css: an outer tinted card around the whole block, a muted
    # uppercase label, no heavy borders — the look the live preview uses.
    title_ink = _mix(muted, text, 0.38)
    return f"""
.structured-figure {{ margin: 1.4em auto; padding: 10.5pt; border-radius: 7pt;
  font-family: 'Helvetica Neue', Arial, sans-serif;
  background: {_mix(accent, bg, 0.05)}; border: .75pt solid {_rgba(accent, 0.16)};
  break-inside: avoid; page-break-inside: avoid; }}
.structured-title {{ font-family: 'Helvetica Neue', Arial, sans-serif; font-size: 8.5pt;
  font-weight: 700; letter-spacing: .05em; text-transform: uppercase;
  color: {title_ink}; margin: 0 0 7.5pt; }}

/* stats cards */
.stats-grid {{ display: block; }}
.stats-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(105pt, 1fr)); gap: 7.5pt; }}
.stat-card {{ padding: 9pt 10pt; border: .75pt solid {_rgba(accent, 0.28)};
  border-left: 2.25pt solid {accent}; border-radius: 6.5pt;
  background: {_rgba(accent, 0.08)}; margin: 0 0 6pt;
  break-inside: avoid; page-break-inside: avoid; }}
.stat-value {{ font-family: 'Helvetica Neue', Arial, sans-serif; font-size: 17pt;
  font-weight: 800; line-height: 1.1; color: {accent}; font-variant-numeric: tabular-nums; }}
.stat-label {{ font-size: 9.5pt; font-weight: 700; color: {text}; margin-top: 3pt; }}
.stat-note {{ font-size: 8.5pt; color: {muted}; margin-top: 2pt; line-height: 1.4; }}

/* two-column comparison */
.compare-grid {{ display: block; }}
.compare-grid {{ display: flex; flex-wrap: wrap; gap: 7.5pt; }}
.compare-col {{ flex: 1 1 150pt; padding: 8pt 9pt; border: .75pt solid {_rgba(accent, 0.28)};
  border-radius: 6.5pt; background: {_rgba(accent, 0.07)}; margin: 0 0 6pt; }}
.compare-right {{ border-color: {_rgba(muted, 0.45)}; background: {_rgba(muted, 0.10)}; }}
.compare-head {{ font-family: 'Helvetica Neue', Arial, sans-serif; font-size: 9.5pt;
  font-weight: 700; color: {accent}; margin-bottom: 4pt; }}
.compare-right .compare-head {{ color: {title_ink}; }}
.compare-col ul {{ margin: 0; padding-left: 1.2em; }}
.compare-col li {{ font-size: 9pt; margin: 2pt 0; }}

/* numbered steps */
.steps-list {{ list-style: none; padding-left: 0; margin: 0; }}
.step-item {{ display: flex; gap: 7.5pt; align-items: flex-start; padding: 6pt 0;
  border-bottom: .75pt dashed {_rgba(accent, 0.18)}; margin: 0; }}
.step-item:last-child {{ border-bottom: 0; padding-bottom: 0; }}
.step-num {{ flex: none; width: 18pt; height: 18pt; line-height: 18pt;
  text-align: center; border-radius: 50%; background: {accent}; color: #fff;
  font-family: 'Helvetica Neue', Arial, sans-serif; font-size: 8.5pt; font-weight: 800; }}
.step-body {{ flex: 1; }}
.step-title {{ display: block; font-size: 9.5pt; color: {text}; }}
.step-desc {{ display: block; font-size: 9pt; color: {muted}; margin-top: 1.5pt; line-height: 1.45; }}

/* dated timeline */
.timeline-list {{ list-style: none; padding-left: 14pt; margin: 0;
  border-left: 1.5pt solid {_rgba(accent, 0.40)}; }}
.timeline-item {{ position: relative; padding: 2pt 0 9pt; }}
.timeline-item:last-child {{ padding-bottom: 0; }}
.timeline-item::before {{ content: ""; position: absolute; left: -18pt; top: 4pt;
  width: 7pt; height: 7pt; border-radius: 50%; background: {accent};
  box-shadow: 0 0 0 2.5pt {_rgba(accent, 0.22)}; }}
.timeline-period {{ display: block; font-family: 'Helvetica Neue', Arial, sans-serif;
  font-size: 8.5pt; font-weight: 800; color: {accent}; letter-spacing: .02em; }}
.timeline-desc {{ display: block; font-size: 9.75pt; color: {text}; margin-top: 1pt; line-height: 1.45; }}
"""
