"""Export a book to Markdown or PDF.

PDF rendering, in order of preference:
  1. a headless Chrome/Edge/Chromium browser (``pdfgen``) — matches the on-screen
     preview exactly, keeps working links and printed colours;
  2. WeasyPrint, if it and its native libraries are installed;
  3. nothing — the route 501s and the UI falls back to the browser print dialog.
"""

from __future__ import annotations

import hashlib
import html as _html
import json
import mimetypes
import re
import sys
import tempfile
from datetime import date
from io import BytesIO
from pathlib import Path
from urllib.parse import quote

import importlib.util

import pypdf
import requests
from pypdf.annotations import Link as _PdfLink
from pypdf.generic import ArrayObject as _PdfArray, Fit as _PdfFit, NameObject as _PdfName
from reportlab.lib.colors import HexColor
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as _rl_canvas
from werkzeug.utils import secure_filename

import callouts
import compress
import config
import palettes
import pdfgen
import store
import structured_blocks
from rendering import render_markdown, strip_unresolved_image_placeholders

# WeasyPrint is optional and only tried if no browser is available. Probe for the
# module without importing it, so its noisy "missing native libs" warning on
# Windows never hits the console at startup.
_HAS_WEASYPRINT = importlib.util.find_spec("weasyprint") is not None


def _load_weasyprint():
    from weasyprint import HTML  # noqa: N811  (import here to defer the warning)
    return HTML


def pdf_engine() -> str | None:
    if pdfgen.available():
        return "browser"
    if _HAS_WEASYPRINT:
        return "weasyprint"
    return None


def pdf_available() -> bool:
    return pdf_engine() is not None


def pdf_error() -> str:
    return (
        "PDF export needs a Chrome/Edge/Chromium browser (or WeasyPrint) on the "
        "server. None was found. Markdown export still works, and the app can open "
        "a print-ready page instead."
    )


# --------------------------------------------------------------------------- #
#  Helpers                                                                     #
# --------------------------------------------------------------------------- #

_HEADING_LINE = re.compile(r"^(#{1,6})(\s)", re.MULTILINE)
_LOCAL_IMG = re.compile(r"(!\[[^\]]*\]\()(/assets/[^)\s]+)(\))")


def _demote(md: str, by: int) -> str:
    return _HEADING_LINE.sub(lambda m: "#" * min(6, len(m.group(1)) + by) + m.group(2), md)


def _absolutise(md: str, base_url: str) -> str:
    base = (base_url or "").rstrip("/")
    return _LOCAL_IMG.sub(lambda m: f"{m.group(1)}{base}{m.group(2)}{m.group(3)}", md)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (text or "").lower())


def _strip_dupe_heading(md: str, title: str) -> str:
    """Drop a leading '## Same Title' the model sometimes repeats from the subheading."""
    stripped = md.lstrip()
    lines = stripped.split("\n", 1)
    first = lines[0]
    if re.match(r"^#{1,4}\s+", first):
        htext = re.sub(r"^#{1,4}\s+", "", first).strip().strip("#").strip()
        if _slug(htext) == _slug(title):
            return (lines[1] if len(lines) > 1 else "").lstrip()
    return md


# --------------------------------------------------------------------------- #
#  Markdown                                                                    #
# --------------------------------------------------------------------------- #

def book_to_markdown(book: dict, base_url: str = "", exclude_ids: set | None = None) -> str:
    exclude_ids = exclude_ids or set()
    out: list[str] = [f"# {book.get('title', 'Untitled')}", ""]
    author = config.get_author()
    if author:
        out += [f"*by {author}*", ""]
    if book.get("topic"):
        out += [f"*{config.format_blurb(book['topic'])}*", ""]

    def walk(nodes: list[dict], level: int, container_title: str) -> None:
        for n in nodes:
            if n.get("id") in exclude_ids:
                continue
            if n.get("type") == "section":
                body = strip_unresolved_image_placeholders(n.get("content") or "")
                body = _absolutise(body, base_url)
                body = _strip_dupe_heading(body, container_title)
                out.append(_demote(body, max(0, level - 2)).strip() + "\n")
                continue
            title = (n.get("title") or "").strip()
            out.append(f"\n{'#' * min(level, 6)} {title}\n")
            walk(n.get("children") or [], level + 1, title)

    walk(book.get("nodes") or [], 2, book.get("title", ""))
    return "\n".join(out).strip() + "\n"


def filter_book_nodes(nodes: list[dict], exclude_ids: set | None) -> list[dict]:
    """Prune excluded nodes (and their subtrees) out of a node list, for the
    JSON export — a shallow-ish copy so the caller's own tree isn't mutated."""
    if not exclude_ids:
        return nodes
    out: list[dict] = []
    for n in nodes:
        if n.get("id") in exclude_ids:
            continue
        n2 = dict(n)
        n2["children"] = filter_book_nodes(n.get("children") or [], exclude_ids)
        out.append(n2)
    return out


# --------------------------------------------------------------------------- #
#  HTML / PDF                                                                  #
# --------------------------------------------------------------------------- #

def _doc_css(p: dict[str, str]) -> str:
    return f"""
    /* No page margin: the palette background must reach every paper edge.
       Chrome's print engine never paints the @page margin area and clips fixed
       elements to it, so instead .content carries the background AND the reading
       margin, with box-decoration-break:clone so both repeat on every page
       fragment — full bleed, and text stays clear of the edge on continuation
       pages too. */
    @page {{ size: A4; margin: 0; }}
    *, *::before, *::after {{
      box-sizing: border-box;
      -webkit-print-color-adjust: exact;
      print-color-adjust: exact;
    }}
    html, body {{ background: {p['bg']}; }}
    body {{
      margin: 0; color: {p['text']};
      font-family: Georgia, 'Iowan Old Style', 'Times New Roman', serif;
      font-size: 10.5pt; line-height: 1.62;
    }}
    .content {{
      padding: 14mm 17mm;
      background: {p['bg']};
      -webkit-box-decoration-break: clone;
      box-decoration-break: clone;
    }}
    .cover {{ padding-top: 14mm; }}
    p {{ margin: 0 0 .75em; orphans: 2; widows: 2; overflow-wrap: break-word; }}
    h1, h2, h3, h4, h5, h6 {{
      font-family: 'Helvetica Neue', 'Segoe UI', Arial, sans-serif;
      color: {p['heading']}; line-height: 1.22; break-after: avoid;
    }}
    h1 {{ font-size: 25pt; letter-spacing: -.01em; margin: 0 0 .3em; }}
    h2 {{
      font-size: 16pt; margin: 1.5em 0 .5em;
      border-bottom: 2pt solid {p['accent']}; padding-bottom: .18em;
    }}
    h3 {{ font-size: 12.5pt; margin: 1.3em 0 .4em; }}
    h4 {{ font-size: 11pt; margin: 1.1em 0 .35em; color: {p['text']}; }}
    h5 {{ font-size: 10.5pt; margin: 1em 0 .3em; color: {p['text']}; }}
    h6 {{ font-size: 10pt; margin: 1em 0 .3em; color: {p['muted']};
      text-transform: uppercase; letter-spacing: .04em; }}

    a {{ color: {p['accent']}; text-decoration: none; }}

    strong {{ color: {p['heading']}; }}
    em {{ color: inherit; }}

    ul, ol {{ margin: .5em 0 .9em; padding-left: 1.4em; }}
    li {{ margin: .25em 0; }}

    code {{
      font-family: 'SF Mono', Consolas, 'Roboto Mono', monospace; font-size: .88em;
      background: {p['accent']}22; color: {p['heading']};
      padding: .08em .32em; border-radius: 3px;
    }}
    pre {{
      background: {p['accent']}14; border-left: 3pt solid {p['accent']};
      padding: 9pt 11pt; border-radius: 3pt; overflow-x: auto; break-inside: avoid;
      font-size: 9pt; line-height: 1.5;
    }}
    pre code {{ background: none; color: {p['text']}; padding: 0; }}

    blockquote {{
      margin: 1em 0; padding: .3em 1em;
      border-left: 3pt solid {p['accent']};
      background: {p['accent']}10; color: {p['muted']}; break-inside: avoid;
    }}

    table {{ border-collapse: collapse; width: 100%; margin: 1em 0; break-inside: avoid; font-size: 9.5pt; }}
    th, td {{ border: .75pt solid {p['muted']}88; padding: 5pt 8pt; text-align: left; }}
    th {{ background: {p['accent']}; color: #fff; font-family: 'Helvetica Neue', Arial, sans-serif; }}
    tr:nth-child(even) td {{ background: {p['accent']}0d; }}

    /* max-height matters as much as break-inside:avoid here — "avoid" is
       only a hint the browser can honour when the box actually fits on some
       page. A tall (portrait-ish) photo scaled to the full content width can
       easily end up taller than one whole page, and once that happens
       there's no page big enough to move it to — Chrome fragments it
       regardless of break-inside. Capping the height (same idea as the
       Mermaid SVG cap below) guarantees it always fits on one page, so the
       break-avoidance actually has a chance to work. */
    img {{
      max-width: 100%; max-height: 200mm; width: auto; height: auto;
      display: block; margin: 1em auto; break-inside: avoid;
    }}
    /* Chrome's print engine doesn't reliably honour break-inside:avoid on a
       bare <img> (a replaced element) — it can still split across a page
       boundary. A block-level <figure> wrapper (rendering.py promotes any
       single-image paragraph into one) is respected reliably. */
    figure {{ break-inside: avoid; }}
    .img-figure {{ margin: 1.3em auto; text-align: center; }}
    .img-figure img {{ margin: 0 auto; }}
    .img-figure figcaption {{ font-size: 9pt; font-style: italic; color: {p['muted']}; margin-top: .4em; }}
    hr {{ border: 0; border-top: .75pt solid {p['muted']}66; margin: 1.6em 0; }}

    /* mermaid diagrams — a centred, translucent figure like the callouts.
       The SVG is capped so a tall diagram scales to fit one page instead of
       overflowing / splitting across pages. */
    .mermaid-figure {{
      margin: 1.5em auto; padding: 12pt 10pt; text-align: center;
      background: {p['accent']}0d; border: .75pt solid {p['accent']}3a;
      border-radius: 6pt; break-inside: avoid; overflow: hidden;
    }}
    .mermaid-figure pre.mermaid {{ margin: 0; background: none; padding: 0; border: 0; }}
    .mermaid-figure svg {{
      max-width: 100%; width: auto; height: auto; max-height: 226mm;
    }}
    pre.mermaid:not(.rendered) {{
      display: block; text-align: left; white-space: pre-wrap;
      font-family: 'SF Mono', Consolas, monospace; font-size: 8.5pt; color: {p['muted']};
    }}

    /* vega-lite charts — same framed treatment as Mermaid figures */
    .vega-figure {{
      margin: 1.5em auto; padding: 12pt 10pt; text-align: center;
      background: {p['accent']}0d; border: .75pt solid {p['accent']}3a;
      border-radius: 6pt; break-inside: avoid; overflow: hidden;
    }}
    .vega-figure pre.vega {{ margin: 0; padding: 0; background: none; border: 0; }}
    .vega-figure svg {{ max-width: 100%; width: auto; height: auto; max-height: 226mm; }}
    pre.vega:not(.rendered) {{
      display: block; text-align: left; white-space: pre-wrap;
      font-family: 'SF Mono', Consolas, monospace; font-size: 8.5pt; color: {p['muted']};
    }}
    pre.vega.vega-error::before {{
      content: "⚠ chart could not be rendered"; display: block; color: #c0492f;
      font-family: 'Helvetica Neue', Arial, sans-serif; font-size: 8pt; margin-bottom: 4pt;
    }}

    /* figure captions added by rendering.py (Figure N: ...) */
    figcaption.fig-caption {{
      margin-top: 6pt; font-family: 'Helvetica Neue', Arial, sans-serif;
      font-size: 8.5pt; color: {p['muted']}; text-align: center; line-height: 1.4;
    }}
    .structured-figure figcaption.fig-caption {{
      border-top: .75pt solid {p['muted']}44; padding-top: 4pt; text-align: left;
    }}

    {callouts.export_css(p)}
    {structured_blocks.export_css(p)}

    /* placeholder for an image the model referenced but that isn't available */
    .fig-placeholder {{
      margin: 1.4em auto; padding: 12pt; text-align: center;
      border: .75pt dashed {p['muted']}88; border-radius: 5pt;
      background: {p['accent']}08; color: {p['muted']}; break-inside: avoid;
    }}
    .fig-placeholder .fig-icon {{ display: block; font-size: 15pt; margin-bottom: 3pt; opacity: .6; }}
    .fig-placeholder figcaption {{ font-size: 9pt; font-style: italic; }}

    /* math — converted server-side to MathML (Chromium renders it natively) */
    .math-block {{ margin: 1.1em 0; text-align: center; overflow-x: auto; break-inside: avoid; }}
    .math-inline {{ white-space: nowrap; }}
    .math-inline math, .math-block math {{ font-size: 1.05em; }}

    /* cover */
    .cover {{ break-after: page; padding-top: 22mm; }}
    .cover h1 {{ font-size: 34pt; }}
    .cover .band {{ height: 5pt; width: 46mm; background: {p['accent']}; margin: 1.4em 0 1.8em; }}
    .cover .topic {{ font-size: 13pt; font-style: italic; color: {p['muted']}; }}
    .cover .author {{ margin-top: .6em; font-size: 11.5pt; color: {p['heading']};
      font-family: 'Helvetica Neue', Arial, sans-serif; font-weight: 600; }}
    .cover .date {{ margin-top: 60mm; font-size: 9.5pt; color: {p['muted']};
      font-family: 'Helvetica Neue', Arial, sans-serif; letter-spacing: .03em; }}

    /* contents */
    nav.toc {{ break-after: page; }}
    nav.toc h2 {{ border: 0; padding: 0; margin-bottom: .8em; }}
    nav.toc ol {{ list-style: none; padding-left: 0; margin: 0; }}
    nav.toc > ol > li {{ margin: .55em 0; font-family: 'Helvetica Neue', Arial, sans-serif; }}
    nav.toc > ol > li > a {{ font-weight: 600; color: {p['heading']}; }}
    nav.toc ol ol {{ padding-left: 1.3em; margin: .2em 0 .5em; }}
    nav.toc ol ol li {{ margin: .28em 0; font-size: .92em; }}
    nav.toc ol ol a {{ color: {p['muted']}; }}

    section.chapter {{ break-before: page; }}
    section.chapter > h1 {{
      border-bottom: 3pt solid {p['accent']}; padding-bottom: .25em; margin-bottom: .9em;
    }}
    /* A "major heading" (a top-level subheading, h2 — see walk() in
       book_to_html) starts its own fresh page, same as a chapter. Only the
       structural h2 subheading titles carry this class — a "##" the model
       writes inside a section's own body text is a plain h2 too, but never
       gets the class, so it isn't affected. */
    h2.major-heading {{ break-before: page; }}
    """


def _book_html_parts(book: dict, palette_name: str | None = None,
                     exclude_ids: set | None = None):
    """The pieces of a book's rendered HTML: palette, escaped title, the
    cover + table-of-contents block, and each top-level chapter's HTML.

    Keeping the chapters separate lets PDF export split a large book into
    smaller headless-Chrome passes (see _render_chunked_pdf) without changing
    the layout a single-pass render produces: every chapter already starts on
    a fresh page via CSS (`section.chapter { break-before: page }`)."""
    p = palettes.get(palette_name)
    exclude_ids = exclude_ids or set()
    esc = _html.escape
    title = esc(book.get("title", "Untitled"))
    topic = esc(book.get("topic", ""))
    author = esc(config.get_author())

    toc: list[str] = []
    body: list[str] = []
    chapters: list[str] = []

    def walk(nodes: list[dict], level: int, container_title: str, in_toc: bool) -> None:
        heading_i = 0   # position among this call's own rendered heading siblings
        for n in nodes:
            if n.get("id") in exclude_ids:
                continue
            if n.get("type") == "section":
                if (n.get("content") or "").strip():
                    md = _strip_dupe_heading(n["content"], container_title)
                    body.append(render_markdown(_demote(md, max(0, level - 2))))
                continue
            nid = n.get("id", "")
            ntitle_raw = n.get("title") or "Untitled"
            ntitle = esc(ntitle_raw)
            tag = f"h{min(level, 6)}"
            body_start = len(body)
            if level == 1:
                body.append(f'<section class="chapter"><h1 id="{nid}">{ntitle}</h1>')
            else:
                # "Major heading" (level 1-2) starts a fresh page — except a
                # level-2 heading that's the very first thing in its chapter,
                # which already opens on the chapter's own fresh page; forcing
                # another break there would leave the chapter title alone on
                # a blank page before it.
                major = level == 2 and heading_i > 0
                cls = ' class="major-heading"' if major else ""
                body.append(f'<{tag} id="{nid}"{cls}>{ntitle}</{tag}>')
            # TOC: chapters + the first two subheading levels, nested to match
            # (level 1 and 2 both open a new <ol> for their own children;
            # level 3 is a leaf — deeper levels aren't listed at all).
            if in_toc and level <= 3:
                if level <= 2:
                    toc.append(f'<li><a href="#{nid}">{ntitle}</a><ol>')
                else:
                    toc.append(f'<li><a href="#{nid}">{ntitle}</a></li>')
            heading_i += 1
            walk(n.get("children") or [], level + 1, ntitle_raw, in_toc and level <= 2)
            if level == 1:
                toc.append("</ol></li>")
                body.append("</section>")
                chapters.append("".join(body[body_start:]))
            elif in_toc and level == 2:
                toc.append("</ol></li>")

    walk(book.get("nodes") or [], 1, title, True)
    if not chapters and body:
        # A malformed book with content outside a level-1 heading still exports.
        chapters.append("".join(body))

    cover_html = f"""<div class="cover">
  <h1>{title}</h1><div class="band"></div>
  {f'<div class="topic">{config.format_blurb(topic)}</div>' if topic else ''}
  {f'<div class="author">by {author}</div>' if author else ''}
  <div class="date">Generated {date.today().isoformat()} &middot; Rextbooks</div>
</div>"""
    toc_html = f'<nav class="toc"><h2>Contents</h2><ol>{"".join(toc)}</ol></nav>'
    return p, title, cover_html, toc_html, chapters


def _html_shell(p: dict[str, str], title: str, content_html: str,
                has_mermaid: bool, has_vega: bool) -> str:
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<title>{title}</title><style>{_doc_css(p)}</style></head><body>
<div class="content">
{content_html}
</div>
{_BROKEN_IMG_SCRIPT}
{_mermaid_script(p) if has_mermaid else ''}
{_vega_script(p) if has_vega else ''}
</body></html>"""


def book_to_html(book: dict, palette_name: str | None = None, exclude_ids: set | None = None) -> str:
    p, title, cover_html, toc_html, chapters = _book_html_parts(book, palette_name, exclude_ids)
    content = cover_html + "\n" + toc_html + "\n" + "".join(chapters)
    has_mermaid = 'class="mermaid"' in content
    has_vega = 'class="vega"' in content
    return _html_shell(p, title, content, has_mermaid, has_vega)


_BROKEN_IMG_SCRIPT = (
    "<script>document.querySelectorAll('img').forEach(function(img){"
    "function swap(){var f=document.createElement('figure');f.className='fig-placeholder';"
    "var c=document.createElement('figcaption');c.textContent=img.getAttribute('alt')||'Figure';"
    "var i=document.createElement('span');i.className='fig-icon';i.textContent='\\u25A8';"
    "f.appendChild(i);f.appendChild(c);"
    "var h=img.closest('p,figure');(h&&h.children.length===1&&!h.textContent.trim()?h:img).replaceWith(f);}"
    "if(img.complete&&img.naturalWidth===0)swap();else img.addEventListener('error',swap,{once:true});"
    "});</script>"
)


def _mix_hex(fg: str, bg: str, alpha: float) -> str:
    """Opaque blend of two #rrggbb colours (alpha of fg over bg)."""
    def rgb(h: str) -> tuple[int, int, int]:
        h = h.lstrip("#")
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    fr, fg_, fb = rgb(fg)
    br, bg_, bb = rgb(bg)
    return "#{:02x}{:02x}{:02x}".format(
        round(alpha * fr + (1 - alpha) * br),
        round(alpha * fg_ + (1 - alpha) * bg_),
        round(alpha * fb + (1 - alpha) * bb),
    )


def _diagram_series(p: dict[str, str]) -> list[str]:
    """Categorical colours derived only from the export palette's roles, so
    Vega charts match the chosen document theme instead of a generic default
    palette. Uses accent/heading/muted first, then same-theme tints/shades for
    charts with more series."""
    accent = p.get("accent", "#3355DD")
    heading = p.get("heading", "#111418")
    muted = p.get("muted", "#6B7280")
    text = p.get("text", "#1F2430")
    bg = p.get("bg", "#FFFFFF")

    def dist(a: str, b: str) -> int:
        ah, bh = a.lstrip("#"), b.lstrip("#")
        return sum(abs(int(ah[i:i + 2], 16) - int(bh[i:i + 2], 16))
                   for i in (0, 2, 4))

    roles = [accent, heading, muted]
    if dist(accent, heading) < 60:
        roles = [accent, muted, heading]
    candidates = roles + [
        _mix_hex(accent, text, 0.32),
        _mix_hex(heading, text, 0.28),
        _mix_hex(accent, bg, 0.42),
        _mix_hex(heading, bg, 0.42),
        _mix_hex(muted, text, 0.30),
    ]
    out: list[str] = []
    seen: set[str] = set()
    for colour in candidates:
        c = colour.upper()
        if c not in seen:
            seen.add(c)
            out.append(c)
    if len(out) < 6:
        for alpha in (0.15, 0.25, 0.5, 0.65, 0.78):
            for base in (accent, heading, muted):
                c = _mix_hex(base, text, alpha).upper()
                if c not in seen:
                    seen.add(c)
                    out.append(c)
                if len(out) >= 8:
                    break
            if len(out) >= 8:
                break
    return out[:8]


def _luminance(hex_colour: str) -> float:
    h = hex_colour.lstrip("#")[:6]
    if len(h) != 6:
        return 0.5
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return (0.299 * r + 0.587 * g + 0.114 * b) / 255


def _pick_text(on: str, p: dict[str, str]) -> str:
    """Whichever of the palette's text/background colours contrasts more with
    a filled shape (used for Mermaid's multi-colour diagram types)."""
    text = p.get("text", "#111418")
    bg = p.get("bg", "#FFFFFF")
    here = _luminance(on)
    return text if abs(_luminance(text) - here) >= abs(_luminance(bg) - here) else bg


def _semantic_node_css(accent: str, muted: str, warn: str, ink: str) -> str:
    """Mermaid node classes the diagram prompt asks the model to use
    (``class A accent`` / ``muted`` / ``warn``), injected into the SVG so the
    styling is self-contained for EPUB rasterization too."""
    out = []
    for cls, colour, alpha in (("accent", accent, "30"), ("muted", muted, "1f"),
                               ("warn", warn, "30")):
        out.append(
            f".node.{cls} rect, .node.{cls} polygon, .node.{cls} circle, .node.{cls} ellipse"
            f" {{ fill: {colour}{alpha} !important; stroke: {colour} !important; }}"
        )
        out.append(
            f".node.{cls} .nodeLabel, .node.{cls} text"
            f" {{ color: {ink} !important; fill: {ink} !important; }}"
        )
    return "\n".join(out)


def _mermaid_theme_vars(p: dict[str, str]) -> dict:
    """Every colour Mermaid's base theme asks for, derived from the palette.
    The register-based diagrams (flowchart/state/class/ER) already use the
    handful of primary/line colours; pie, timeline, quadrant, git, journey
    and XY charts fall back to Mermaid's generic multi-colour defaults unless
    their own variables are supplied here."""
    accent = p.get("accent", "#3355DD")
    heading = p.get("heading", "#111418")
    muted = p.get("muted", "#6B7280")
    text = p.get("text", "#1F2430")
    bg = p.get("bg", "#FFFFFF")
    series = _diagram_series(p)
    pastel = [_mix_hex(c, bg, 0.55) for c in series]
    cyc = lambda items, n: [items[i % len(items)] for i in range(n)]

    tv: dict = {
        "fontFamily": "Georgia, 'Times New Roman', serif",
        "fontSize": "13px",
        "primaryColor": accent + "1f",
        "primaryTextColor": text,
        "primaryBorderColor": accent,
        "lineColor": heading,
        "secondaryColor": accent + "12",
        "tertiaryColor": bg,
        "background": bg,
        "mainBkg": accent + "1f",
        "textColor": text,
        "nodeBorder": accent,
        "clusterBkg": accent + "0d",
        "clusterBorder": accent + "55",
        "titleColor": heading,
        "edgeLabelBackground": bg,
        "actorBorder": accent,
        "actorBkg": accent + "1f",
        "noteBkgColor": accent + "14",
        "noteBorderColor": accent + "55",
    }
    for i, c in enumerate(cyc(pastel, 12)):
        tv[f"pie{i + 1}"] = c
        tv[f"cScale{i}"] = c
        tv[f"cScaleLabel{i}"] = _pick_text(c, p)
    tv.update({
        "pieOpacity": "1", "pieStrokeColor": bg, "pieStrokeWidth": "1px",
        "pieOuterStrokeWidth": "1px", "pieOuterStrokeColor": muted,
        "pieTitleTextColor": heading, "pieSectionTextColor": text,
        "pieLegendTextColor": text,
    })
    for i, c in enumerate(cyc(pastel, 4)):
        tv[f"quadrant{i + 1}Fill"] = c
        tv[f"quadrant{i + 1}TextFill"] = _pick_text(c, p)
    tv.update({
        "quadrantPointFill": accent,
        "quadrantPointTextFill": _pick_text(accent, p),
        "quadrantXAxisTextFill": text,
        "quadrantYAxisTextFill": text,
        "quadrantInternalBorderStrokeFill": muted,
        "quadrantExternalBorderStrokeFill": muted,
        "quadrantTitleFill": heading,
    })
    for i, c in enumerate(cyc(pastel, 8)):
        tv[f"git{i}"] = c
        tv[f"gitInv{i}"] = _pick_text(c, p)
        tv[f"gitBranchLabel{i}"] = _pick_text(c, p)
    tv["xyChart"] = {
        "backgroundColor": bg,
        "titleColor": heading,
        "dataLabelColor": text,
        "legendTextColor": text,
        "xAxisTitleColor": muted,
        "xAxisLabelColor": text,
        "xAxisTickColor": muted,
        "xAxisLineColor": muted,
        "yAxisTitleColor": muted,
        "yAxisLabelColor": text,
        "yAxisTickColor": muted,
        "yAxisLineColor": muted,
        "plotColorPalette": ",".join(series),
    }
    return tv


def _mermaid_script(p: dict[str, str]) -> str:
    """Client-side Mermaid render for the print/PDF page, themed to the palette."""
    warn = p.get("heading") or p.get("accent") or "#C2410C"
    node_css = _semantic_node_css(p["accent"], p["muted"], warn, p["text"])
    theme_js = json.dumps(_mermaid_theme_vars(p), ensure_ascii=False)
    return (
        '<script type="module">\n'
        'import mermaid from "https://cdn.jsdelivr.net/npm/mermaid@12.4.1/dist/mermaid.esm.min.mjs";\n'
        'mermaid.initialize({ startOnLoad: false, securityLevel: "strict", theme: "base",\n'
        '  flowchart: { curve: "basis", useMaxWidth: true, rankSpacing: 34, nodeSpacing: 26, padding: 6 },\n'
        '  sequence: { useMaxWidth: true }, mindmap: { padding: 8 },\n'
        f'  themeVariables: {theme_js}\n'
        '});\n'
        f'const nodeCss = {json.dumps(node_css)};\n'
        'const blocks = [...document.querySelectorAll("pre.mermaid")];\n'
        'for (let i = 0; i < blocks.length; i++) {\n'
        '  const pre = blocks[i]; const code = pre.textContent.trim();\n'
        '  try { const { svg } = await mermaid.render("mmd" + i, code);\n'
        '    let out = svg; const k = out.indexOf(">");\n'
        '    if (k >= 0) out = out.slice(0, k + 1) + "<style>" + nodeCss + "</style>" + out.slice(k + 1);\n'
        '    pre.innerHTML = out; pre.classList.add("rendered");\n'
        '    const s = pre.querySelector("svg");\n'
        '    if (s) { s.removeAttribute("height"); s.style.maxHeight = "226mm"; s.style.maxWidth = "100%"; }\n'
        '  } catch (e) { pre.classList.add("mermaid-error"); }\n'
        '}\n'
        'document.body.dataset.mermaidDone = "1";\n'
        '</script>'
    )


def _vega_script(p: dict[str, str]) -> str:
    """Client-side Vega-Lite chart render for the print/PDF and EPUB DOM pass.

    vega-embed inserts its SVG into the <pre>; we then move just the <svg> out
    (dropping vega-embed's wrapper divs) so the dumped DOM is simple, valid
    markup for EPUB, and self-size a viewBox for the PDF/EPUB CSS."""
    series = json.dumps(_diagram_series(p))
    config_js = (
        '{ background: "transparent",'
        f' title: {{ color: "{p["heading"]}", fontSize: 13 }},'
        f' axis: {{ labelColor: "{p["text"]}", titleColor: "{p["muted"]}",'
        f' gridColor: "{p["muted"]}55", domainColor: "{p["muted"]}" }},'
        f' legend: {{ labelColor: "{p["text"]}", titleColor: "{p["muted"]}" }},'
        f' range: {{ category: {series} }},'
        f' mark: {{ color: "{p["accent"]}" }} }}'
    )
    return (
        '<script type="module">\n'
        'import embed from "https://cdn.jsdelivr.net/npm/vega-embed@8/+esm";\n'
        f'const vegaConfig = {config_js};\n'
        'const blocks = [...document.querySelectorAll("pre.vega")];\n'
        'for (let i = 0; i < blocks.length; i++) {\n'
        '  const pre = blocks[i]; let spec;\n'
        '  try { spec = JSON.parse(pre.textContent); }\n'
        '  catch (e) { pre.classList.add("vega-error"); continue; }\n'
        '  try {\n'
        '    await embed(pre, spec, { actions: false, renderer: "svg", config: vegaConfig });\n'
        '    const svg = pre.querySelector("svg");\n'
        '    if (svg) {\n'
        '      if (!svg.getAttribute("viewBox")) {\n'
        '        const w = svg.getAttribute("width") || 600, h = svg.getAttribute("height") || 300;\n'
        '        svg.setAttribute("viewBox", `0 0 ${parseFloat(w)} ${parseFloat(h)}`);\n'
        '      }\n'
        '      pre.innerHTML = ""; pre.appendChild(svg);\n'
        '      pre.classList.add("rendered");\n'
        '      svg.removeAttribute("height"); svg.style.maxHeight = "226mm"; svg.style.maxWidth = "100%";\n'
        '    } else { pre.classList.add("vega-error"); }\n'
        '  } catch (e) { pre.classList.add("vega-error"); }\n'
        '}\n'
        'document.body.dataset.vegaDone = "1";\n'
        '</script>'
    )


def _toc_heading_titles(nodes: list[dict], exclude_ids: set) -> set[str]:
    """Every heading/subheading title the contents page lists (levels 1-3,
    matching _book_html_parts' TOC rules). Used to rebuild clickable TOC
    links after a chunked PDF render, since the chunks lose the cross-chunk
    link targets Chrome would otherwise create."""
    titles: set[str] = set()

    def walk(ns: list[dict], level: int, in_toc: bool) -> None:
        for n in ns:
            if n.get("id") in exclude_ids:
                continue
            if n.get("type") == "section":
                continue
            title = n.get("title") or "Untitled"
            if in_toc and level <= 3:
                titles.add(title)
            walk(n.get("children") or [], level + 1, in_toc and level <= 2)

    walk(nodes, 1, True)
    return titles


def _major_heading_titles(nodes: list[dict], exclude_ids: set) -> tuple[set[str], set[str]]:
    """Titles of every chapter (level 1) and "major" subheading (level 2,
    and not the first thing in its chapter) — the exact same classification
    book_to_html's walk() uses for the major-heading CSS class (see there),
    re-derived from the node tree directly since the running-header overlay
    (below) works from the already-rendered PDF, not the HTML."""
    chapters: set[str] = set()
    majors: set[str] = set()

    def walk(ns: list[dict], level: int) -> None:
        heading_i = 0
        for n in ns:
            if n.get("id") in exclude_ids:
                continue
            if n.get("type") == "section":
                continue
            title = n.get("title") or "Untitled"
            if level == 1:
                chapters.add(title)
            elif level == 2 and heading_i > 0:
                majors.add(title)
            heading_i += 1
            walk(n.get("children") or [], level + 1)

    walk(nodes, 1)
    return chapters, majors


def _running_headers(pdf_bytes: bytes, chapter_titles: set[str],
                     major_titles: set[str]) -> dict[int, tuple[str | None, str | None]]:
    """For each page (0-indexed), the (chapter, major-heading) breadcrumb
    that should run in its header — the most recent chapter/major-heading
    whose own bookmark page is <= this page. Built from Chrome's own
    --generate-pdf-document-outline output (already relied on for the PDF's
    navigation pane) — which also includes the cover title and "Contents",
    so entries are kept only when their title matches a real structural
    heading from chapter_titles/major_titles."""
    reader = pypdf.PdfReader(BytesIO(pdf_bytes))
    n_pages = len(reader.pages)
    events: list[tuple[int, str, str]] = []

    def walk(items) -> None:
        for it in items:
            if isinstance(it, list):
                walk(it)
                continue
            title = (getattr(it, "title", None) or "").strip()
            try:
                page = reader.get_destination_page_number(it)
            except Exception:
                continue
            if title in chapter_titles:
                events.append((page, "chapter", title))
            elif title in major_titles:
                events.append((page, "major", title))

    try:
        walk(reader.outline)
    except Exception:
        return {}
    events.sort(key=lambda e: e[0])

    result: dict[int, tuple[str | None, str | None]] = {}
    cur_chapter: str | None = None
    cur_major: str | None = None
    ei = 0
    for page in range(n_pages):
        while ei < len(events) and events[ei][0] <= page:
            _, kind, title = events[ei]
            if kind == "chapter":
                cur_chapter, cur_major = title, None   # a new chapter resets which major heading we're under
            else:
                cur_major = title
            ei += 1
        result[page] = (cur_chapter, cur_major)
    return result


def _stamp_running_headers(pdf_bytes: bytes, headers: dict[int, tuple[str | None, str | None]],
                           p: dict[str, str]) -> bytes:
    """Draw "Chapter" or "Chapter - Major heading" into the existing blank
    top margin of every page that has one (cover/Contents pages are left
    alone — nothing to show yet). One small reportlab-rendered overlay page
    per PDF page, merged onto the original with pypdf.

    Uses ``writer.append(reader)`` rather than an ``add_page()`` loop —
    confirmed empirically that the loop silently drops the document's own
    outline/bookmarks (0 entries survive vs. all of them via ``append``),
    which would otherwise destroy the PDF's navigation pane every time a
    running header is added, and — for anything reading that outline
    afterward, like the page-numbers feature's contents-page backfill —
    break it too."""
    reader = pypdf.PdfReader(BytesIO(pdf_bytes))
    writer = pypdf.PdfWriter()
    writer.append(reader)
    color = HexColor(p.get("muted", "#666666"))

    for i, page in enumerate(writer.pages):
        chapter, major = headers.get(i, (None, None))
        if not chapter:
            continue
        text = f"{chapter} - {major}" if major else chapter
        page_w, page_h = float(page.mediabox.width), float(page.mediabox.height)
        buf = BytesIO()
        c = _rl_canvas.Canvas(buf, pagesize=(page_w, page_h))
        c.setFont("Helvetica", 8.5)
        c.setFillColor(color)
        # .content's own top/side padding is 14mm/17mm — this sits inside
        # that existing blank margin, never touching the real content.
        c.drawString(17 * mm, page_h - 10 * mm, text)
        c.save()
        buf.seek(0)
        page.merge_page(pypdf.PdfReader(buf).pages[0])

    out = BytesIO()
    writer.write(out)
    return out.getvalue()


def _title_first_pages(pdf_bytes: bytes, chapter_titles: set[str], major_titles: set[str]) -> dict[str, int]:
    """The first (0-indexed) page each chapter/major heading's own outline
    bookmark points to — used to backfill page numbers into the contents
    page. A title appearing more than once in the outline (shouldn't
    normally happen) keeps its earliest page."""
    reader = pypdf.PdfReader(BytesIO(pdf_bytes))
    result: dict[str, int] = {}

    def walk(items) -> None:
        for it in items:
            if isinstance(it, list):
                walk(it)
                continue
            title = (getattr(it, "title", None) or "").strip()
            if title not in chapter_titles and title not in major_titles:
                continue
            try:
                page = reader.get_destination_page_number(it)
            except Exception:
                continue
            if title not in result or page < result[title]:
                result[title] = page

    try:
        walk(reader.outline)
    except Exception:
        pass
    return result


def _matrix_point(cm, tm) -> tuple[float, float]:
    """Compose a text-drawing operation's cm (the active transform when it
    ran) with its tm (text matrix) to get the actual page-space coordinates
    of the text's baseline origin — pypdf's extract_text(visitor_text=...)
    hands these back separately, un-composed."""
    a, b, c, d, e, f = cm
    tx, ty = tm[4], tm[5]
    return a * tx + c * ty + e, b * tx + d * ty + f


def _toc_entry_positions(pdf_bytes: bytes, titles: set[str]) -> dict[str, tuple[int, float, float]]:
    """(page_index, x, y) in real page-space of the first place each title
    is drawn as its own standalone run of text. In practice this only ever
    matches the contents page's own listing: the *actual* chapter heading
    later in the document is an exact-text match too, but the contents page
    always comes first in this app's layout (cover, then contents, then
    chapters), and each title is only searched for until its first match —
    so the earlier (contents-page) occurrence always wins, never the real
    heading further into the book."""
    if not titles:
        return {}
    reader = pypdf.PdfReader(BytesIO(pdf_bytes))
    found: dict[str, tuple[int, float, float]] = {}
    remaining = set(titles)

    for page_idx, page in enumerate(reader.pages):
        if not remaining:
            break

        def visitor(text, cm, tm, font_dict, font_size, _page_idx=page_idx):
            stripped = text.strip()
            if stripped in remaining:
                x, y = _matrix_point(cm, tm)
                found[stripped] = (_page_idx, x, y)
                remaining.discard(stripped)

        try:
            page.extract_text(visitor_text=visitor)
        except Exception:
            continue
    return found


def _stamp_page_numbers(pdf_bytes: bytes, chapter_titles: set[str], major_titles: set[str],
                        p: dict[str, str]) -> bytes:
    """Optional "Page numbers" export toggle: a footer number on every page
    except the cover, plus each contents-page entry gets its own page
    number drawn at the right margin, aligned to that entry's own line —
    found by re-reading the *unstamped* PDF's own text positions (see
    _toc_entry_positions) rather than assuming any particular layout.

    Uses ``writer.append(reader)`` (see _stamp_running_headers for why —
    the alternative silently drops the outline) so this composes safely
    with running-header stamping regardless of which one runs first."""
    reader = pypdf.PdfReader(BytesIO(pdf_bytes))
    color = HexColor(p.get("muted", "#666666"))

    all_titles = chapter_titles | major_titles
    first_pages = _title_first_pages(pdf_bytes, chapter_titles, major_titles)
    toc_positions = _toc_entry_positions(pdf_bytes, all_titles)
    by_page: dict[int, list[tuple[float, float, int]]] = {}
    for title, (toc_page, x, y) in toc_positions.items():
        if title in first_pages:
            by_page.setdefault(toc_page, []).append((x, y, first_pages[title] + 1))

    writer = pypdf.PdfWriter()
    writer.append(reader)

    for i, page in enumerate(writer.pages):
        entries = by_page.get(i) or []
        if i == 0 and not entries:
            continue   # cover: no footer number, nothing to backfill
        page_w, page_h = float(page.mediabox.width), float(page.mediabox.height)
        buf = BytesIO()
        c = _rl_canvas.Canvas(buf, pagesize=(page_w, page_h))
        c.setFillColor(color)
        if i > 0:
            c.setFont("Helvetica", 8.5)
            c.drawCentredString(page_w / 2, 10 * mm, str(i + 1))
        c.setFont("Helvetica", 9)
        for x, y, page_num in entries:
            c.drawRightString(page_w - 17 * mm, y, str(page_num))
        c.save()
        buf.seek(0)
        page.merge_page(pypdf.PdfReader(buf).pages[0])

    out = BytesIO()
    writer.write(out)
    return out.getvalue()


def _restore_toc_links(pdf_bytes: bytes, chapter_titles: set[str],
                       major_titles: set[str],
                       toc_titles: set[str] | None = None) -> bytes:
    """Re-create clickable contents-page links after a chunked render.

    Chrome only creates an internal link annotation when the link's target
    anchor exists in the same document pass. In a chunked export each chunk
    carries only its own headings, so the contents page (in chunk 0) loses
    links to every later chunk. Rebuild them from the same title positions /
    outline page map the page-number stamper already derives, and drop the
    surviving chunk-0 links first so a TOC line never gets two overlapping
    annotations.

    ``toc_titles`` should be every title listed on the contents page (the
    TOC also shows minor subheadings that page numbering deliberately skips);
    when omitted, falls back to the chapter/major-heading titles."""
    all_titles = set(toc_titles) if toc_titles is not None else (chapter_titles | major_titles)
    if not all_titles:
        return pdf_bytes
    try:
        toc_positions = _toc_entry_positions(pdf_bytes, all_titles)
        first_pages = _title_first_pages(pdf_bytes, all_titles, set())
        if not toc_positions or not first_pages:
            return pdf_bytes
        reader = pypdf.PdfReader(BytesIO(pdf_bytes))
        writer = pypdf.PdfWriter()
        writer.append(reader)
        toc_pages = {pos[0] for pos in toc_positions.values()}
        for page_idx in toc_pages:
            page = writer.pages[page_idx]
            annots = page.get("/Annots")
            if not annots:
                continue
            kept = [a for a in annots
                    if str(a.get_object().get("/Subtype")) != "/Link"]
            if kept:
                page[_PdfName("/Annots")] = _PdfArray(kept)
            else:
                try:
                    del page[_PdfName("/Annots")]
                except KeyError:
                    pass
        for title, (page_idx, x, y) in toc_positions.items():
            target = first_pages.get(title)
            if target is None:
                continue
            width = max(60.0, len(title) * 6.2)
            annotation = _PdfLink(
                rect=(x - 2.0, y - 3.0, x + width, y + 11.0),
                target_page_index=target,
                fit=_PdfFit.fit(),
            )
            writer.add_annotation(page_number=page_idx, annotation=annotation)
        out = BytesIO()
        writer.write(out)
        return out.getvalue()
    except Exception:
        return pdf_bytes      # links are a convenience — never break the export


def _assert_rendered_book(pdf: bytes) -> None:
    """Fail loudly if headless Chrome printed the preview route's JSON error
    page instead of the book.

    A 404 from ``/api/books/<id>/preview`` is itself a perfectly valid one-page
    PDF whose only text is ``{"error":"not found"}``. Without this check that
    page was silently returned as the user's export — the exact symptom of a
    broken preview token. Reading just the first page's text is cheap, and a
    real book always starts with its cover, never with a JSON object."""
    try:
        text = (pypdf.PdfReader(BytesIO(pdf)).pages[0].extract_text() or "").strip()
    except Exception:
        return                      # never let a sanity check break an export
    if text.startswith("{") and '"error"' in text and "not found" in text.lower():
        raise RuntimeError(
            "The preview page could not be loaded — the server returned "
            "'not found' instead of the book, so no PDF was produced. "
            "Reloading the app usually fixes it."
        )


# --------------------------------------------------------------------------- #
#  Large-book PDF chunking                                                    #
# --------------------------------------------------------------------------- #
#
# A whole textbook in one Chromium pass is what kills a small hosted instance:
# a 1,000-page-equivalent book (1M chars, dozens of images and 100+ diagrams)
# makes the renderer hold every image bitmap and SVG in memory at once, and an
# OOM there takes the whole service down with it. The same content rendered in
# a few smaller Chrome passes and merged with pypdf keeps each render's peak
# bounded — every chapter/major heading already starts on a new page, so
# splitting at those boundaries preserves the layout.

_PDF_CHUNK_MAX_HTML = 180_000     # HTML chars per headless-browser pass
_PDF_CHUNK_MAX_IMAGES = 8         # embedded <img> elements per pass
_PDF_CHUNK_MAX_DIAGRAMS = 18      # Mermaid/Vega figures per pass
_PDF_PRINT_IMAGE_MAX_DIM = 1400   # px long edge for images in a chunked PDF
_PDF_LITE_IMAGE_MAX_DIM = 1000


def _container_memory_mb() -> int | None:
    """The container's memory limit in MB when one is set (Linux cgroup
    v1/v2), else None. Render's free/starter instances cap a container at
    512 MB, where Chromium needs a much smaller per-pass budget than on a
    laptop; reading the limit lets the chunker stay conservative there
    without making every local/paid export needlessly slow."""
    for raw_path in ("/sys/fs/cgroup/memory.max",
                     "/sys/fs/cgroup/memory/memory.limit_in_bytes"):
        try:
            raw = Path(raw_path).read_text().strip()
        except OSError:
            continue
        if not raw or raw == "max":
            continue
        try:
            value = int(raw)
        except ValueError:
            continue
        if 0 < value < (1 << 50):          # ignore "unlimited" sentinel values
            return value // (1024 * 1024)
    return None


def _pdf_chunk_limits() -> tuple[int, int, int, int]:
    """(max html chars, max images, max diagrams, max image dimension) per
    browser pass, scaled to the container's memory limit when one is known."""
    limit = _container_memory_mb()
    if limit is not None and limit <= 700:
        return 110_000, 5, 9, 1200
    if limit is not None and limit <= 1_500:
        return 150_000, 6, 12, 1300
    return (_PDF_CHUNK_MAX_HTML, _PDF_CHUNK_MAX_IMAGES,
            _PDF_CHUNK_MAX_DIAGRAMS, _PDF_PRINT_IMAGE_MAX_DIM)

_PDF_MAJOR_HEADING_SPLIT = re.compile(
    r'(?=<h2 id="[^"]*" class="major-heading">)')
_PDF_SUBHEADING_SPLIT = re.compile(
    r'(?=<h[3-6] id="[^"]*"(?:\s[^>]*)?>)')
_PDF_IMG_TAG_RE = re.compile(r"<img\b[^>]*>", re.IGNORECASE)
_PDF_IMG_SRC_RE = re.compile(r'(\bsrc=")([^"]*)(")', re.IGNORECASE)


def _pdf_segment_stats(html_text: str) -> tuple[int, int, int]:
    """(html chars, images, Mermaid/Vega diagram fences) for chunk packing."""
    return (
        len(html_text),
        len(re.findall(r"<img\b", html_text, re.IGNORECASE)),
        len(re.findall(r'<pre class="(?:mermaid|vega)"', html_text, re.IGNORECASE)),
    )


def _split_chapter_for_pdf(chapter_html: str) -> list[str]:
    """Split a chapter at its major-heading page breaks. Each later piece
    keeps its h2.major-heading (which carries `break-before: page`) but no
    longer wraps in `section.chapter`, so the page break happens once."""
    open_tag = '<section class="chapter">'
    close_tag = "</section>"
    if not (chapter_html.startswith(open_tag) and chapter_html.endswith(close_tag)):
        return [chapter_html]
    inner = chapter_html[len(open_tag):-len(close_tag)]
    parts = _PDF_MAJOR_HEADING_SPLIT.split(inner)
    if len(parts) <= 1:
        return [chapter_html]
    out = [open_tag + parts[0] + close_tag]
    out.extend(f'<section class="chapter-continued">{part}</section>' for part in parts[1:])
    return out


def _split_oversized_pdf_segment(segment: str,
                                 limits: tuple[int, int, int, int]) -> list[str]:
    """Last-resort split for one huge heading subtree — at structural/body
    h3-h6 headings. This can introduce a page break where the single-pass PDF
    would have flowed continuously, but only runs for a segment that on its
    own would blow the chunk budget (better a slightly different page break
    than an OOM-killed export)."""
    max_html, max_images, max_diagrams, _max_dim = limits
    stats = _pdf_segment_stats(segment)
    if (stats[0] <= max_html and stats[1] <= max_images
            and stats[2] <= max_diagrams):
        return [segment]
    m = re.match(r'(<section class="[^"]*">)(.*)(</section>)$', segment, re.DOTALL)
    if not m:
        return [segment]
    open_tag, inner, close_tag = m.group(1), m.group(2), m.group(3)
    parts = _PDF_SUBHEADING_SPLIT.split(inner)
    if len(parts) <= 1:
        return [segment]
    out = [open_tag + parts[0] + close_tag]
    out.extend(f'<section class="chapter-continued">{part}</section>' for part in parts[1:])
    return out


def _pdf_chunk_plan(segments: list[str], prefix_len: int,
                    limits: tuple[int, int, int, int]) -> list[list[str]]:
    """Greedily pack segments into browser passes under the memory budget."""
    max_html, max_images, max_diagrams, _max_dim = limits
    chunks: list[list[str]] = []
    current: list[str] = []
    chars = images = diagrams = 0
    first = True
    for segment in segments:
        sc, si, sd = _pdf_segment_stats(segment)
        limit_chars = max(10_000, max_html - (prefix_len if first else 0))
        if current and (
            chars + sc > limit_chars
            or images + si > max_images
            or diagrams + sd > max_diagrams
        ):
            chunks.append(current)
            current, chars, images, diagrams = [], 0, 0, 0
            first = False
        current.append(segment)
        chars += sc
        images += si
        diagrams += sd
    if current:
        chunks.append(current)
    return chunks


def _pdf_needs_chunking(chunks: list[list[str]], prefix_len: int,
                        limits: tuple[int, int, int, int]) -> bool:
    max_html, max_images, max_diagrams, _max_dim = limits
    if len(chunks) > 1:
        return True
    if not chunks:
        return False
    c, i, d = _pdf_segment_stats("".join(chunks[0]))
    return (c + prefix_len > max_html
            or i > max_images or d > max_diagrams)


def _pdf_image_target(src: str, img_dir: Path, base_url: str,
                      max_dim: int) -> str | None:
    """Resolve one `<img>` source to a local, print-sized temp file and return
    its file:// URI, or None if it can't be fetched/decoded."""
    if not src or src.startswith("data:"):
        return None
    raw: bytes | None = None
    ext = ""
    try:
        if src.startswith("/assets/"):
            parts = src.split("?", 1)[0].strip("/").split("/")
            if len(parts) >= 3:
                path = store.assets_dir(parts[1]) / secure_filename(parts[2])
                if path.exists():
                    raw = path.read_bytes()
                    ext = path.suffix.lstrip(".").lower()
        elif src.startswith(("http://", "https://")):
            resp = requests.get(src, timeout=(5, 20),
                                headers={"User-Agent": "Rextbooks/1.0"})
            if resp.status_code < 400 and resp.content:
                raw = resp.content
                ctype = resp.headers.get("Content-Type", "").split(";")[0].strip().lower()
                ext = ((mimetypes.guess_extension(ctype) or "").lstrip(".")
                       or Path(src.split("?", 1)[0]).suffix.lstrip(".").lower())
        elif src.startswith("/") and base_url:
            resp = requests.get(base_url.rstrip("/") + src, timeout=(5, 20),
                                headers={"User-Agent": "Rextbooks/1.0"})
            if resp.status_code < 400 and resp.content:
                raw = resp.content
                ext = Path(src.split("?", 1)[0]).suffix.lstrip(".").lower()
    except Exception:
        return None
    if not raw:
        return None
    if ext == "jpeg":
        ext = "jpg"
    if ext not in ("png", "jpg", "gif", "webp", "svg"):
        ext = "png"
    if ext != "svg":
        try:
            raw = compress.shrink_image_bytes(raw, max_dim=max_dim, jpeg_quality=84)
        except Exception:
            pass
    name = hashlib.sha1(src.encode("utf-8")).hexdigest()[:16] + "." + ext
    target = img_dir / name
    try:
        target.write_bytes(raw)
    except OSError:
        return None
    return target.as_uri()


def _localise_pdf_images(html_text: str, img_dir: Path, cache: dict[str, str | None],
                         base_url: str, max_dim: int) -> str:
    """Point every <img> in a chunk at a local resized temp file (fetched once
    per source across chunks). Keeps Chrome from decoding dozens of full-size
    photos at once, and avoids the file:// page needing to phone home for its
    own local `/assets/...` images."""
    def repl_img(m: re.Match) -> str:
        tag = m.group(0)

        def repl_src(sm: re.Match) -> str:
            src = _html.unescape(sm.group(2))
            if src not in cache:
                cache[src] = _pdf_image_target(src, img_dir, base_url, max_dim)
            uri = cache[src]
            if uri:
                return f'{sm.group(1)}{_html.escape(uri, quote=True)}{sm.group(3)}'
            if src.startswith("/") and not src.startswith("//") and base_url:
                absolute = base_url.rstrip("/") + src
                return f'{sm.group(1)}{_html.escape(absolute, quote=True)}{sm.group(3)}'
            return sm.group(0)

        return _PDF_IMG_SRC_RE.sub(repl_src, tag, count=1)

    return _PDF_IMG_TAG_RE.sub(repl_img, html_text)


def _merge_pdfs(paths: list[Path]) -> bytes:
    writer = pypdf.PdfWriter()
    readers = []
    try:
        for path in paths:
            reader = pypdf.PdfReader(str(path))
            readers.append(reader)
            writer.append(reader)      # append() preserves each chunk's outline
        out = BytesIO()
        writer.write(out)
        return out.getvalue()
    finally:
        for reader in readers:
            try:
                reader.close()
            except Exception:
                pass


def _render_chunked_pdf(*, p: dict[str, str], title: str, cover_html: str,
                        toc_html: str, chunks: list[list[str]], base_url: str,
                        lite: bool, image_max_dim: int) -> bytes:
    max_dim = _PDF_LITE_IMAGE_MAX_DIM if lite else image_max_dim
    total = len(chunks)
    with tempfile.TemporaryDirectory(prefix="rext-pdf-chunks-") as d:
        work = Path(d)
        img_dir = work / "images"
        img_dir.mkdir()
        cache: dict[str, str | None] = {}
        chunk_paths: list[Path] = []
        for idx, chunk in enumerate(chunks):
            prefix = (cover_html + "\n" + toc_html + "\n") if idx == 0 else ""
            content = prefix + "".join(chunk)
            content = _localise_pdf_images(content, img_dir, cache, base_url, max_dim)
            has_mermaid = 'class="mermaid"' in content
            has_vega = 'class="vega"' in content
            html_path = work / f"chunk-{idx}.html"
            html_path.write_text(_html_shell(p, title, content, has_mermaid, has_vega),
                                 encoding="utf-8")
            print(f"[export] PDF chunk {idx + 1}/{total}: rendering", file=sys.stderr, flush=True)
            pdf_bytes = pdfgen.url_to_pdf(html_path.as_uri())
            if lite:
                # Compress while each pass is still small — doing it after
                # merging all chunks would hold the whole book's images in
                # Python memory at once, the exact kind of post-process OOM
                # this chunking is meant to avoid.
                pdf_bytes = compress.compress_pdf_images(pdf_bytes)
            pdf_path = work / f"chunk-{idx}.pdf"
            pdf_path.write_bytes(pdf_bytes)
            del pdf_bytes
            chunk_paths.append(pdf_path)
        print(f"[export] merging {total} PDF chunk(s)", file=sys.stderr, flush=True)
        return _merge_pdfs(chunk_paths)


def book_to_pdf(book: dict, palette_name: str | None, base_url: str, exclude_ids: set | None = None,
                lite: bool = False, page_numbers: bool = False, token: str = "") -> bytes:
    engine = pdf_engine()
    chunked_lite_done = False
    was_chunked = False
    if engine == "browser":
        limits = _pdf_chunk_limits()
        p, title, cover_html, toc_html, chapters = _book_html_parts(
            book, palette_name, exclude_ids)
        segments: list[str] = []
        for chapter in chapters:
            segments.extend(_split_chapter_for_pdf(chapter))
        # Split an individually oversized heading subtree before packing.
        expanded: list[str] = []
        for segment in segments:
            expanded.extend(_split_oversized_pdf_segment(segment, limits))
        segments = expanded
        prefix_len = len(cover_html) + len(toc_html) + 2
        chunks = _pdf_chunk_plan(segments, prefix_len, limits)
        if _pdf_needs_chunking(chunks, prefix_len, limits):
            print(f"[export] large book: rendering PDF in {len(chunks)} chunk(s)",
                  file=sys.stderr, flush=True)
            pdf = _render_chunked_pdf(
                p=p, title=title, cover_html=cover_html, toc_html=toc_html,
                chunks=chunks, base_url=base_url, lite=lite,
                image_max_dim=limits[3])
            was_chunked = True
            chunked_lite_done = lite
        else:
            url = (
                f"{base_url.rstrip('/')}/api/books/{book['id']}/preview"
                f"?palette={quote(palette_name or '')}"
            )
            if exclude_ids:
                url += f"&exclude={quote(','.join(exclude_ids))}"
            # Headless Chrome has no session cookie; the token is what authorises
            # this render for a book that belongs to the requesting browser.
            if token:
                url += f"&token={quote(token)}"
            pdf = pdfgen.url_to_pdf(url)
        _assert_rendered_book(pdf)
        chapters, majors = set(), set()
        try:
            chapters, majors = _major_heading_titles(book.get("nodes") or [], exclude_ids or set())
        except Exception:
            pass
        if page_numbers:
            # Stamped before running headers, deliberately: both now preserve
            # the outline via writer.append() (see _stamp_running_headers),
            # so order no longer matters for correctness — but stamping the
            # contents-page numbers first, while the running-header overlay
            # (which repeats a chapter's bare title on every one of its
            # pages) doesn't exist yet, is one less thing that could ever be
            # mistaken for the contents page's own listing of that title.
            try:
                pdf = _stamp_page_numbers(pdf, chapters, majors, palettes.get(palette_name))
            except Exception:
                pass   # page numbers are a nice-to-have — never let it break the export itself
        try:
            headers = _running_headers(pdf, chapters, majors)
            pdf = _stamp_running_headers(pdf, headers, palettes.get(palette_name))
        except Exception:
            pass   # a running header is a nice-to-have — never let it break the export itself
        if was_chunked:
            try:
                toc_titles = _toc_heading_titles(book.get("nodes") or [], exclude_ids or set())
                pdf = _restore_toc_links(pdf, chapters, majors, toc_titles)
            except Exception:
                pass
        if lite and not chunked_lite_done:
            # A separate, independent post-process applied last regardless of
            # whether header stamping above succeeded — keeps the two features
            # from interacting (image XObjects are untouched by the header
            # overlay, which is drawn text/vector, not a raster).
            try:
                pdf = compress.compress_pdf_images(pdf)
            except Exception:
                pass   # Lite is a size optimisation — never let it break the export itself
        return pdf
    if engine == "weasyprint":
        html_doc = book_to_html(book, palette_name, exclude_ids)
        pdf = _load_weasyprint()(string=html_doc, base_url=base_url).write_pdf()
        if lite:
            try:
                pdf = compress.compress_pdf_images(pdf)
            except Exception:
                pass
        return pdf
    raise RuntimeError(pdf_error())
