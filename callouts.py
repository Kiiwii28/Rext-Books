"""Obsidian-style callout blocks: registry, Markdown transform and CSS.

A callout in Markdown is a blockquote whose first line is ``> [!type]``
(optionally followed by a title on the same line), with every following line
of the block prefixed by ``> ``::

    > [!tip] Keep it short
    > Callouts are for genuine asides.

The model writes that syntax; the app owns the HTML. ``apply_callouts``
turns every recognised block into a ``div.callout`` with an icon, a title and
the ordinary Markdown-rendered body — recursively, so nested callouts in raw
Markdown still work, though the prompt tells the model not to nest them.
Anything that does not parse cleanly is left exactly as it was (a plain
blockquote), and an unknown/typo'd type renders with the ``note`` styling and
the written name as its title — the same fallback Obsidian itself uses.

The registry below is the one source of truth for which types exist, their
default titles, icons and colours, matched to the user's Obsidian
``Callout Notes`` guide (13 types, no aliases). The prompt guide in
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


# Self-contained line icons (24×24, stroke = currentColor) matched to the
# user's Callout Notes guide / Obsidian's Lucide set, so callouts render
# identically in the live preview, printed PDF and EPUB with no icon font or
# network request. `hint` (flame) and `eg` (send-horizontal) keep the exact
# older Lucide shapes from the guide rather than the newer upstream paths.
_ICONS = {
    "now": (
        '<path d="M14 4.1 12 6"/><path d="m5.1 8-2.9-.8"/>'
        '<path d="m6 12-1.9 2"/><path d="M7.2 2.2 8 5.1"/>'
        '<path d="M9.037 9.69a.498.498 0 0 1 .653-.653l11 4.5a.5.5 0 0 1-.074.949'
        'l-4.349 1.041a1 1 0 0 0-.74.739l-1.04 4.35a.5.5 0 0 1-.95.074z"/>'
    ),
    "attention": (
        '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/>'
        '<path d="M12 9v4"/><path d="M12 17h.01"/>'
    ),
    "idea": (
        '<path d="M15 14c.2-1 .7-1.7 1.5-2.5 1-.9 1.5-2.2 1.5-3.5A6 6 0 0 0 6 8'
        'c0 1 .2 2.2 1.5 3.5.7.7 1.3 1.5 1.5 2.5"/>'
        '<path d="M9 18h6"/><path d="M10 22h4"/>'
    ),
    "definition": (
        '<path d="M13.4 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-7.4"/>'
        '<path d="M2 6h4"/><path d="M2 10h4"/><path d="M2 14h4"/><path d="M2 18h4"/>'
        '<path d="M21.378 5.626a1 1 0 1 0-3.004-3.004l-5.01 5.012a2 2 0 0 0-.506.854'
        'l-.837 2.87a.5.5 0 0 0 .62.62l2.87-.837a2 2 0 0 0 .854-.506z"/>'
    ),
    "follow": '<path d="M19 3H5"/><path d="M12 21V7"/><path d="m6 15 6 6 6-6"/>',
    "done": '<path d="M20 6 9 17l-5-5"/>',
    "ml": '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.34-4.34"/>',
    "hint": (
        '<path d="M12 3C12.667 5.667 14 7.833 16 9.5C18 11.167 19 13 19 15'
        'C19 15.928 18.822 16.821 18.467 17.679C18.112 18.536 17.606 19.293'
        ' 16.95 19.95C16.293 20.606 15.536 21.112 14.679 21.467'
        'C13.821 21.822 12.928 22 12 22C11.072 22 10.179 21.822 9.321 21.467'
        'C8.464 21.112 7.707 20.606 7.05 19.95C6.394 19.293 5.888 18.536'
        ' 5.533 17.679C5.178 16.821 5 15.928 5 15C5 13.889 5.333 12.889 6 12'
        'C6 12.332 6.063 12.65 6.19 12.957C6.317 13.263 6.498 13.533 6.732'
        ' 13.768C6.967 14.002 7.237 14.183 7.543 14.31C7.85 14.437 8.168 14.5'
        ' 8.5 14.5C8.832 14.5 9.15 14.437 9.457 14.31C9.763 14.183 10.033'
        ' 14.002 10.268 13.768C10.502 13.533 10.683 13.263 10.81 12.957'
        'C10.937 12.65 11 12.332 11 12C11 10 9.5 9 9.5 7C9.5 5.667 10.333'
        ' 4.333 12 3"/>'
    ),
    "mn": (
        '<path d="M2 6h4"/><path d="M2 10h4"/><path d="M2 14h4"/><path d="M2 18h4"/>'
        '<rect width="16" height="20" x="4" y="2" rx="2"/>'
        '<path d="M15 2v20"/><path d="M15 7h5"/><path d="M15 12h5"/><path d="M15 17h5"/>'
    ),
    "note": (
        '<path d="M21.174 6.812a1 1 0 0 0-3.986-3.987L3.842 16.174a2 2 0 0 0-.5.83'
        'l-1.321 4.352a.5.5 0 0 0 .623.622l4.353-1.32a2 2 0 0 0 .83-.497z"/>'
        '<path d="m15 5 4 4"/>'
    ),
    "eg": (
        '<path d="M3.714 3.048C3.511 2.949 3.326 2.976 3.159 3.129C2.992 3.282 2.949 3.464'
        ' 3.031 3.675L5.874 11.302C6.047 11.767 6.047 12.233 5.874 12.698'
        'L3.032 20.325C2.951 20.536 2.993 20.718 3.16 20.87C3.326 21.023 3.511'
        ' 21.051 3.714 20.952L21.714 12.452C21.905 12.362 22 12.211 22 12'
        'C22 11.789 21.905 11.638 21.714 11.548L3.714 3.048ZM6 12L22 12"/>'
    ),
    "details": '<path d="M21 5H3"/><path d="M17 12H7"/><path d="M19 19H5"/>',
    "cite": (
        '<path d="M16 3a2 2 0 0 0-2 2v6a2 2 0 0 0 2 2 1 1 0 0 1 1 1v1a2 2 0 0 1-2 2'
        ' 1 1 0 0 0-1 1v2a1 1 0 0 0 1 1 6 6 0 0 0 6-6V5a2 2 0 0 0-2-2z"/>'
        '<path d="M5 3a2 2 0 0 0-2 2v6a2 2 0 0 0 2 2 1 1 0 0 1 1 1v1a2 2 0 0 1-2 2'
        ' 1 1 0 0 0-1 1v2a1 1 0 0 0 1 1 6 6 0 0 0 6-6V5a2 2 0 0 0-2-2z"/>'
    ),
}

# Colors matched to the Callout Notes guide. `color` is the exact guide accent
# (used for the 10% block tint and border), `ink` is the same hue darkened just
# enough for readable title/icon contrast on light backgrounds, and `dark` is
# the brightened counterpart for dark mode. Keep in step with style.css's
# :root callout variables.
CALLOUTS: dict[str, dict] = {
    "now":        {"label": "Now",        "color": "#ff297e", "ink": "#cb0051", "dark": "#ff75a8"},
    "attention":  {"label": "Attention",  "color": "#d96c00", "ink": "#a45100", "dark": "#ff9a3d"},
    "idea":       {"label": "Idea",       "color": "#ece522", "ink": "#74710a", "dark": "#f0ea4a"},
    "definition": {"label": "Definition", "color": "#a2f02d", "ink": "#4c7909", "dark": "#b3f05a"},
    "follow":     {"label": "Follow",     "color": "#2afe38", "ink": "#017f09", "dark": "#5cff6f"},
    "done":       {"label": "Done",       "color": "#0cb54f", "ink": "#087935", "dark": "#34d178"},
    "ml":         {"label": "Ml",         "color": "#1a9900", "ink": "#147800", "dark": "#4fc93a"},
    "hint":       {"label": "Hint",       "color": "#2db7b5", "ink": "#1d7574", "dark": "#45cfcc"},
    "mn":         {"label": "Mn",         "color": "#0093b8", "ink": "#00718e", "dark": "#35b7db"},
    "note":       {"label": "Note",       "color": "#086ddd", "ink": "#0763ca", "dark": "#64a7ff"},
    "eg":         {"label": "Eg",         "color": "#9900ff", "ink": "#9200f3", "dark": "#c48bff"},
    "details":    {"label": "Details",    "color": "#cb0696", "ink": "#bc068b", "dark": "#f473c9"},
    "cite":       {"label": "Cite",       "color": "#9e9e9e", "ink": "#6a6a6a", "dark": "#c4c4c4"},
}

FALLBACK = "note"

_CALLOUT_LINE = re.compile(
    r'^[ ]{0,3}>[ ]?\[!(?P<type>[A-Za-z0-9_-]+)\][+-]?(?P<rest>.*)$'
)
_QUOTE_LINE = re.compile(r'^[ ]{0,3}>')
_STRIP_QUOTE = re.compile(r'^[ ]{0,3}>[ ]?(.*)$')
_FENCE_LINE = re.compile(r'^[ \t]*(```+|~~~+)')

# The model sometimes forgets the line break after a callout (most often a
# heading-only `done` callout) and glues the next section's ATX heading onto
# the title line: "> [!done] You can now ... treatments.## Case Study".
# Left alone, the whole heading becomes plain title text inside the callout.
# An ATX marker needs whitespace after it and must not be part of something
# like "C#" or a URL; split it out so it still renders as the next section
# heading instead of visibly overflowing the callout.
_GLUED_HEADING = re.compile(
    r'(?:(?<=[.!?])[ \t]*(?<!\\)#{1,6}|(?<!\\)#{2,6})[ \t]+\S'
)
# Math is converted before callout parsing (rendering.render_markdown), so a
# title like "General Intelligence ($g$)" arrives here with a generated
# MathML span. Keep those generated spans intact when escaping the rest of
# the title; escaping the whole thing printed the raw HTML/MathML URL.
_MATH_SPAN = re.compile(
    r'<span class="math-inline"><math\b.*?</math></span>', re.DOTALL
)


def _clean_type(raw: str) -> str:
    return re.sub(r'[^a-z0-9_-]+', "", str(raw or "").strip().lower())


def lookup(raw_type: str) -> tuple[str, str]:
    """``(canonical_id, default_title)`` for a written callout type.

    Only the exact ids in CALLOUTS exist (no aliases). An unknown type gets
    the same treatment Obsidian gives it: the ``note`` style, titled with the
    written type in title case (rather than inventing a new style)."""
    key = _clean_type(raw_type)
    if key in CALLOUTS:
        return key, CALLOUTS[key]["label"]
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


def _callout_title(rest: str, default_title: str) -> str:
    title = (rest or "").strip()
    if title[:1] in ("-", "+") and title[1:2] in ("", " "):
        title = title[1:].strip()       # tolerate a fold marker we don't render
    return title or default_title


def _split_glued_heading(rest: str) -> tuple[str, str | None]:
    """Separate an ATX heading accidentally concatenated onto a callout
    title/body line: ``"text.## Heading"`` -> ``("text.", "## Heading")``."""
    m = _GLUED_HEADING.search(rest or "")
    if not m:
        return rest, None
    # Never split inside an inline code span (e.g. `` `a## b` ``).
    if (rest[:m.start()].count("`") % 2):
        return rest, None
    before = rest[:m.start()].rstrip()
    if not before.strip():
        return rest, None
    return before, rest[m.start():].strip()


def _escape_title(title: str) -> str:
    """Escape a callout title while preserving server-generated inline
    MathML spans (see ``_MATH_SPAN``)."""
    out: list[str] = []
    pos = 0
    for m in _MATH_SPAN.finditer(title):
        out.append(_html.escape(title[pos:m.start()]))
        out.append(m.group(0))
        pos = m.end()
    out.append(_html.escape(title[pos:]))
    return "".join(out)


def _render_callout(raw_type: str, rest: str, body_lines: list[str]) -> str:
    cid, default_title = lookup(raw_type)
    title = _callout_title(rest, default_title)

    body_md = "\n".join(body_lines).strip("\n")
    if body_md.strip():
        body_md = apply_callouts(body_md)      # nested callouts, innermost first
        body_html = _render_body(body_md).strip()
    else:
        body_html = ""

    title_html = _escape_title(title)
    body = (f'<div class="callout-body">\n{body_html}\n</div>\n'
            if body_html else "")
    return (
        f'<div class="callout callout-{cid}" data-callout="{cid}">\n'
        f'<div class="callout-title"><span class="callout-icon" '
        f'data-icon="{cid}"></span><span class="callout-title-text">'
        f'{title_html}</span></div>\n'
        f'{body}</div>'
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
        rest, glued = _split_glued_heading(m.group("rest") or "")
        trailing: list[str] = []
        if glued is None:
            for idx, line in enumerate(body):
                before, body_glued = _split_glued_heading(line)
                if body_glued:
                    trailing = body[idx + 1:]
                    body = body[:idx] + ([before] if before.strip() else [])
                    glued = body_glued
                    break
        try:
            html = _render_callout(m.group("type"), rest, body)
        except Exception:
            return None
        out = [html, ""]
        if glued:
            out.extend([glued, ""])
            if trailing:
                out.extend(trailing)
        return out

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


def _mix(fg: str, bg: str, alpha: float) -> str:
    """Opaque blend of ``fg`` over ``bg`` at ``alpha`` as #rrggbb, for export
    engines that handle explicit colors more reliably than rgba()."""
    fr, fg_, fb = _rgb(fg)
    br, bg_, bb = _rgb(bg)
    return "#{:02x}{:02x}{:02x}".format(
        max(0, min(255, round(alpha * fr + (1 - alpha) * br))),
        max(0, min(255, round(alpha * fg_ + (1 - alpha) * bg_))),
        max(0, min(255, round(alpha * fb + (1 - alpha) * bb))),
    )


def export_css(p: dict[str, str] | None = None) -> str:
    """Callout CSS for the PDF/Pages and EPUB documents.

    Uses explicit per-type colours (no CSS custom properties) so older
    e-reader engines render them; ``p`` is the export palette (dark palettes
    switch to each type's brighter dark-side hue)."""
    palette = p or {"bg": "#FFFFFF", "text": "#1F2430", "muted": "#6B7280"}
    page_bg = palette.get("bg", "#FFFFFF")
    text = palette.get("text", "#1F2430")
    dark = is_dark(page_bg)
    rules: list[str] = [
        ".callout { margin: 1.1em 0; padding: 8pt 10pt 9pt; border-style: solid;"
        " border-width: .75pt; border-radius: 7pt;"
        f" color: {text};"
        " break-inside: avoid; page-break-inside: avoid; }",
        ".callout-title { font-family: 'Segoe UI', 'Inter', 'Helvetica Neue',"
        " Arial, sans-serif; font-size: 10.5pt; font-weight: 600; line-height: 1.35;"
        " overflow-wrap: anywhere; }",
        ".callout-title-text { overflow-wrap: anywhere; }",
        ".callout-icon { display: inline-block; width: 13pt; height: 13pt;"
        " vertical-align: -2pt; margin-right: 5pt; }",
        ".callout-icon svg { display: block; width: 100%; height: 100%; }",
        ".callout-body { margin-top: 3.5pt; margin-left: 18pt; font-size: 10pt;"
        " line-height: 1.5; overflow-wrap: anywhere; }",
        ".callout-body > :first-child { margin-top: 0; }",
        ".callout-body > :last-child { margin-bottom: 0; }",
        ".callout-body p { margin: .45em 0; }",
        ".callout-body ul, .callout-body ol { margin: .45em 0; padding-left: 1.25em; }",
    ]
    for cid, meta in CALLOUTS.items():
        if dark:
            accent = ink = meta["dark"]
            fill = _mix(accent, page_bg, 0.12)
            border = _mix(accent, page_bg, 0.30)
        else:
            accent, ink = meta["color"], meta["ink"]
            fill = _mix(accent, page_bg, 0.10)
            border = _mix(accent, page_bg, 0.145)
        rules.append(
            f".callout-{cid} {{ background-color: {fill}; border-color: {border}; }}"
        )
        rules.append(f".callout-{cid} .callout-title {{ color: {ink}; }}")
    return "\n".join(rules)
