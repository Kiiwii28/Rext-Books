"""Shared Markdown -> HTML rendering (used by the app and by export).

Mermaid code fences (```mermaid … ```) are turned into
``<figure class="mermaid-figure"><pre class="mermaid">…</pre></figure>`` so the
client (and the print/PDF page) can render them to SVG. The fence body stays
HTML-escaped; Mermaid reads ``element.textContent`` which decodes it.

Images that point at a placeholder-image service (or have no usable source) are
replaced with a tidy ``<figure class="fig-placeholder">`` caption instead of a
big broken/grey box.
"""

from __future__ import annotations

import html as _html
import json
import re

import markdown

import callouts
import structured_blocks

MD_EXTENSIONS = [
    "fenced_code", "tables", "attr_list", "def_list", "abbr",
    "footnotes", "md_in_html", "toc", "sane_lists",
]

_MERMAID = re.compile(
    r'<pre><code class="language-mermaid">(.*?)</code></pre>', re.DOTALL,
)

# The RULE in prompts.py says a diagram's info string must be exactly
# 'mermaid', and that a figure must never sit in a ```text / ```plaintext
# block. Gemini breaks that anyway — a real section came back with a perfectly
# valid "flowchart LR ... -->" inside a ```text fence, which rendered as a
# dark code block full of raw diagram source instead of a diagram. A prompt
# cannot be made authoritative here, so the renderer also recognises a diagram
# by its *body*: a fence in the text-ish family (or with no info string at
# all) whose first non-blank line starts with a Mermaid diagram keyword is
# treated exactly like ```mermaid. Anything else in a text fence is still a
# normal code block.
_MERMAID_START = re.compile(
    r"""^[ \t]*(?:
        (?:flowchart|graph)[ \t]+(?:TD|TB|BT|LR|RL)\b
      | (?:sequenceDiagram|classDiagram(?:-v2)?|stateDiagram(?:-v2)?
        |erDiagram|journey|gantt|pie|quadrantChart|requirementDiagram
        |gitGraph|mindmap|timeline|sankey-beta|xychart-beta|block-beta
        |packet-beta|architecture-beta|kanban|radar-beta|treemap(?:-beta)?
        |zenuml|C4Context|C4Container|C4Component|C4Dynamic|C4Deployment)\b
    )""",
    re.VERBOSE,
)

_MAYBE_MERMAID_FENCE = re.compile(
    r'<pre><code(?: class="language-(?:text|txt|plaintext|plain|mmd)")?>'
    r"(.*?)</code></pre>",
    re.DOTALL,
)

# The model sometimes puts the diagram type in the fence info string instead
# of using ```mermaid with the type on the first line inside — e.g. a fence
# opened with ```pie followed by "title ...". Map those fence languages back
# to their Mermaid declaration (case-insensitively, because Python-Markdown
# preserves the info string's case in the class attribute).
_MERMAID_KIND_DECL = {
    "pie": "pie",
    "mindmap": "mindmap",
    "timeline": "timeline",
    "journey": "journey",
    "gantt": "gantt",
    "gitgraph": "gitGraph",
    "sequencediagram": "sequenceDiagram",
    "classdiagram": "classDiagram",
    "classdiagram-v2": "classDiagram-v2",
    "statediagram": "stateDiagram",
    "statediagram-v2": "stateDiagram-v2",
    "erdiagram": "erDiagram",
    "quadrantchart": "quadrantChart",
    "requirementdiagram": "requirementDiagram",
    "sankey-beta": "sankey-beta",
    "xychart-beta": "xychart-beta",
    "block-beta": "block-beta",
    "packet-beta": "packet-beta",
    "architecture-beta": "architecture-beta",
    "kanban": "kanban",
    "radar-beta": "radar-beta",
    "treemap-beta": "treemap-beta",
    "c4context": "C4Context",
    "c4container": "C4Container",
    "c4component": "C4Component",
    "c4dynamic": "C4Dynamic",
    "c4deployment": "C4Deployment",
}
_MERMAID_KIND_FENCE = re.compile(
    r'<pre><code class="language-(?P<lang>[A-Za-z0-9_-]+)">(.*?)</code></pre>',
    re.DOTALL,
)

# Mermaid has no server-side parser here (the client renders it), so a model
# that invents an arrow token produces a diagram that cannot render at all —
# the reader gets the "⚠ diagram could not be rendered" box instead. A generated
# diagram never *means* "invalid arrow", so the source is normalised before the
# browser sees it. This also repairs diagrams already saved to a book, and the
# exports, because it runs on every render pass.
#
# Verified against mermaid@10.9.1 and kept for the current 12.4.1: in a
# sequenceDiagram "->" and "-->" are accepted, but "->-" is not; in flowchart /
# graph / stateDiagram / classDiagram a bare "->" is a parse error while "-->"
# is valid.
_MERMAID_PRE = re.compile(r'(<pre class="mermaid">)(.*?)(</pre>)', re.DOTALL)
_UNQUOTED_SINGLE_ARROW = re.compile(r"(?<![-.<>=])\s*->\s*(?![-.>])")

# xychart-beta's bracket form is a band scale: every label has to be a bare
# word or number, so a realistic-looking axis such as [0%, 20%, 40%] is a hard
# parse error ("Lexical error ... Unrecognized text") — and a model writing a
# percentage chart reaches for exactly that. The symbol is never meaningful to
# Mermaid (it renders its own ticks), so strip the punctuation and quote any
# label that still contains a space.
_XYCHART_AXIS = re.compile(r"(x-axis\s*)\[([^\]]*)\]", re.I)


def _clean_xychart_axis(m: re.Match) -> str:
    labels = []
    for part in m.group(2).split(","):
        label = re.sub(r"[^\w\s.\-]", "", part.strip().strip('"').strip()).strip()
        if not label:
            continue
        labels.append(f'"{label}"' if " " in label else label)
    return f"{m.group(1)}[{', '.join(labels)}]"


def _repair_mermaid_source(src: str) -> str:
    head = src.strip().split(None, 1)[0].lower() if src.strip() else ""
    if head == "sequencediagram":
        return src.replace("->-", "->>").replace("--->", "-->>")
    if head == "xychart-beta":
        return _XYCHART_AXIS.sub(_clean_xychart_axis, src)
    if head.startswith(("flowchart", "graph", "statediagram", "classdiagram")):
        out = []
        for line in src.splitlines():
            # The prompt's built-in semantic classes are applied with
            # Mermaid's `class X name` statement. Small models sometimes
            # write `style X accent` instead (copying Mermaid's CSS `style`
            # statement) — that is not valid CSS and loses the tag, so turn
            # that narrow form into the class statement it meant.
            style_m = _MERMAID_SEMANTIC_STYLE.match(line)
            if style_m:
                line = f"{style_m.group(1)}class {style_m.group(2)} {style_m.group(3)}"
            # Duplicated node-id glitch like `C --> E- E[Label]` — collapse
            # the repeated id into the intended node reference.
            if "-->" in line:
                line = _MERMAID_DUP_NODE.sub(r"\1", line)
            # Only rewrite a line with no quoted text: a label like ["a -> b"]
            # is literal and must be left alone.
            if "->" in line and '"' not in line and "'" not in line:
                line = _UNQUOTED_SINGLE_ARROW.sub(" --> ", line)
            out.append(line)
        return "\n".join(out)
    return src


_MERMAID_SEMANTIC_STYLE = re.compile(
    r'^(\s*)style\s+([A-Za-z_][\w-]*)\s+(accent|muted|warn)\s*$', re.IGNORECASE)
_MERMAID_DUP_NODE = re.compile(r"\b([A-Za-z_][\w]*)\s*-\s+\1(?=\s*[\[\(\{\"'])")

# Models occasionally forget the closing ``` on a diagram/structured fence.
# Python-Markdown then treats the next opening fence as part of the previous
# code block, swallowing every following diagram and caption into one giant
# broken block. Recognising a block-type fence while one is already open lets
# us close the open fence first and recover the rest of the section. Only
# app-generated block types are recoverable this way, and only inside another
# app block or a text-ish/unlabelled fence, so a normal ```python example
# containing embedded markdown is left alone.
_FENCE_LINE = re.compile(r'^[ \t]*(?P<fence>`{3,}|~{3,})(?P<info>[^`\n]*?)[ \t]*$')
_FENCE_BOUNDARY = re.compile(r'^\s*(?:[*_]{1,2}\s*Figure\s*:|#{1,6}\s+\S)', re.IGNORECASE)
_APP_FENCE_INFOS = {
    "mermaid", "vega", "vega-lite", "stats", "compare", "steps", "timeline",
    "image-search",
}
_TEXTISH_FENCE_INFOS = {"", "text", "txt", "plaintext", "plain", "mmd"}


def _repair_unclosed_fences(text: str) -> str:
    if not text or ("```" not in text and "~~~" not in text):
        return text
    out: list[str] = []
    open_fence: str | None = None
    open_is_app = False
    open_is_recoverable = False
    for line in text.splitlines():
        # A caption or heading inside a Mermaid/Vega/structured fence is
        # prose that followed a forgotten closing fence; end the block there
        # so it isn't swallowed by the diagram/block parser. Never apply this
        # to an unlabelled/text code block: `# comment` lines are normal code.
        if open_fence is not None and open_is_app and _FENCE_BOUNDARY.match(line):
            out.append(open_fence)
            out.append("")
            out.append(line)
            open_fence = None
            open_is_app = False
            open_is_recoverable = False
            continue
        m = _FENCE_LINE.match(line)
        if not m:
            out.append(line)
            continue
        fence, info = m.group("fence"), m.group("info").strip()
        info_head = info.split(None, 1)[0].lower() if info else ""
        if open_fence is None:
            out.append(line)
            open_fence = fence
            open_is_app = info_head in _APP_FENCE_INFOS
            open_is_recoverable = open_is_app or info_head in _TEXTISH_FENCE_INFOS
            continue
        if not info and len(fence) >= len(open_fence) and fence[0] == open_fence[0]:
            out.append(line)
            open_fence, open_is_app, open_is_recoverable = None, False, False
            continue
        # A fence line with an info string is never a CommonMark closer. If
        # the open fence is an app block (or text-ish), treat this as the next
        # block's opener and close the unclosed one just above it.
        if info_head in _APP_FENCE_INFOS and open_is_recoverable:
            out.append(open_fence)
            out.append("")
            out.append(line)
            open_fence = fence
            open_is_app = True
            open_is_recoverable = True
            continue
        out.append(line)
    if open_fence is not None and open_is_recoverable:
        if out and out[-1].strip():
            out.append("")
        out.append(open_fence)
    return "\n".join(out) + ("\n" if text.endswith("\n") else "")


def _repair_mermaid_blocks(html: str) -> str:
    def repl(m: re.Match) -> str:
        src = _repair_mermaid_source(_html.unescape(m.group(2)))
        return m.group(1) + _html.escape(src, quote=False) + m.group(3)

    return _MERMAID_PRE.sub(repl, html)

# A ```image-search block is a request the model makes for the server to
# resolve into a real image (see images.py's resolve_image_placeholders) —
# never content meant for a reader. It's supposed to always be replaced
# (with a real image, or dropped entirely if nothing usable turns up)
# before a generation is saved, but any gap in that path — a crash outside
# the per-placeholder guard, or a stray block copied into a *different*
# generation's output via picked "extra context" that had one still stuck
# in it — would otherwise leave this raw request block visible to the
# reader. This is the last line of defense: strip on every render/export
# pass too, not just at generation time, so any placeholder that slipped
# through by any means never actually reaches a reader — same pattern as
# images._PLACEHOLDER_RE.
_UNRESOLVED_IMAGE_SEARCH = re.compile(r"```image-search\s*\n.*?```\n?", re.DOTALL | re.IGNORECASE)


def strip_unresolved_image_placeholders(text: str) -> str:
    return _UNRESOLVED_IMAGE_SEARCH.sub("", text or "")

# LLMs reach for these when told to "add more images" — they render as a grey box
# that looks like a bug. Treat them as "figure intended but not available".
_PLACEHOLDER_HOSTS = (
    "placehold.co", "placeholder.com", "dummyimage.com", "fakeimg.pl", "fpoimg.com",
    "placekitten.com", "placeimg.com", "placebear.com", "baconmockup.com",
    "loremflickr.com", "lorempixel.com", "unsplash.it", "picsum.photos",
    "source.unsplash.com",
)

_IMG_TAG = re.compile(r"<img\b[^>]*>", re.IGNORECASE)

# A lone image (optionally with a caption/attribution line right after it, no
# blank line between — the search-and-insert flow writes exactly this:
# "![alt](url)\n*attribution*") renders as ONE <p> holding both. Chrome's
# print engine doesn't reliably honour break-inside:avoid on a bare <img> (a
# replaced element) when it comes to page pagination — the image can still
# split across a page boundary. A block-level wrapper is respected reliably,
# so this promotes any single-image-only paragraph into a proper <figure>,
# with the caption line (if any) as a real <figcaption>.
_IMG_ONLY_P = re.compile(
    r"<p>\s*(<img\b[^>]*>)\s*(?:<em>(.*?)</em>)?\s*</p>", re.IGNORECASE | re.DOTALL,
)


# --------------------------------------------------------------------------- #
#  Math (LaTeX → MathML)                                                      #
# --------------------------------------------------------------------------- #
#
# Models write formulas as LaTeX — $…$, $$…$$, \(…\), \[…\] — and nothing in
# the app rendered them, so they reached the reader as raw "$\frac{V \times
# S}{T}$". Conversion happens here, server-side, rather than through KaTeX or
# MathJax on the client, because MathML is the one representation every
# consumer already shares: the live preview and the PDF/Pages exports all print
# through Chromium (MathML Core is native there), and EPUB3 supports MathML —
# so there is no CDN dependency and the exports match the preview exactly.
#
# Delimiters are matched conservatively: a `$` must not be backslash-escaped,
# there must be no space just inside the pair, inline math stays on one line,
# and the body has to contain a letter or a TeX command. That last rule is what
# keeps currency out of it — "$5-$7" or "$5 and $7" is prose, not a formula.
_MATH_DISPLAY = re.compile(r"(?<!\\)\$\$(.+?)(?<!\\)\$\$", re.DOTALL)
_MATH_DISPLAY_BRACKET = re.compile(r"\\\[(.+?)\\\]", re.DOTALL)
_MATH_INLINE_PAREN = re.compile(r"\\\((.+?)\\\)", re.DOTALL)
_MATH_INLINE = re.compile(r"(?<!\\)\$(?!\s)([^$\n]*?)(?<!\s)(?<!\\)\$")
_MATH_HAS_SUBSTANCE = re.compile(r"[A-Za-z\\]")
# Fenced blocks and inline code spans, which must never be touched.
_CODE_SPAN = re.compile(r"(```.*?```|~~~.*?~~~|`[^`\n]*`)", re.DOTALL)

try:  # optional at runtime: without it, formulas stay as written
    import latex2mathml.converter as _latex2mathml
except Exception:  # pragma: no cover - exercised only on a broken install
    _latex2mathml = None


def _mathml(tex: str, display: str) -> str | None:
    """MathML for one formula, or None when it cannot be converted (an
    unsupported command, unbalanced braces). None means "leave the source"."""
    if _latex2mathml is None or not tex.strip():
        return None
    try:
        return _latex2mathml.convert(tex.strip(), display=display)
    except Exception:
        return None


def _replace_math(text: str) -> str:
    def display_repl(m: re.Match) -> str:
        ml = _mathml(m.group(1), "block")
        if ml is None:
            return m.group(0)
        return f'\n\n<div class="math-block">{ml}</div>\n\n'

    def inline_repl(m: re.Match) -> str:
        body = m.group(1)
        if not _MATH_HAS_SUBSTANCE.search(body):
            return m.group(0)
        ml = _mathml(body, "inline")
        if ml is None:
            return m.group(0)
        return f'<span class="math-inline">{ml}</span>'

    text = _MATH_DISPLAY.sub(display_repl, text)
    text = _MATH_DISPLAY_BRACKET.sub(display_repl, text)
    text = _MATH_INLINE_PAREN.sub(inline_repl, text)
    return _MATH_INLINE.sub(inline_repl, text)


def _render_math(text: str) -> str:
    """Convert LaTeX delimiters outside code spans/fences to MathML."""
    parts = _CODE_SPAN.split(text)
    for i in range(0, len(parts), 2):     # odd indexes are the code spans
        parts[i] = _replace_math(parts[i])
    return "".join(parts)


def _wrap_image_figure(m: re.Match) -> str:
    img_tag, caption = m.group(1), m.group(2)
    inner = img_tag + (f"<figcaption>{caption}</figcaption>" if caption else "")
    return f'<figure class="img-figure">{inner}</figure>'


def _attr(tag: str, name: str) -> str:
    m = re.search(rf'{name}="([^"]*)"', tag, re.IGNORECASE)
    return m.group(1) if m else ""


def _placeholder_figure(alt: str) -> str:
    label = _html.escape(alt.strip()) or "Figure"
    return (
        '<figure class="fig-placeholder">'
        '<span class="fig-icon" aria-hidden="true">▨</span>'
        f'<figcaption>{label}</figcaption>'
        "</figure>"
    )


def _fix_image(tag: str) -> str:
    src = _attr(tag, "src").strip()
    alt = _attr(tag, "alt")
    if not src or src.lower().startswith("javascript:"):
        return _placeholder_figure(alt)
    host = re.sub(r"^\w+://", "", src).split("/", 1)[0].lower().split("@")[-1]
    if any(host == h or host.endswith("." + h) for h in _PLACEHOLDER_HOSTS):
        return _placeholder_figure(alt)
    return tag


def _relabel_diagram_type_fences(html: str) -> str:
    """Recover a Mermaid diagram from a fence whose info string is the diagram
    type itself (`` ```pie ``, `` ```sequenceDiagram ``, …) instead of
    `` ```mermaid ``. The declaration is prepended inside the fence when the
    body does not already start with a Mermaid keyword; ordinary code fences
    are left untouched."""
    def repl(m: re.Match) -> str:
        lang = m.group("lang")
        key = lang.lower()
        if key == "mermaid":
            return m.group(0)          # already handled by _MERMAID
        body = _html.unescape(m.group(2))

        if key in ("flowchart", "graph"):
            stripped = body.lstrip()
            if _MERMAID_START.match(stripped):
                src = body
            else:
                direction = re.match(r"(?i)^(TD|TB|BT|LR|RL)\b", stripped)
                if direction:
                    src = (f"{key} {direction.group(1)}\n"
                           + stripped[direction.end():].lstrip("\n"))
                else:
                    src = f"{key} TD\n{body}"
        else:
            declaration = _MERMAID_KIND_DECL.get(key)
            if not declaration:
                return m.group(0)
            src = body if _MERMAID_START.match(body.lstrip()) \
                else f"{declaration}\n{body}"

        return ('<figure class="mermaid-figure"><pre class="mermaid">'
                + _html.escape(src, quote=False) + '</pre></figure>')

    return _MERMAID_KIND_FENCE.sub(repl, html)


def _relabel_diagram_fences(html: str) -> str:
    """Turn a text/plain/unlabelled code fence whose body is a Mermaid diagram,
    or a fence named after a Mermaid diagram type, into a real mermaid figure.
    Everything else is left untouched."""
    html = _relabel_diagram_type_fences(html)

    def repl(m: re.Match) -> str:
        body = m.group(1)
        if _MERMAID_START.match(_html.unescape(body).lstrip()):
            return (f'<figure class="mermaid-figure"><pre class="mermaid">'
                    f"{body}</pre></figure>")
        return m.group(0)

    return _MAYBE_MERMAID_FENCE.sub(repl, html)


# Gemini also collapses whole bulleted lists onto ONE paragraph line,
# separating items with an inline " * " instead of putting each on its own
# line ("...outside the organization: * **Figurehead:** ... * **Leader:** ...").
# Markdown only starts a list item at the beginning of a line, so that renders
# as a run of literal asterisks mid-paragraph. Reflow such a line into a real
# list before conversion. Deliberately conservative so ordinary prose is never
# mangled: 2+ separators are required, a lone " *word* " emphasis marker is
# never a separator, and either the lead-in has to read like a list
# introduction (end with ":") or the items have to be long enough to be
# descriptions rather than emphasised words.
_BULLET_SEP = re.compile(r"(?<=\S)[ \t]+([*\u2022])[ \t]+(?=\S)")
_FENCE_BLOCK = re.compile(r"^[ \t]*(```|~~~)[^\n]*\n.*?^[ \t]*\1[ \t]*$",
                          re.DOTALL | re.MULTILINE)


def _reflow_inline_list(line: str) -> str:
    stripped = line.lstrip(" \t")
    # Leave alone anything that isn't plain prose: headings, quotes, tables,
    # indented code, and lines that already open with a list marker.
    if not stripped or stripped[0] in "#>|" or line[:1] in (" ", "\t"):
        return line
    if re.match(r"(?:[*+\-\u2022]|\d+[.)])[ \t]", stripped):
        return line

    seps = list(_BULLET_SEP.finditer(line))
    if len(seps) < 2:
        return line

    lead = line[:seps[0].start()].rstrip()
    items, start = [], seps[0].end()
    for sep in seps[1:]:
        items.append(line[start:sep.start()].strip())
        start = sep.end()
    items.append(line[start:].strip())

    # Every item has to look like list content, not an emphasised word.
    if any(len(it) < 8 or " " not in it for it in items):
        return line
    if not (not lead or lead.endswith(":")) and len(items) < 3:
        return line

    bullets = "\n".join(f"- {it}" for it in items)
    return f"{lead}\n\n{bullets}" if lead else bullets


def _reflow_inline_lists(text: str) -> str:
    """Apply _reflow_inline_list to prose only — never inside a code fence."""
    out, pos = [], 0
    for m in _FENCE_BLOCK.finditer(text):
        out.append("\n".join(_reflow_inline_list(ln)
                             for ln in text[pos:m.start()].split("\n")))
        out.append(m.group(0))
        pos = m.end()
    out.append("\n".join(_reflow_inline_list(ln)
                         for ln in text[pos:].split("\n")))
    return "".join(out)


# --------------------------------------------------------------------------- #
#  Vega-Lite chart fences                                                    #
# --------------------------------------------------------------------------- #
#
# A ```vega fence holds one JSON Vega-Lite specification. The app renders it
# to SVG client-side (and in headless Chrome for exports), same split as
# Mermaid. The server only checks that the fence is a real JSON object with no
# network-loading keys (data is inline `values` only) — a malformed spec is
# left as a normal code block rather than handed to the browser to execute.

_VEGA = re.compile(
    r'<pre><code class="language-(?:vega|vega-lite)">(.*?)</code></pre>',
    re.DOTALL,
)
_VEGA_FORBIDDEN_KEYS = {"url", "href", "loader"}
_VEGA_DEFAULT_WIDTH = 520
_VEGA_DEFAULT_HEIGHT = 280
_VEGA_FRAME_KEYS = ("facet", "repeat", "concat", "hconcat", "vconcat")
# A small model sometimes copies a data-object key into an encoding channel
# (e.g. "color": {"group": "group", "field": "group", "type": "nominal"}).
# Vega-Lite rejects unknown channel-definition keys, so keep only real ones.
_VEGA_CHANNEL_KEYS = {
    "field", "type", "value", "datum", "title", "scale", "axis", "legend",
    "sort", "stack", "aggregate", "timeUnit", "bin", "condition", "order",
    "bandPosition", "impute", "format", "formatType", "header", "spacing",
    "padding", "offset", "width", "height", "align", "center", "baseline",
    "dx", "dy",
}


def _vega_channel_type(channel) -> str:
    if not isinstance(channel, dict):
        return ""
    return str(channel.get("type") or "").strip().lower()


_VEGA_VALUE_NAME_HINTS = (
    "value", "score", "capacity", "ability", "index", "rate", "count", "amount",
    "percent", "percentage", "mean", "median", "total", "sales", "number",
    "measure", "level", "theta", "radius",
)
_VEGA_SERIES_NAME_HINTS = (
    "type", "domain", "series", "category", "group", "kind", "class", "label",
    "name", "intelligence", "variable", "metric", "condition",
)
_VEGA_AXIS_NAME_HINTS = (
    "x", "age", "year", "time", "date", "period", "day", "month", "week",
    "hour", "chronological", "stage", "step",
)
_VEGA_NUMERIC_STRING = re.compile(r"^[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?$")


def _vega_norm_name(name) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(name or "").lower())


def _vega_tokens(name) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", str(name or "").lower()))


def _vega_field_names(rows: list[dict]) -> list[str]:
    return sorted({k for r in rows if isinstance(r, dict) for k in r.keys()})


def _vega_resolve_field(name, fields: list[str]) -> str | None:
    """Exact field match, then a case/space/punctuation-insensitive match."""
    if not isinstance(name, str) or not name.strip():
        return None
    if name in fields:
        return name
    target = _vega_norm_name(name)
    if not target:
        return None
    for field in fields:
        if _vega_norm_name(field) == target:
            return field
    return None


def _vega_is_number(value) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return True
    return isinstance(value, str) and bool(_VEGA_NUMERIC_STRING.match(value.strip()))


def _vega_field_is_numeric(rows: list[dict], field: str | None) -> bool:
    if not field:
        return False
    seen = False
    for row in rows:
        if not isinstance(row, dict) or field not in row:
            continue
        value = row.get(field)
        if value is None:
            continue
        seen = True
        if not _vega_is_number(value):
            return False
    return seen


def _vega_pick_field(candidates: list[str], channel: str, chdef: dict,
                     *, kind: str) -> str | None:
    """Pick the most plausible data field for a broken encoding channel.

    A small model that renamed its data keys still usually leaves clues in
    the channel title/field text ("Cognitive Capacity Index" vs a numeric
    ``Capacity`` column; "Intelligence Type" vs a categorical ``Domain``
    column). Score those, then fall back to common role words and a stable
    field-name order. Only used when the written field does not exist (or is
    the wrong shape), so a valid chart is never touched."""
    if not candidates:
        return None
    def score(field: str) -> float:
        hints = (_vega_tokens(channel) | _vega_tokens(chdef.get("title"))
                 | _vega_tokens(chdef.get("field")))
        score = 2.0 * len(hints & _vega_tokens(field))
        nf = _vega_norm_name(field)
        for label in (chdef.get("title"), chdef.get("field")):
            nl = _vega_norm_name(label)
            if nf and nl and (nf in nl or nl in nf):
                score += 1.0
        lower = str(field).lower()
        expected = (_VEGA_AXIS_NAME_HINTS if kind == "axis"
                    else _VEGA_SERIES_NAME_HINTS if kind == "category"
                    else _VEGA_VALUE_NAME_HINTS)
        if any(h in lower or h in _vega_tokens(field) for h in expected):
            score += 0.75
        return score
    return sorted(candidates, key=lambda f: (-score(f), str(f)))[0]


def _vega_mark_type(spec: dict) -> str:
    mark = spec.get("mark")
    if isinstance(mark, str):
        return mark.strip().lower()
    if isinstance(mark, dict) and isinstance(mark.get("type"), str):
        return mark["type"].strip().lower()
    return ""


def _repair_vega_data(spec: dict) -> dict:
    """Repair a broken single-view inline-data Vega-Lite spec.

    Small models sometimes write a table in *wide* form (one row per x with
    several numeric series columns) but then reference fields that do not
    exist, or write a ``fold`` transform whose ``as`` names are reversed or
    misspelled. Vega-Lite then draws axes and an empty legend with no marks.
    This executes valid fold transforms server-side, folds wide numeric
    columns into tidy ``series``/``value`` rows when a value channel points
    at a missing field, and maps missing channels to the best matching data
    column (by title/field words and numeric/categorical shape). Valid specs
    come back untouched apart from folding any fold transform into plain
    rows, which renders identically.
    """
    enc = spec.get("encoding")
    if not isinstance(enc, dict):
        return spec
    if any(k in spec for k in _VEGA_FRAME_KEYS) or "layer" in spec:
        return spec
    data = spec.get("data")
    if not isinstance(data, dict) or not isinstance(data.get("values"), list):
        return spec
    rows = [r for r in data["values"] if isinstance(r, dict)]
    if not rows:
        return spec
    fields = _vega_field_names(rows)
    changed = False

    def set_data(new_rows: list[dict]) -> None:
        nonlocal rows, fields, changed
        rows = new_rows
        fields = _vega_field_names(rows)
        data["values"] = rows
        changed = True

    def field_numeric(field: str | None) -> bool:
        return _vega_field_is_numeric(rows, field)

    def set_channel(ch: str, field: str, *, ctype: str | None = None) -> None:
        nonlocal changed
        d = enc.get(ch)
        if not isinstance(d, dict):
            d = {}
            enc[ch] = d
        d["field"] = field
        if ctype:
            d["type"] = ctype
        changed = True

    # Execute a fold transform ourselves, turning its output columns into real
    # rows. A valid fold + matching encoding renders identically but no longer
    # depends on Vega-Lite interpreting the transform; a malformed one is
    # dropped and picked up by the wide-data repair below.
    fold_derived: tuple[str, str] | None = None
    transforms = spec.get("transform")
    if isinstance(transforms, dict):
        transforms = [transforms]
    if isinstance(transforms, list) and any(
            isinstance(t, dict) and "fold" in t for t in transforms):
        kept: list = []
        for t in transforms:
            if isinstance(t, dict) and "fold" in t:
                fold_fields = t.get("fold")
                resolved_fold = []
                if isinstance(fold_fields, list) and fold_fields:
                    resolved_fold = [_vega_resolve_field(f, fields)
                                     for f in fold_fields if isinstance(f, str)]
                if (isinstance(fold_fields, list) and resolved_fold
                        and len(resolved_fold) == len(fold_fields)
                        and all(resolved_fold)):
                    as_names = t.get("as") if isinstance(t.get("as"), list) else []
                    key_name = (as_names[0].strip()
                                if len(as_names) > 0 and isinstance(as_names[0], str)
                                and as_names[0].strip() else "key")
                    val_name = (as_names[1].strip()
                                if len(as_names) > 1 and isinstance(as_names[1], str)
                                and as_names[1].strip() else "value")
                    if _vega_norm_name(key_name) == _vega_norm_name(val_name):
                        key_name, val_name = "key", "value"
                    keep = [f for f in fields if f not in resolved_fold]
                    folded = []
                    for row in rows:
                        base = {k: row.get(k) for k in keep}
                        for src_field in resolved_fold:
                            item = dict(base)
                            item[key_name] = src_field
                            item[val_name] = row.get(src_field)
                            folded.append(item)
                    fold_derived = (key_name, val_name)
                    set_data(folded)
                    continue
                changed = True       # malformed fold: drop it
                continue
            kept.append(t)
        if kept:
            spec["transform"] = kept
        else:
            spec.pop("transform", None)

    # Resolve every encoding field (exact, then normalized name)
    resolved: dict[str, str] = {}
    missing_fields: dict[str, str] = {}
    for ch, d in list(enc.items()):
        if not isinstance(d, dict):
            continue
        f = d.get("field")
        if not isinstance(f, str) or not f.strip():
            continue
        actual = _vega_resolve_field(f, fields)
        if actual:
            if actual != f:
                d["field"] = actual
                changed = True
            resolved[ch] = actual
        else:
            missing_fields[ch] = f

    mark_type = _vega_mark_type(spec)
    value_ch: str | None = None
    axis_ch: str | None = None
    if mark_type in ("bar", "point"):
        xf, yf = resolved.get("x"), resolved.get("y")
        if xf and field_numeric(xf) and yf and not field_numeric(yf):
            value_ch, axis_ch = "x", "y"
        elif "y" in enc:
            value_ch, axis_ch = "y", "x"
        elif "x" in enc:
            value_ch, axis_ch = "x", "y"
    elif "y" in enc:
        value_ch, axis_ch = "y", "x"
    elif "theta" in enc:
        value_ch = "theta"
    elif "radius" in enc:
        value_ch = "radius"

    # If the x field itself is missing, recover it before deciding wide/long.
    if "x" in enc and "x" in missing_fields:
        used = {resolved.get(k) for k in ("y", "theta", "radius", "color") if resolved.get(k)}
        candidates = [f for f in fields if f not in used]
        pick = _vega_pick_field(candidates, "x", enc.get("x") or {}, kind="axis")
        if pick:
            set_channel("x", pick, ctype=None)
            resolved["x"] = pick
            missing_fields.pop("x", None)

    axis_exclude = resolved.get(axis_ch) if axis_ch else None
    val_bad = bool(value_ch) and (
        resolved.get(value_ch) is None or not field_numeric(resolved.get(value_ch))
    )
    color_channel = isinstance(enc.get("color"), dict)
    color_bad = color_channel and (
        resolved.get("color") is None or resolved.get("color") not in fields
    )

    if value_ch and val_bad:
        numeric_fields = [f for f in fields if field_numeric(f)]
        if fold_derived:
            key_name, val_name = fold_derived
            vpick = val_name if field_numeric(val_name) else None
            if vpick is None:
                candidates = [f for f in numeric_fields if f != axis_exclude]
                vpick = _vega_pick_field(candidates, value_ch, enc.get(value_ch) or {},
                                         kind="value")
            if vpick:
                set_channel(value_ch, vpick, ctype="quantitative")
                resolved[value_ch] = vpick
                missing_fields.pop(value_ch, None)
            if color_channel:
                cf = resolved.get("color")
                if (cf is None or cf == vpick) and key_name in fields and not field_numeric(key_name):
                    set_channel("color", key_name, ctype="nominal")
                    resolved["color"] = key_name
                    missing_fields.pop("color", None)
        else:
            candidates = [f for f in numeric_fields if f != axis_exclude]
            if len(candidates) >= 2 and mark_type in ("line", "area", "bar", "point"):
                # Wide table: one row per x with several numeric series columns.
                # Fold them into tidy series/value rows so a line/area/bar can
                # actually draw every series.
                keep = [f for f in fields if f not in candidates]
                used_names = set(keep)
                key_name = next((n for n in ("series", "Series", "key", "group")
                                 if n not in used_names), "series")
                val_name = next((n for n in ("value", "Value", "score")
                                 if n not in used_names and n != key_name), "value")
                folded = []
                for row in rows:
                    base = {k: row.get(k) for k in keep}
                    for series_field in candidates:
                        item = dict(base)
                        item[key_name] = series_field
                        item[val_name] = row.get(series_field)
                        folded.append(item)
                old_color = resolved.get("color")
                set_data(folded)
                set_channel(value_ch, val_name, ctype="quantitative")
                resolved[value_ch] = val_name
                missing_fields.pop(value_ch, None)
                if color_channel:
                    if old_color is None or old_color in candidates or old_color not in fields:
                        set_channel("color", key_name, ctype="nominal")
                        resolved["color"] = key_name
                        missing_fields.pop("color", None)
                elif len(candidates) > 1:
                    enc["color"] = {"field": key_name, "type": "nominal", "title": "Series"}
                    resolved["color"] = key_name
                    changed = True
            elif candidates:
                # Long/tidy table: map the value channel to the remaining
                # numeric column.
                vpick = _vega_pick_field(candidates, value_ch, enc.get(value_ch) or {},
                                         kind="value")
                set_channel(value_ch, vpick, ctype="quantitative")
                resolved[value_ch] = vpick
                missing_fields.pop(value_ch, None)

    # A colour channel that still points at a missing field gets a categorical
    # column (or the fold's key column), which restores the per-series legend.
    if color_channel and (resolved.get("color") is None or resolved.get("color") not in fields):
        used = {resolved.get(k) for k in ("x", "y", "theta", "radius", value_ch)
                if resolved.get(k)}
        candidates = [f for f in fields if not field_numeric(f) and f not in used]
        if not candidates and fold_derived and fold_derived[0] in fields:
            candidates = [fold_derived[0]]
        pick = _vega_pick_field(candidates, "color", enc.get("color") or {},
                                kind="category")
        if pick:
            set_channel("color", pick, ctype="nominal")
            resolved["color"] = pick
            missing_fields.pop("color", None)

    # If a fold's reversed ``as`` put the numeric values in the colour channel
    # and the series names in the value channel, the value repair above has
    # already fixed y; swap colour onto the key column as well.
    if fold_derived:
        key_name, val_name = fold_derived
        if (color_channel and key_name in fields and not field_numeric(key_name)
                and resolved.get("color") == val_name):
            set_channel("color", key_name, ctype="nominal")
            resolved["color"] = key_name
            missing_fields.pop("color", None)

    return spec


def _vega_fix_bar_encoding(enc: dict, mark_type: str) -> None:
    """Repair the two Vega-Lite mistakes small models make most often with
    bar charts: a truncated value axis (bars have a zero baseline, so a
    domain like [70, 120] makes them shoot far outside the plot) and a colour
    field with no offset (Vega-Lite stacks the bars instead of grouping them).
    """
    if mark_type != "bar":
        return
    x, y = enc.get("x"), enc.get("y")
    if _vega_channel_type(x) in ("nominal", "ordinal") and _vega_channel_type(y) == "quantitative":
        value_key, band_key, offset_key = "y", "x", "xOffset"
    elif _vega_channel_type(y) in ("nominal", "ordinal") and _vega_channel_type(x) == "quantitative":
        value_key, band_key, offset_key = "x", "y", "yOffset"
    else:
        return

    value_ch = enc.get(value_key)
    if isinstance(value_ch, dict):
        scale = value_ch.get("scale")
        if isinstance(scale, dict):
            domain = scale.get("domain")
            if (isinstance(domain, list) and len(domain) == 2
                    and all(isinstance(v, (int, float)) and not isinstance(v, bool)
                            for v in domain)):
                lo, hi = sorted(domain)
                if lo > 0 or hi < 0:      # zero is outside the domain -> drop it
                    scale.pop("domain", None)
            if scale.get("zero") is False:
                scale["zero"] = True

        # Bar charts with a colour field are stacked by default in Vega-Lite;
        # add the offset channel so different series sit side by side. An
        # explicit stack: null/false also means "not stacked", so honour it
        # by adding the offset rather than letting the bars overlap.
        colour = enc.get("color")
        band = enc.get(band_key)
        band_field = band.get("field") if isinstance(band, dict) else None
        has_stack = bool(enc.get("stack")) or bool(value_ch.get("stack"))
        if (offset_key not in enc and isinstance(colour, dict)
                and colour.get("field") and colour.get("field") != band_field
                and not has_stack):
            ctype = str(colour.get("type") or "nominal").strip().lower()
            if ctype in ("nominal", "ordinal"):
                enc[offset_key] = {"field": colour["field"],
                                   "type": colour.get("type") or "nominal"}


def _vega_fix_view(view: dict) -> None:
    mark = view.get("mark")
    if isinstance(mark, str):
        mark_type = mark.strip().lower()
    elif isinstance(mark, dict) and isinstance(mark.get("type"), str):
        mark_type = mark["type"].strip().lower()
    else:
        mark_type = ""
    encoding = view.get("encoding")
    if isinstance(encoding, dict):
        for channel, ch in list(encoding.items()):
            if isinstance(ch, dict):
                encoding[channel] = {
                    k: v for k, v in ch.items() if k in _VEGA_CHANNEL_KEYS
                }
        if mark_type:
            _vega_fix_bar_encoding(encoding, mark_type)
    for sub in view.get("layer") or []:
        if isinstance(sub, dict):
            _vega_fix_view(sub)
    if isinstance(view.get("spec"), dict):
        _vega_fix_view(view["spec"])


def _normalise_vega_spec(spec: dict) -> dict:
    # Give every chart a landscape default size. Vega-Lite's default width for
    # a nominal axis is a 20px band step, so a two-category chart otherwise
    # renders as a ~40px-wide sliver with overlapping labels.
    if not any(k in spec for k in _VEGA_FRAME_KEYS):
        if spec.get("width") in (None, "container"):
            spec["width"] = _VEGA_DEFAULT_WIDTH
        if spec.get("height") in (None, "container"):
            spec["height"] = _VEGA_DEFAULT_HEIGHT
        # `resolve` is only meaningful on facet/concat specs; leaving it on a
        # single view is invalid (a common model copy-paste).
        spec.pop("resolve", None)
    _repair_vega_data(spec)
    _vega_fix_view(spec)
    return spec


def _clean_vega_spec(escaped_body: str) -> str | None:
    raw = _html.unescape(escaped_body or "").strip()
    if not raw or len(raw) > 200_000:
        return None
    try:
        spec = json.loads(raw)
    except (ValueError, TypeError):
        return None
    if not isinstance(spec, dict):
        return None

    def forbidden(value) -> bool:
        if isinstance(value, dict):
            for k, v in value.items():
                if str(k).strip().lower() in _VEGA_FORBIDDEN_KEYS:
                    return True
                if forbidden(v):
                    return True
        elif isinstance(value, list):
            return any(forbidden(v) for v in value)
        return False

    if forbidden(spec):
        return None
    spec = _normalise_vega_spec(spec)
    return json.dumps(spec, ensure_ascii=False)


def _vega_repl(m: re.Match) -> str:
    raw = _clean_vega_spec(m.group(1))
    if raw is None:
        return m.group(0)          # leave the source as a visible code block
    return (f'<figure class="vega-figure"><pre class="vega">'
            f'{_html.escape(raw, quote=False)}</pre></figure>')


# --------------------------------------------------------------------------- #
#  Callout icon spans + figure captions                                      #
# --------------------------------------------------------------------------- #

_CALLOUT_ICON_SPAN = re.compile(
    r'<span class="callout-icon" data-icon="([a-z0-9_-]+)"></span>'
)

# The model is asked to put one italic line immediately after a diagram,
# chart or structured block: `*Figure: short caption*`. Here that paragraph is
# folded into the preceding figure as a numbered <figcaption> (numbering is
# per rendered section, in document order). Only the explicitly-recognised
# figure classes are eligible; a plain italic paragraph anywhere else is
# untouched. The (?!</figure>) guard stops a match from spanning across two
# separate figures when the first one has no caption.
_CAPTION_FIG = (
    r'(?P<fig><figure class="(?:mermaid-figure|vega-figure|structured-figure[^"]*)"[^>]*>'
    r'(?:(?!</figure>).)*?</figure>)\s*'
)
_FIG_CAPTION_INLINE = re.compile(
    _CAPTION_FIG + r'<p><em>\s*Figure\s*:\s*(?P<cap>.*?)</em></p>',
    re.DOTALL | re.IGNORECASE,
)
_FIG_CAPTION_SPLIT = re.compile(
    _CAPTION_FIG + r'<p><em>\s*Figure\s*:?\s*</em>\s*(?P<cap>.*?)</p>',
    re.DOTALL | re.IGNORECASE,
)


def _finalize_figures(html: str) -> str:
    counter = 0

    def add(fig: str, caption: str) -> str:
        nonlocal counter
        counter += 1
        cap = (caption or "").strip()
        inner = f'<figcaption class="fig-caption">Figure {counter}: {cap}</figcaption>'
        return fig[: -len("</figure>")] + inner + "</figure>"

    html = _FIG_CAPTION_INLINE.sub(lambda m: add(m.group("fig"), m.group("cap")), html)
    html = _FIG_CAPTION_SPLIT.sub(lambda m: add(m.group("fig"), m.group("cap")), html)
    return html


def _markdown_to_html(text: str) -> str:
    md = markdown.Markdown(extensions=MD_EXTENSIONS, output_format="html5")
    # Python-Markdown's default escapable set doesn't include "$" — the model
    # sometimes writes "\$42" (a habit from contexts where "$" starts inline
    # math), which without this just passes the literal backslash straight
    # through into the rendered page instead of being consumed as an escape.
    md.ESCAPED_CHARS.append("$")
    return md.convert(text or "")


def render_fragment(text: str) -> str:
    """Markdown → HTML for an already-isolated fragment (a callout body).

    Runs the same math/list pre-passes and Markdown extensions as a full
    section, without re-entering callout detection — nested callouts are
    converted by ``callouts.apply_callouts`` before this is called. The
    outer render_markdown pass still runs the Mermaid/Vega/image/figure
    post-processors over the resulting HTML, so figures inside a callout
    render exactly like figures outside one."""
    text = _repair_unclosed_fences(text or "")
    text = _render_math(text)
    text = _reflow_inline_lists(text)
    return _markdown_to_html(text)


def render_markdown(text: str) -> str:
    text = strip_unresolved_image_placeholders(text)
    text = _repair_unclosed_fences(text)
    text = _render_math(text)
    text = _reflow_inline_lists(text)
    text = callouts.apply_callouts(text)
    html = _markdown_to_html(text)
    html = structured_blocks.replace_blocks(html)
    html = _MERMAID.sub(
        r'<figure class="mermaid-figure"><pre class="mermaid">\1</pre></figure>',
        html,
    )
    html = _relabel_diagram_fences(html)
    html = _repair_mermaid_blocks(html)
    html = _VEGA.sub(_vega_repl, html)
    html = _CALLOUT_ICON_SPAN.sub(
        lambda m: ('<span class="callout-icon" aria-hidden="true">'
                   f'{callouts.icon_svg(m.group(1))}</span>'),
        html,
    )
    # Wrap an image+caption paragraph into one <figure> BEFORE checking for a
    # broken/placeholder src — reversed, a broken image gets swapped for its
    # own <figure class="fig-placeholder"> first, which no longer matches
    # _IMG_ONLY_P's "<p><img>...<em>caption</em></p>" pattern (there's no
    # <img> left inside the <p>), orphaning the caption as a disconnected
    # paragraph below the placeholder box instead of attached to it.
    html = _IMG_ONLY_P.sub(_wrap_image_figure, html)
    html = _IMG_TAG.sub(lambda m: _fix_image(m.group(0)), html)
    html = _finalize_figures(html)
    return html
