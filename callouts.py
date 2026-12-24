"""Obsidian-style callout blocks: registry, Markdown transform and CSS.

A callout in Markdown is a blockquote whose first line is ``> [!type]``
(optionally followed by a title on the same line), with every following line
of the block prefixed by ``> ``::

    > [!tip] Keep it short
    > Callouts are for genuine asides.

The model writes that syntax; the app owns the HTML. ``apply_callouts``
turns every recognised block into a ``div.callout`` with an icon, a title and
the ordinary Markdown-rendered body — recursively, so a nested callout works
too. Anything that does not parse cleanly is left exactly as it was (a plain
blockquote), and an unknown/typo'd type renders with the ``note`` styling and
the written name as its title — the same fallback Obsidian itself uses.

The registry below is the one source of truth for which types exist, their
aliases, default titles, icons and colours. The prompt guide in
``prompts.defaults.json`` lists the same types; keep the two in step.
"""

from __future__ import annotations

import html as _html
import re

_SVG_ATTRS = (
    'viewBox="0 0 24 24" width="18" height="18" fill="none" '
    'stroke="currentColor" stroke-width="2" stroke-linecap="round" '
    'stroke-linejoin="round" aria-hidden="true" focusable="false"'
)


def _svg(inner: str) -> str:
    return f"<svg {_SVG_ATTRS}>{inner}</svg>"


# Simple, self-contained line icons (24×24, stroke = currentColor) so the
# callouts render identically in the live preview, printed PDF and EPUB with
# no icon font or network request.
_ICONS = {
    "note": '<path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z"/>',
    "abstract": (
        '<rect x="8" y="2" width="8" height="4" rx="1"/>'
        '<path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/>'
        '<path d="M8 12h8"/><path d="M8 16h5"/>'
    ),
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v5"/><path d="M12 8h.01"/>',
    "tip": (
        '<path d="M12 22c4 0 7-2.7 7-6.7 0-2.8-1.8-4.8-3.5-6.6C14 7.2 13 5.4 13 3'
        'c-3 2-4.2 5-3 8.3-1.2-.4-2.1-1.3-2.6-2.6C6 10.6 5 13 5 15.3 5 19.3 8 22 12 22Z"/>'
    ),
    "success": '<circle cx="12" cy="12" r="9"/><path d="m8.5 12.5 2.5 2.5 4.5-5"/>',
    "question": (
        '<circle cx="12" cy="12" r="9"/>'
        '<path d="M9.2 9a2.9 2.9 0 0 1 5.6 1c0 2-2.8 2.5-2.8 4"/>'
        '<path d="M12 17.2h.01"/>'
    ),
    "warning": (
        '<path d="M10.3 3.6 1.9 18a2 2 0 0 0 1.7 3h16.8a2 2 0 0 0 1.7-3L13.7 3.6a2 2 0 0 0-3.4 0Z"/>'
        '<path d="M12 9v4"/><path d="M12 17h.01"/>'
    ),
    "failure": '<circle cx="12" cy="12" r="9"/><path d="m15 9-6 6"/><path d="m9 9 6 6"/>',
    "danger": '<path d="M13 2 4 14h7l-1 8 9-12h-7l1-8Z"/>',
    "bug": (
        '<rect x="8" y="7" width="8" height="12" rx="4"/><path d="M12 7V4"/>'
        '<path d="M9 4 7 2"/><path d="M15 4l2-2"/><path d="M4 13h4"/>'
        '<path d="M16 13h4"/><path d="M5 9l3 2"/><path d="M19 9l-3 2"/>'
        '<path d="M5 18l3-2"/><path d="M19 18l-3-2"/>'
    ),
    "example": (
        '<path d="M8 6h12"/><path d="M8 12h12"/><path d="M8 18h12"/>'
        '<path d="M4 6h.01"/><path d="M4 12h.01"/><path d="M4 18h.01"/>'
    ),
    "quote": (
        '<path d="M7 7h4v4H7z"/><path d="M13 7h4v4h-4z"/>'
        '<path d="M7 11c0 3 2 5 4 6"/><path d="M13 11c0 3 2 5 4 6"/>'
    ),
}

# color = light-theme title/border hue, dark = the brighter counterpart used
# on dark backgrounds (live dark theme and dark export palettes). These are
# deliberately provisional; when the user's Callout Manager mapping arrives,
# update this table plus style.css's :root custom properties together.
CALLOUTS: dict[str, dict] = {
    "note":     {"label": "Note",     "aliases": (),                    "color": "#2563EB", "dark": "#7CB7FF"},
    "abstract": {"label": "Abstract", "aliases": ("summary", "tldr"),   "color": "#0E7490", "dark": "#67E8F9"},
    "info":     {"label": "Info",     "aliases": (),                    "color": "#1D4ED8", "dark": "#93C5FD"},
    "tip":      {"label": "Tip",      "aliases": ("hint", "important"), "color": "#0D9488", "dark": "#5EEAD4"},
    "success":  {"label": "Success",  "aliases": ("check", "done"),     "color": "#15803D", "dark": "#86EFAC"},
    "question": {"label": "Question", "aliases": ("help", "faq"),       "color": "#B45309", "dark": "#FCD34D"},
    "warning":  {"label": "Warning",  "aliases": ("caution", "attention"), "color": "#C2410C", "dark": "#FDBA74"},
    "failure":  {"label": "Failure",  "aliases": ("fail", "missing"),   "color": "#B91C1C", "dark": "#FCA5A5"},
    "danger":   {"label": "Danger",   "aliases": ("error",),            "color": "#DC2626", "dark": "#F87171"},
    "bug":      {"label": "Bug",      "aliases": (),                    "color": "#BE123C", "dark": "#FDA4AF"},
    "example":  {"label": "Example",  "aliases": (),                    "color": "#7C3AED", "dark": "#C4B5FD"},
    "quote":    {"label": "Quote",    "aliases": ("cite",),             "color": "#64748B", "dark": "#CBD5E1"},
}

FALLBACK = "note"

_ALIASES: dict[str, str] = {}
for _cid, _meta in CALLOUTS.items():
    _ALIASES[_cid] = _cid
    for _alias in _meta["aliases"]:
        _ALIASES[_alias] = _cid

_CALLOUT_LINE = re.compile(
    r'^[ ]{0,3}>[ ]?\[!(?P<type>[A-Za-z0-9_-]+)\][+-]?(?P<rest>.*)$'
)
_QUOTE_LINE = re.compile(r'^[ ]{0,3}>')
_STRIP_QUOTE = re.compile(r'^[ ]{0,3}>[ ]?(.*)$')
_FENCE_LINE = re.compile(r'^[ \t]*(```+|~~~+)')


def _clean_type(raw: str) -> str:
    return re.sub(r'[^a-z0-9_-]+', "", str(raw or "").strip().lower())


def lookup(raw_type: str) -> tuple[str, str]:
    """``(canonical_id, default_title)`` for a written callout type.

    Known types and aliases resolve to their canonical entry. An unknown type
    gets the same treatment Obsidian gives it: the ``note`` style, titled with
    the written type in title case (rather than inventing a new style)."""
    key = _clean_type(raw_type)
    cid = _ALIASES.get(key)
    if cid:
        return cid, CALLOUTS[cid]["label"]
    pretty = re.sub(r"[-_]+", " ", str(raw_type or "")).strip()
    if pretty:
        return FALLBACK, pretty.title()
    return FALLBACK, CALLOUTS[FALLBACK]["label"]


def icon_svg(cid: str) -> str:
    meta = CALLOUTS.get(cid) or CALLOUTS[FALLBACK]
    return _svg(_ICONS.get(cid) or _ICONS[FALLBACK])


def _strip_quote(line: str) -> str:
    if line.strip() == ">":
        return ""
    m = _STRIP_QUOTE.match(line)
    return m.group(1) if m else line


def _render_body(markdown_text: str) -> str:
    """Render a callout body through the app's normal Markdown pipeline
    (MathML conversion, inline-list reflow, the same extensions). The outer
    render_markdown pass then runs the figure/image post-processors over the
    whole document, including this HTML, so diagrams and images inside a
    callout behave exactly as they do outside one."""
    import rendering   # local import: rendering imports this module at top
    return rendering.render_fragment(markdown_text)


def _render_callout(raw_type: str, rest: str, body_lines: list[str]) -> str:
    cid, default_title = lookup(raw_type)
    title = (rest or "").strip()
    if title[:1] in ("-", "+") and title[1:2] in ("", " "):
        title = title[1:].strip()       # tolerate a fold marker we don't render
    if not title:
        title = default_title

    body_md = "\n".join(body_lines).strip("\n")
    if body_md.strip():
        body_md = apply_callouts(body_md)      # nested callouts, innermost first
        body_html = _render_body(body_md).strip()
    else:
        body_html = ""

    title_html = _html.escape(title)
    return (
        f'<div class="callout callout-{cid}" data-callout="{cid}">\n'
        f'<div class="callout-title"><span class="callout-icon" '
        f'data-icon="{cid}"></span>{title_html}</div>\n'
        f'<div class="callout-body">\n{body_html}\n</div>\n'
        f'</div>'
    )


def _scan(text: str, handle):
    """Walk lines outside top-level code fences; ``handle(lines, i)`` returns
    ``(replacement_lines, next_index)`` for a recognised callout or None."""
    lines = (text or "").split("\n")
    out: list[str] = []
    i = 0
    in_fence = False
    fence_char = ""
    while i < len(lines):
        line = lines[i]
        fm = _FENCE_LINE.match(line)
        if fm:
            marker = fm.group(1)
            if not in_fence:
                in_fence, fence_char = True, marker[0]
            elif marker[0] == fence_char:
                in_fence, fence_char = False, ""
            out.append(line)
            i += 1
            continue

        if not in_fence:
            m = _CALLOUT_LINE.match(line)
            if m:
                j = i + 1
                body: list[str] = []
                while j < len(lines) and _QUOTE_LINE.match(lines[j]):
                    body.append(_strip_quote(lines[j]))
                    j += 1
                result = handle(m, body)
                if result is not None:
                    out.extend(result)
                    i = j
                    continue
        out.append(line)
        i += 1
    return "\n".join(out)


def apply_callouts(text: str) -> str:
    """Turn every callout blockquote in ``text`` into its HTML wrapper.

    Only blocks whose first line is a well-formed ``> [!type]`` are touched;
    ordinary blockquotes (and anything malformed) are left alone for
    Python-Markdown to render as a normal blockquote. If rendering one callout
    ever raises, that block is left as a plain blockquote too — a failed
    callout can never take the surrounding section down with it."""
    if not text or "[!" not in text:
        return text

    def handle(m: re.Match, body: list[str]):
        try:
            html = _render_callout(m.group("type"), m.group("rest") or "", body)
        except Exception:
            return None
        return [html, ""]

    return _scan(text, handle)


def strip_callouts(text: str) -> str:
    """Remove callout blockquote runs from Markdown (used for word counting —
    callout content is extra to the Length target, like Summary/Terminology)."""
    if not text or "[!" not in text:
        return text or ""

    def handle(_m: re.Match, _body: list[str]):
        return []          # drop the whole callout run

    return _scan(text, handle)


# --------------------------------------------------------------------------- #
#  CSS for exports / EPUB                                                      #
# --------------------------------------------------------------------------- #

def _rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    try:
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except (ValueError, IndexError):
        return 0x64, 0x74, 0x8B


def _rgba(hex_color: str, alpha: float) -> str:
    r, g, b = _rgb(hex_color)
    return f"rgba({r},{g},{b},{alpha})"


def is_dark(hex_color: str) -> bool:
    r, g, b = _rgb(hex_color or "#ffffff")
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) < 140


def export_css(p: dict[str, str] | None = None) -> str:
    """Callout CSS for the PDF/Pages and EPUB documents.

    Uses explicit per-type colours (no CSS custom properties) so older
    e-reader engines render them; ``p`` is the export palette (dark palettes
    switch to each type's brighter dark-side hue)."""
    palette = p or {"bg": "#FFFFFF", "text": "#1F2430", "muted": "#6B7280"}
    dark = is_dark(palette.get("bg", "#FFFFFF"))
    rules: list[str] = [
        ".callout { margin: 1.1em 0; padding: 9pt 11pt; border-style: solid;"
        " border-width: .75pt .75pt .75pt 3pt; border-radius: 6pt;"
        " break-inside: avoid; page-break-inside: avoid; }",
        ".callout-title { font-family: 'Helvetica Neue', Arial, sans-serif;"
        " font-size: 9.5pt; font-weight: 700; line-height: 1.35; }",
        ".callout-icon { display: inline-block; width: 11pt; height: 11pt;"
        " vertical-align: -1.5pt; margin-right: 4pt; }",
        ".callout-icon svg { display: block; width: 100%; height: 100%; }",
        ".callout-body { margin-top: 4pt; }",
        ".callout-body > :first-child { margin-top: 0; }",
        ".callout-body > :last-child { margin-bottom: 0; }",
        ".callout-body p { margin: .45em 0; }",
    ]
    for cid, meta in CALLOUTS.items():
        color = meta["dark"] if dark else meta["color"]
        rules.append(
            f".callout-{cid} {{ background-color: {_rgba(color, 0.13)};"
            f" border-color: {_rgba(color, 0.38)};"
            f" border-left-color: {color}; }}"
        )
        rules.append(f".callout-{cid} .callout-title {{ color: {color}; }}")
    return "\n".join(rules)
