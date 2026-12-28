#!/usr/bin/env python3
"""Build a static sample of the Rextbooks "published book" skin.

This is an experimental design prototype — not the production publisher. It
takes partial excerpts from real books in ``books/``, renders their Markdown
with the app's own ``rendering.render_markdown`` pipeline (callouts, structured
blocks, Mermaid fences, figures), and emits a small self-contained static site
under ``experiments/publish-sample/site/``:

    site/
      index.html                         library page
      books.json                         publish manifest
      assets/publish.css, publish.js     shared skin
      books/<slug>/index.html            one page per book
      books/<slug>/assets/...            that book's images

Each book page has its export palette baked into its inline CSS variables, just
as a real publish would bake the chosen colour skin into the generated HTML.
Switching books in the topbar therefore switches the whole colour skin.

Run from the repo root:
    .venv/Scripts/python.exe experiments/publish-sample/build.py
"""

from __future__ import annotations

import datetime
import html as html_lib
import json
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import quote, unquote

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config
import palettes
import rendering

try:
    from PIL import Image
except Exception:  # pragma: no cover
    Image = None

HERE = Path(__file__).resolve().parent
SKIN_DIR = ROOT / "static" / "publish"
SITE_DIR = HERE / "site"
BOOKS_DIR = ROOT / "books"

# --------------------------------------------------------------------------- #
#  Which real-book fragments to show (block indexes into each section)        #
# --------------------------------------------------------------------------- #
# A section is a full 6k-15k-char textbook piece; these sample excerpts take
# the portion that best shows Rextbooks' enrichment (diagrams, callouts,
# structured blocks, images, tables) without copying whole books.

SAMPLE_BOOKS = [
    {
        "prefix": "83213458",
        "slug": "the-mind-as-a-machine",
        "palette": "popular",
        "blurb": "A computational tour of cognition — and what machines borrow from minds.",
        "chapters": [
            {
                "title": "Introduction",
                "children": [
                    {
                        "title": "A First Look at The Mind as a Machine",
                        "blocks": list(range(0, 12)),
                    },
                    {
                        "title": "What You Need to Know About Computer Science",
                        "blocks": list(range(0, 14)) + [18],
                        "children": [
                            {"title": "What is Programming?", "blocks": list(range(0, 7))},
                            {"title": "Compilers vs Processors", "blocks": list(range(0, 6))},
                        ],
                    },
                ],
            },
            {
                "title": "Shapes & Sizes",
                "children": [
                    {
                        "title": "Data Structures in Machines",
                        "children": [
                            {
                                "title": "Arrays and Contiguous Memory Layouts",
                                "blocks": list(range(0, 15)),
                            },
                        ],
                    },
                ],
            },
        ],
    },
    {
        "prefix": "0596599a",
        "slug": "business-management",
        "palette": "exclusive",
        "blurb": "How companies really work — from legal form and ownership to the daily craft of management.",
        "chapters": [
            {
                "title": "Company",
                "children": [
                    {"title": "What Makes a Company", "blocks": list(range(0, 20))},
                    {"title": "Types of Companies", "blocks": list(range(0, 20))},
                    {"title": "The Parts of a Company", "blocks": list(range(0, 20))},
                ],
            },
            {
                "title": "Foundations of Business Management",
                "children": [
                    {
                        "title": "What Business Management Really Means",
                        "blocks": list(range(0, 15)),
                    },
                ],
            },
        ],
    },
    {
        "prefix": "ccd5c01c",
        "slug": "herbs-and-healing",
        "palette": "midnight",
        "blurb": "The chemistry, traditions and practical use of healing plants.",
        "chapters": [
            {
                "title": "Herbal Actions and Body Systems",
                "children": [
                    {"title": "How Herbs Act on the Body", "blocks": list(range(0, 20))},
                    {"title": "Body Scrubs", "blocks": list(range(0, 8))},
                ],
            },
        ],
    },
]

KIND_LABEL = {"heading": "Heading", "subheading": "Subheading", "section": "Section"}


# --------------------------------------------------------------------------- #
#  Small colour helpers — make palette roles readable in a glassy app skin    #
# --------------------------------------------------------------------------- #

def _rgb(hex_value: str) -> tuple[int, int, int]:
    h = str(hex_value).strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _hex(rgb: tuple[float, float, float]) -> str:
    return "#" + "".join(f"{max(0, min(255, round(v))):02x}" for v in rgb)


def _mix(a: str, b: str, t: float) -> str:
    ar, ag, ab = _rgb(a)
    br, bg, bb = _rgb(b)
    return _hex((ar + (br - ar) * t, ag + (bg - ag) * t, ab + (bb - ab) * t))


def _rgba(hex_value: str, alpha: float) -> str:
    r, g, b = _rgb(hex_value)
    return f"rgba({r}, {g}, {b}, {alpha:.3f})"


def _luminance(hex_value: str) -> float:
    r, g, b = (v / 255.0 for v in _rgb(hex_value))
    def lin(c: float) -> float:
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def _contrast(a: str, b: str) -> float:
    la, lb = _luminance(a), _luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def _ensure_contrast(fg: str, bg: str, ratio: float) -> str:
    """Blend fg toward black/white just enough to meet contrast on bg."""
    if _contrast(fg, bg) >= ratio:
        return fg
    target = "#000000" if _luminance(bg) > 0.5 else "#ffffff"
    lo, hi = 0.0, 1.0
    for _ in range(24):
        mid = (lo + hi) / 2
        if _contrast(_mix(fg, target, mid), bg) >= ratio:
            hi = mid
        else:
            lo = mid
    return _mix(fg, target, hi)


def skin_tokens(palette: dict[str, str]) -> tuple[dict[str, str], bool]:
    """Derive the CSS custom properties for one palette.

    Keeps the app's variable names so the shared markdown/callout CSS works
    unchanged, while making link/heading/secondary colours readable on every
    palette (some export swatches are intentionally light/bright).
    """
    bg = palette["bg"]
    raw_ink = palette["text"]
    raw_heading = palette["heading"]
    raw_accent = palette["accent"]
    raw_muted = palette["muted"]

    dark = _luminance(bg) < 0.42
    ink = _ensure_contrast(raw_ink, bg, 4.5)
    heading = _ensure_contrast(raw_heading, bg, 4.2)
    accent_seed = _mix(raw_accent, raw_heading, 0.28)
    accent = _ensure_contrast(accent_seed, bg, 4.5)
    muted = _ensure_contrast(raw_muted, bg, 4.2)
    ink_soft = _ensure_contrast(_mix(ink, muted, 0.42), bg, 4.1)
    ink_faint = muted

    accent_ink = "#ffffff" if _contrast("#ffffff", accent) >= _contrast("#000000", accent) else "#0b1413"
    accent_2 = _ensure_contrast(_mix(accent, "#ffffff", 0.18), bg, 3.0)
    accent_3 = _mix(raw_accent, bg, 0.60)
    accent_bright = raw_accent

    if dark:
        glass_base = _mix(bg, "#ffffff", 0.065)
        glass_solid_base = _mix(bg, "#ffffff", 0.085)
        glass_hi_base = _mix(bg, "#ffffff", 0.11)
        glass = _rgba(glass_base, 0.66)
        glass_solid = _rgba(glass_solid_base, 0.94)
        glass_hi = _rgba(glass_hi_base, 0.74)
        shine = "inset 0 1px 0 rgba(255,255,255,0.09), inset 0 0 0 1px rgba(255,255,255,0.06)"
        shadow_sm = "0 1px 2px rgba(0,0,0,0.42), 0 1px 1px rgba(0,0,0,0.28)"
        shadow_md = "0 18px 44px -16px rgba(0,0,0,0.60), 0 3px 12px -2px rgba(0,0,0,0.42)"
        bg_2 = _mix(bg, raw_accent, 0.14)
        glow_1 = _mix(bg, raw_heading, 0.10)
        glow_2 = _mix(bg, raw_accent, 0.22)
        ok = "#58c98a"
        err = "#f0765b"
    else:
        glass_base = _mix(bg, "#ffffff", 0.52)
        glass_solid_base = _mix(bg, "#ffffff", 0.64)
        glass_hi_base = _mix(bg, "#ffffff", 0.44)
        glass = _rgba(glass_base, 0.62)
        glass_solid = _rgba(glass_solid_base, 0.94)
        glass_hi = _rgba(glass_hi_base, 0.74)
        shine = "inset 0 1px 0 rgba(255,255,255,0.84), inset 0 0 0 1px rgba(255,255,255,0.38)"
        shadow_sm = f"0 1px 2px {_rgba('#1c3c38', 0.07)}, 0 1px 1px {_rgba('#1c3c38', 0.04)}"
        shadow_md = f"0 14px 34px -16px {_rgba('#163a36', 0.24)}, 0 3px 12px -4px {_rgba('#163a36', 0.10)}"
        bg_2 = _mix(bg, raw_accent, 0.07)
        glow_1 = _mix(bg, raw_accent, 0.17)
        glow_2 = _mix(bg, raw_heading, 0.12)
        ok = _ensure_contrast("#2a8a56", bg, 3.8)
        err = _ensure_contrast("#c0492f", bg, 3.8)

    iris = f"linear-gradient(115deg, {accent_3}, {accent_2}, {accent}, {heading}, {accent_2})"
    iris_soft = (
        "linear-gradient(115deg, "
        f"{_rgba(accent_3, 0.5)}, {_rgba(accent_2, 0.55)}, {_rgba(accent, 0.5)}, "
        f"{_rgba(heading, 0.4)}, {_rgba(accent_2, 0.5)})"
    )

    tokens = {
        "bg": bg.upper(),
        "bg-2": bg_2.upper(),
        "ink": ink.upper(),
        "ink-soft": ink_soft.upper(),
        "ink-faint": ink_faint.upper(),
        "line": _rgba(ink, 0.14),
        "line-strong": _rgba(ink, 0.25),
        "glass": glass,
        "glass-solid": glass_solid,
        "glass-hi": glass_hi,
        "shadow-sm": shadow_sm,
        "shadow-md": shadow_md,
        "shine": shine,
        "accent": accent.upper(),
        "accent-2": accent_2.upper(),
        "accent-3": accent_3.upper(),
        "accent-bright": accent_bright.upper(),
        "accent-ink": accent_ink.upper(),
        "heading": heading.upper(),
        "muted": muted.upper(),
        "ok": ok.upper(),
        "err": err.upper(),
        "glow-1": glow_1.upper(),
        "glow-2": glow_2.upper(),
        "iris": iris,
        "iris-soft": iris_soft,
    }
    return tokens, dark


def tokens_css(tokens: dict[str, str]) -> str:
    return ":root{" + ";".join(f"--{k}:{v}" for k, v in tokens.items()) + ";}"


# --------------------------------------------------------------------------- #
#  Markdown excerpt helpers                                                   #
# --------------------------------------------------------------------------- #

def split_blocks(md: str) -> list[str]:
    """Split Markdown into blank-line-separated blocks, keeping fences whole."""
    lines = (md or "").splitlines()
    out: list[str] = []
    cur: list[str] = []
    fence = False
    for ln in lines:
        if ln.strip().startswith("```"):
            fence = not fence
        if not fence and not ln.strip() and cur:
            out.append("\n".join(cur).strip())
            cur = []
        else:
            cur.append(ln)
    if cur:
        out.append("\n".join(cur).strip())
    return [b for b in out if b]


def _norm_title(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def strip_leading_heading(md: str, title: str) -> str:
    lines = md.lstrip("\n").splitlines()
    if lines:
        m = re.match(r"^#{1,6}\s+(.*)$", lines[0].strip())
        if m:
            heading_text = m.group(1).strip()
            if _norm_title(heading_text) == _norm_title(title) or _norm_title(heading_text) in _norm_title(title):
                lines = lines[1:]
                while lines and not lines[0].strip():
                    lines.pop(0)
                return "\n".join(lines)
    return md


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return slug[:52].strip("-") or "section"


def find_struct_node(nodes: list[dict], title: str) -> dict | None:
    for n in nodes:
        if n.get("type") == "section":
            continue
        if (n.get("title") or "") == title:
            return n
    return None


def load_book(prefix: str) -> dict:
    candidates = [p for p in BOOKS_DIR.glob(prefix + "*.json")
                  if not p.name.endswith(".usedimages.json")]
    if not candidates:
        raise FileNotFoundError(f"no book file matching {prefix}*.json in {BOOKS_DIR}")
    return json.loads(candidates[0].read_text(encoding="utf-8"))


def build_sample_tree(real_nodes: list[dict], specs: list[dict]) -> list[dict]:
    out: list[dict] = []
    for spec in specs:
        real = find_struct_node(real_nodes, spec["title"])
        if real is None:
            raise KeyError(f"could not find structural node {spec['title']!r}")
        node = {
            "type": real.get("type") or "subheading",
            "title": real.get("title") or spec["title"],
            "children": [],
            "section_markdown": None,
            "section_title": None,
            "section_html": None,
        }
        if "blocks" in spec:
            real_section = next(
                (c for c in (real.get("children") or []) if c.get("type") == "section"),
                None,
            )
            if real_section is None:
                raise KeyError(f"no section child under {spec['title']!r}")
            blocks = split_blocks(real_section.get("content") or "")
            selected = [blocks[i] for i in spec["blocks"] if 0 <= i < len(blocks)]
            md = "\n\n".join(selected)
            md = strip_leading_heading(md, spec["title"])
            node["section_markdown"] = md
            node["section_title"] = real_section.get("title") or (spec["title"] + " — Content")
        if spec.get("children"):
            node["children"] = build_sample_tree(real.get("children") or [], spec["children"])
        out.append(node)
    return out


def annotate_tree(nodes: list[dict], depth: int = 1) -> None:
    used: set[str] = set()

    def uniq(base: str) -> str:
        candidate = base
        n = 2
        while candidate in used:
            candidate = f"{base}-{n}"
            n += 1
        used.add(candidate)
        return candidate

    def walk(items: list[dict], level: int) -> None:
        for n in items:
            n["depth"] = level
            prefix = "chapter-" if n["type"] == "heading" else "topic-"
            n["anchor"] = uniq(prefix + slugify(n["title"]))
            if n.get("section_markdown") is not None:
                n["section_anchor"] = uniq("section-" + slugify(n["title"]))
            walk(n.get("children") or [], level + 1)

    walk(nodes, depth)


# --------------------------------------------------------------------------- #
#  Image handling — copy/resize selected book assets into the static site     #
# --------------------------------------------------------------------------- #

IMG_SRC_RE = re.compile(r'(<img\b[^>]*?\bsrc=")([^"]+)(")', re.IGNORECASE | re.DOTALL)


def _prepare_asset(src: Path, assets_dir: Path, filename: str) -> str:
    assets_dir.mkdir(parents=True, exist_ok=True)
    dest = assets_dir / filename
    if dest.exists():
        return filename
    if Image is None:
        shutil.copy2(src, dest)
        return filename
    try:
        im = Image.open(src)
        fmt = (im.format or "").upper()
        max_dim = 1100
        if max(im.size) > max_dim:
            im.thumbnail((max_dim, max_dim), Image.LANCZOS)
        if fmt == "JPEG":
            if im.mode not in ("RGB", "L"):
                im = im.convert("RGB")
            im.save(dest, "JPEG", quality=82, optimize=True, progressive=True)
        elif fmt == "PNG":
            im.save(dest, "PNG", optimize=True)
        elif fmt == "WEBP":
            im.save(dest, "WEBP", quality=82, method=6)
        else:
            shutil.copy2(src, dest)
    except Exception:
        shutil.copy2(src, dest)
    return filename


def rewrite_images(fragment: str, book_id: str, assets_dir: Path,
                   downloaded: dict[str, str]) -> str:
    def repl(m: re.Match) -> str:
        raw = html_lib.unescape(m.group(2))
        local_name: str | None = None
        if raw.startswith("/assets/"):
            parts = raw.split("?", 1)[0].strip("/").split("/")
            if len(parts) >= 3 and parts[1] == book_id:
                name = unquote(parts[2])
                src = BOOKS_DIR / "assets" / book_id / name
                if src.exists():
                    local_name = _prepare_asset(src, assets_dir, name)
        elif raw.startswith(("http://", "https://")):
            if raw in downloaded:
                local_name = downloaded[raw]
            else:
                try:
                    import requests
                    resp = requests.get(raw, timeout=(5, 20),
                                        headers={"User-Agent": "RextbooksPublishSample/1.0"})
                    if resp.ok and resp.content:
                        ctype = resp.headers.get("Content-Type", "").split(";")[0].strip().lower()
                        ext = {
                            "image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp",
                            "image/gif": ".gif", "image/svg+xml": ".svg",
                        }.get(ctype) or Path(raw.split("?", 1)[0]).suffix or ".jpg"
                        if not ext.startswith("."):
                            ext = "." + ext
                        name = f"remote-{len(downloaded) + 1}{ext}"
                        assets_dir.mkdir(parents=True, exist_ok=True)
                        tmp = assets_dir / ("_dl_" + name)
                        tmp.write_bytes(resp.content)
                        local_name = _prepare_asset(tmp, assets_dir, name)
                        tmp.unlink(missing_ok=True)
                        downloaded[raw] = local_name
                except Exception:
                    local_name = None
        if local_name:
            return m.group(1) + "assets/" + quote(local_name) + m.group(3)
        return m.group(0)

    return IMG_SRC_RE.sub(repl, fragment)


def render_sections(nodes: list[dict], book_id: str, assets_dir: Path,
                    downloaded: dict[str, str]) -> None:
    for n in nodes:
        md = n.get("section_markdown")
        if md is not None:
            html = rendering.render_markdown(md)
            html = rewrite_images(html, book_id, assets_dir, downloaded)
            n["section_html"] = html
        render_sections(n.get("children") or [], book_id, assets_dir, downloaded)


def iter_sections(nodes: list[dict], chain: tuple[str, ...] = ()):
    for n in nodes:
        crumb = " / ".join(chain + (n["title"],))
        if n.get("section_html") is not None:
            yield n, crumb
        yield from iter_sections(n.get("children") or [], chain + (n["title"],))


def plain_preview(text: str, limit: int = 150) -> str:
    blocks = split_blocks(text or "")
    candidate = ""
    for b in blocks:
        if b.startswith(("```", "> [!", "![")):
            continue
        if re.match(r"^#{1,6}\s", b):
            continue
        candidate = b
        break
    if not candidate and blocks:
        candidate = blocks[0]
    candidate = re.sub(r"```.*?```", " ", candidate, flags=re.S)
    candidate = re.sub(r"!\[[^\]]*\]\([^)]+\)", "", candidate)
    candidate = re.sub(r"[*_`>#]+", "", candidate)
    candidate = re.sub(r"\s+", " ", candidate).strip()
    if len(candidate) > limit:
        candidate = candidate[:limit].rsplit(" ", 1)[0].rstrip(",.;:") + "…"
    return candidate


# --------------------------------------------------------------------------- #
#  HTML templates                                                             #
# --------------------------------------------------------------------------- #

def esc(value) -> str:
    return html_lib.escape(str(value), quote=True)


def swatch_dots(colors: list[str]) -> str:
    return "".join(f'<i style="background:{esc(c)}"></i>' for c in colors)


def raw_palette_colors(palette: dict[str, str]) -> list[str]:
    return [palette["bg"], palette["heading"], palette["accent"], palette["text"], palette["muted"]]


def render_book_picker(books: list[dict], current_slug: str | None,
                       href_for, current_label: str | None = None) -> str:
    label = current_label
    if label is None:
        current = next((b for b in books if b["slug"] == current_slug), None)
        label = current["title"] if current else "All books"
    options = []
    for b in books:
        active = b["slug"] == current_slug
        options.append(
            f'<li class="book-picker-opt{" active" if active else ""}" role="option" '
            f'tabindex="-1" data-href="{esc(href_for(b["slug"]))}" '
            f'aria-selected="{str(active).lower()}">'
            f'<span class="bp-dot" style="background:{b["palette"]["roles"]["accent"]};"></span>'
            f'<span class="bp-title">{esc(b["title"])}</span>'
            f'<span class="bp-skin">{esc(b["palette"]["label"])}</span></li>'
        )
    return (
        '<div class="book-picker" data-book-picker>'
        '<button type="button" class="book-picker-btn" aria-haspopup="listbox" aria-expanded="false">'
        f'<span class="book-picker-label">{esc(label)}</span>'
        '<span class="book-picker-arrow" aria-hidden="true"></span></button>'
        '<ul class="book-picker-list" role="listbox" aria-label="Published books" hidden>'
        + "".join(options) +
        '</ul></div>'
    )


def render_topbar(home_href: str, picker_html: str, actions_html: str) -> str:
    return f'''<header class="topbar glass">
  <a class="brand" href="{esc(home_href)}" aria-label="Rextbooks published library">
    <span class="logo" aria-hidden="true"></span>
    <div class="brand-text">
      <span class="wordmark">Rextbooks</span>
      <span class="tagline">Published library</span>
    </div>
  </a>
  <div class="topbar-center">{picker_html}</div>
  <div class="topbar-actions">{actions_html}</div>
</header>'''


def render_outline(nodes: list[dict]) -> str:
    def render_node(node: dict) -> str:
        has_kids = bool(node.get("children")) or node.get("section_html") is not None
        if node["type"] == "section":
            title = "Content"
            kind = KIND_LABEL["section"]
            anchor = node["anchor"]
        else:
            title = node["title"]
            kind = KIND_LABEL.get(node["type"], "Heading")
            anchor = node["anchor"]
        if has_kids:
            chevron = ('<button type="button" class="b-chevron has-content" data-toggle '
                       'aria-expanded="true" title="Collapse">▸</button>')
        else:
            chevron = '<span class="b-chevron is-hidden" aria-hidden="true">▸</span>'
        child_html: list[str] = []
        if node.get("section_html") is not None:
            child_html.append(
                '<div class="block block-section">'
                '<div class="block-row">'
                '<span class="b-chevron is-hidden" aria-hidden="true">▸</span>'
                f'<a class="b-title" href="#{esc(node["section_anchor"])}" '
                f'title="{esc(node.get("section_title") or "Section content")}">Content</a>'
                '<span class="b-kind">Section</span>'
                '</div></div>'
            )
        child_html.extend(render_node(c) for c in (node.get("children") or []))
        out = (
            f'<div class="block block-{esc(node["type"])}">'
            '<div class="block-row">'
            f'{chevron}'
            f'<a class="b-title" href="#{esc(anchor)}">{esc(title)}</a>'
            f'<span class="b-kind">{esc(kind)}</span>'
            '</div>'
        )
        if child_html:
            out += '<div class="block-children">' + "".join(child_html) + '</div>'
        out += '</div>'
        return out

    return "".join(render_node(n) for n in nodes)


def render_reader(nodes: list[dict]) -> tuple[str, str, int, int]:
    parts: list[str] = []

    def render_topic(node: dict, depth: int, chain: tuple[str, ...]) -> str:
        tag = f"h{min(6, depth + 1)}"
        crumb = " / ".join(chain + (node["title"],))
        out = [f'<section class="reader-topic depth-{depth}">']
        out.append(
            f'<header class="topic-head" id="{esc(node["anchor"])}">'
            f'<{tag}>{esc(node["title"])}</{tag}></header>'
        )
        if node.get("section_html") is not None:
            out.append(
                f'<div class="section-card markdown-body" id="{esc(node["section_anchor"])}" '
                f'data-crumb="{esc(crumb)}" data-chapter="{esc(chain[0] if chain else "")}" '
                f'data-topic="{esc(node["title"])}">'
                f'{node["section_html"]}</div>'
            )
        if node.get("children"):
            out.append('<div class="nested-topics">')
            for child in node["children"]:
                out.append(render_topic(child, depth + 1, chain + (node["title"],)))
            out.append('</div>')
        out.append('</section>')
        return "".join(out)

    chapter_no = 0
    for node in nodes:
        if node["type"] == "heading":
            chapter_no += 1
            parts.append(
                f'<header class="chapter-head" id="{esc(node["anchor"])}">'
                f'<div class="chapter-kicker">Chapter {chapter_no}</div>'
                f'<h2>{esc(node["title"])}</h2></header>'
            )
            for child in node.get("children") or []:
                parts.append(render_topic(child, 2, (node["title"],)))
        else:
            parts.append(render_topic(node, 2, ()))

    crumbs = [crumb for _node, crumb in iter_sections(nodes)]
    first_crumb = crumbs[0] if crumbs else ""
    return "".join(parts), first_crumb, chapter_no, len(crumbs)


def book_page_html(*, title: str, author: str, blurb: str, slug: str,
                   palette_key: str, palette_label: str, palette: dict[str, str],
                   tokens: dict[str, str], dark: bool, topbar_html: str,
                   outline_html: str, outline_meta: str,
                   reader_html: str, first_crumb: str, chapters: int, sections: int) -> str:
    swatches = swatch_dots(raw_palette_colors(palette))
    return f'''<!DOCTYPE html>
<html lang="en" data-skin="{esc(palette_key)}" data-skin-dark="{str(dark).lower()}">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{esc(title)} · Rextbooks published edition</title>
  <meta name="description" content="{esc(blurb)}" />
  <meta name="theme-color" content="{esc(tokens["bg"])}" />
  <link rel="icon" type="image/svg+xml" href="../../assets/favicon.svg" />
  <link rel="stylesheet" href="../../assets/publish.css" />
  <style>{tokens_css(tokens)}</style>
</head>
<body class="book-page" data-book-slug="{esc(slug)}">
  <a class="skip-link" href="#reader">Skip to reading</a>
  <div class="app-bg" aria-hidden="true"><span class="blob b1"></span><span class="blob b2"></span><span class="blob b3"></span></div>

  {topbar_html}

  <main class="workspace book-workspace">
    <aside class="pane outline-pane glass" id="outline-pane" aria-label="Book outline">
      <div class="pane-header">
        <span class="pane-title">Outline</span>
        <div class="pane-header-actions">
          <button id="btn-expand-all" class="mini-btn" type="button" title="Expand all" aria-label="Expand all outline items">⤢</button>
          <button id="btn-collapse-all" class="mini-btn" type="button" title="Collapse all" aria-label="Collapse all outline items">⤡</button>
        </div>
      </div>
      <div class="outline-book">
        <div class="outline-book-title">{esc(title)}</div>
        <div class="outline-book-meta">{esc(outline_meta)}</div>
      </div>
      <nav class="tree published-tree" id="outline-tree" aria-label="Book sections">
        {outline_html}
      </nav>
    </aside>
    <div class="outline-scrim" id="outline-scrim"></div>

    <section class="pane reader-pane glass" id="reader-pane" aria-label="Book content">
      <div class="pane-header reader-topbar">
        <div class="reader-path" id="reader-path">{esc(first_crumb)}</div>
        <div class="pane-header-actions">
          <button class="mini-btn" id="btn-reader-top" type="button" title="Back to top" aria-label="Back to top">↑</button>
        </div>
      </div>
      <div class="reader-progress" aria-hidden="true"><span id="reader-progress-bar"></span></div>
      <div class="reader-scroll" id="reader" tabindex="-1">
        <article class="book-reader">
          <header class="book-hero">
            <div class="hero-kicker">Rextbooks · Published edition</div>
            <h1>{esc(title)}</h1>
            <p class="hero-blurb">{esc(blurb)}</p>
            <div class="hero-meta">
              <span class="hero-author">by {esc(author)}</span>
              <span class="meta-chip accent">{chapters} chapter{'s' if chapters != 1 else ''}</span>
              <span class="meta-chip">{sections} section{'s' if sections != 1 else ''}</span>
              <span class="meta-chip">Sample excerpt</span>
              <span class="skin-chip" title="Colour skin baked into this book at publish time"><span class="skin-dots">{swatches}</span>{esc(palette_label)} skin</span>
            </div>
          </header>
          {reader_html}
          <footer class="reader-footer">
            <strong>Rextbooks</strong> · published sample excerpt · this page carries the <strong>{esc(palette_label)}</strong> colour skin baked from its export palette.<br />
            Diagrams, callouts and structured blocks are rendered from the book’s own Markdown.
          </footer>
        </article>
      </div>
    </section>
  </main>

  <script src="../../assets/publish.js"></script>
</body>
</html>
'''


def library_page_html(books_meta: list[dict], tokens: dict[str, str], dark: bool) -> str:
    picker = render_book_picker(books_meta, None, lambda slug: f"books/{slug}/index.html", "All books")
    actions = (
        f'<span class="skin-chip"><span class="skin-dots">{swatch_dots(["#fefbf3", "#3a6e71", "#79b4b7", "#2e2e2e", "#9d9d9d"])}</span>Rextbooks skin</span>'
        f'<a class="btn ghost" href="#library-grid">Browse</a>'
    )
    topbar = render_topbar("index.html", picker, actions)
    cards = []
    for meta in books_meta:
        t = meta["_tokens"]
        pal = meta["palette"]
        swatches = swatch_dots(raw_palette_colors(pal["roles"]))
        card_style = ";".join([
            f"--card-bg:{t['bg']}",
            f"--card-ink:{t['ink']}",
            f"--card-soft:{t['ink-soft']}",
            f"--card-faint:{t['ink-faint']}",
            f"--card-heading:{t['heading']}",
            f"--card-accent:{t['accent']}",
            f"--card-accent-ink:{t['accent-ink']}",
            f"--card-accent-2:{t['accent-2']}",
            f"--card-line:{t['line-strong']}",
        ])
        cards.append(
            f'<a class="library-card" href="books/{esc(meta["slug"])}/index.html" style="{esc(card_style)}">'
            f'<div class="card-top"><span class="card-swatches">{swatches}</span>'
            f'<span class="card-skin">{esc(pal["label"])} skin</span></div>'
            f'<h2 class="card-title">{esc(meta["title"])}</h2>'
            f'<p class="card-blurb">{esc(meta["blurb"])}</p>'
            f'<div class="card-preview"><strong>{esc(meta["preview_heading"])}</strong>'
            f'<span>{esc(meta["preview"])}</span></div>'
            f'<div class="card-foot"><span>{meta["chapters"]} chapter{"s" if meta["chapters"] != 1 else ""} · '
            f'{meta["sections"]} section{"s" if meta["sections"] != 1 else ""}</span>'
            f'<span class="card-cta">Read book →</span></div></a>'
        )
    return f'''<!DOCTYPE html>
<html lang="en" data-skin="popular" data-skin-dark="{str(dark).lower()}">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Rextbooks · Published library (sample)</title>
  <meta name="description" content="A sample of Rextbooks' published-book skin." />
  <meta name="theme-color" content="{esc(tokens["bg"])}" />
  <link rel="icon" type="image/svg+xml" href="assets/favicon.svg" />
  <link rel="stylesheet" href="assets/publish.css" />
  <style>{tokens_css(tokens)}</style>
</head>
<body class="library-page">
  <div class="app-bg" aria-hidden="true"><span class="blob b1"></span><span class="blob b2"></span><span class="blob b3"></span></div>

  {topbar}

  <main class="library-scroll" id="library-scroll">
    <div class="library-wrap">
      <section class="library-hero">
        <div class="hero-kicker">Rextbooks · Published library</div>
        <h1>Textbooks, published as living pages.</h1>
        <p>The same glassy Rextbooks feel you know from the editor — without the AI assistant — rebuilt as a fast, interactive static book for GitHub Pages. Each book keeps its own baked colour skin: switch books from the topbar and the whole page changes with it.</p>
        <div class="library-notes">
          <span class="meta-chip accent">{len(books_meta)} sample books</span>
          <span class="meta-chip">Colour skin baked per book</span>
          <span class="meta-chip">Collapsible outline &amp; scroll linking</span>
          <span class="meta-chip">Callouts · Structured blocks · Diagrams</span>
          <span class="meta-chip">Static HTML · GitHub Pages ready</span>
        </div>
      </section>

      <section class="library-grid" id="library-grid" aria-label="Published books">
        {"".join(cards)}
      </section>

      <p class="library-footer">Prototype generated by <code>experiments/publish-sample/build.py</code> from partial excerpts of real books. Every page is self-contained — shared CSS and JS plus each book's own images — so the same output can be committed to a <code>/docs</code> folder and served by GitHub Pages.</p>
    </div>
  </main>

  <script src="assets/publish.js"></script>
</body>
</html>
'''


# --------------------------------------------------------------------------- #
#  Build                                                                      #
# --------------------------------------------------------------------------- #

def build() -> None:
    author = (config.get_author() or "Rextbooks").strip()
    if HERE.joinpath("site").exists():
        shutil.rmtree(SITE_DIR)
    (SITE_DIR / "assets").mkdir(parents=True)
    shutil.copy2(SKIN_DIR / "publish.css", SITE_DIR / "assets" / "publish.css")
    shutil.copy2(SKIN_DIR / "publish.js", SITE_DIR / "assets" / "publish.js")
    favicon = ROOT / "static" / "favicon.svg"
    if favicon.exists():
        shutil.copy2(favicon, SITE_DIR / "assets" / "favicon.svg")

    books_meta: list[dict] = []
    for spec in SAMPLE_BOOKS:
        raw_book = load_book(spec["prefix"])
        book_id = raw_book.get("id") or ""
        palette_key = spec["palette"]
        palette = palettes.PALETTES.get(palette_key)
        if palette is None:
            raise KeyError(f"unknown palette {palette_key!r}")
        tokens, dark = skin_tokens(palette)
        slug = spec["slug"]
        title = raw_book.get("title") or spec.get("title") or slug.replace("-", " ").title()
        topic = raw_book.get("topic") or title
        blurb = spec.get("blurb") or config.format_blurb(topic)

        tree = build_sample_tree(raw_book.get("nodes") or [], spec["chapters"])
        annotate_tree(tree)
        assets_dir = SITE_DIR / "books" / slug / "assets"
        render_sections(tree, book_id, assets_dir, {})

        # meta for the book picker / library cards
        section_items = list(iter_sections(tree))
        chapters = sum(1 for n in tree if n["type"] == "heading")
        section_count = len(section_items)
        preview_heading = section_items[0][0]["title"] if section_items else title
        preview_text = plain_preview(section_items[0][0]["section_markdown"] or "") if section_items else blurb
        meta = {
            "slug": slug,
            "title": title,
            "topic": topic,
            "author": author,
            "blurb": blurb,
            "path": f"books/{slug}/index.html",
            "palette": {
                "key": palette_key,
                "label": palette["label"],
                "roles": {role: palette[role] for role in ("bg", "text", "heading", "accent", "muted")},
            },
            "chapters": chapters,
            "sections": section_count,
            "excerpt": True,
            "preview_heading": preview_heading,
            "preview": preview_text,
            "_tokens": tokens,
            "_dark": dark,
            "_raw_book": raw_book,
            "_tree": tree,
        }
        books_meta.append(meta)

    # Write book pages (needs the full book list for the topbar picker).
    public_meta: list[dict] = []
    for meta in books_meta:
        slug = meta["slug"]
        tree = meta["_tree"]
        tokens = meta["_tokens"]
        dark = meta["_dark"]
        raw_book = meta["_raw_book"]
        palette = palettes.PALETTES[meta["palette"]["key"]]

        picker = render_book_picker(
            books_meta,
            slug,
            lambda target_slug: f"../{target_slug}/index.html",
        )
        swatches = swatch_dots(raw_palette_colors(palette))
        actions = (
            '<a class="btn ghost" href="../../index.html">Library</a>'
            f'<span class="skin-chip" title="The colour skin baked into this book at publish time">'
            f'<span class="skin-dots">{swatches}</span>{esc(meta["palette"]["label"])} skin</span>'
            '<button class="mini-btn outline-toggle" id="outline-toggle" type="button" '
            'aria-label="Open outline" aria-expanded="false" aria-controls="outline-pane">☰</button>'
        )
        topbar = render_topbar("../../index.html", picker, actions)
        outline_html = render_outline(tree)
        reader_html, first_crumb, chapters, sections = render_reader(tree)
        outline_meta = f"by {meta['author']} · sample excerpt · {chapters} chapter{'s' if chapters != 1 else ''}"
        page = book_page_html(
            title=meta["title"], author=meta["author"], blurb=meta["blurb"], slug=slug,
            palette_key=meta["palette"]["key"], palette_label=meta["palette"]["label"],
            palette=palette, tokens=tokens, dark=dark,
            topbar_html=topbar, outline_html=outline_html, outline_meta=outline_meta,
            reader_html=reader_html, first_crumb=first_crumb,
            chapters=chapters, sections=sections,
        )
        out_path = SITE_DIR / "books" / slug / "index.html"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(page, encoding="utf-8")

        # strip internal build-only keys from the public manifest entry
        public_meta.append({
            "slug": meta["slug"], "title": meta["title"], "topic": meta["topic"],
            "author": meta["author"], "blurb": meta["blurb"], "path": meta["path"],
            "palette": meta["palette"], "chapters": chapters, "sections": sections,
            "excerpt": True,
        })

    manifest = {
        "generatedAt": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "site": "Rextbooks · Published sample",
        "books": public_meta,
    }
    (SITE_DIR / "books.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
                                          encoding="utf-8")

    # Library page uses the Rextbooks-ish default skin (same palette as the app's
    # default export), while each card previews its own book skin.
    library_tokens, library_dark = skin_tokens(palettes.PALETTES["popular"])
    index_html = library_page_html(books_meta, library_tokens, library_dark)
    (SITE_DIR / "index.html").write_text(index_html, encoding="utf-8")

    print(f"Built sample published site -> {SITE_DIR}")
    print(f"  books: {len(books_meta)}")
    for meta in books_meta:
        print(f"  - {meta['slug']}: {meta['chapters']} chapter(s), {meta['sections']} section(s), "
              f"palette={meta['palette']['key']} ({meta['palette']['label']})")
    total = sum(p.stat().st_size for p in SITE_DIR.rglob("*") if p.is_file())
    print(f"  total size: {total / 1024:.0f} KB")


if __name__ == "__main__":
    build()
