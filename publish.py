"""Publish a book as a static site into a GitHub Pages repository.

The published site keeps the Rextbooks look (glass chrome, custom book picker,
collapsible outline tree, themed Mermaid/Vega diagrams) without the AI dock.
Each book is rendered to its own folder with its colour skin baked into inline
CSS variables; a shared library page and manifest tie the books together.

Publishing is deliberately incremental and non-destructive: one commit updates
only the shared skin/manifest/library files plus the target book's own folder,
using GitHub's Git Data API with ``base_tree`` so every other published book is
preserved. A slug rename removes only the old folder for that same book; a slug
owned by a different book is rejected.

Configuration comes from environment variables (or a local ``.env``):

    REXTBOOKS_PUBLISH_GITHUB_TOKEN    fine-grained PAT, Contents: read & write
    REXTBOOKS_PUBLISH_GITHUB_REPO     owner/repository
    REXTBOOKS_PUBLISH_GITHUB_BRANCH   branch Pages serves (default: main)
    REXTBOOKS_PUBLISH_GITHUB_PATH     folder Pages serves (default: docs)
    REXTBOOKS_PUBLISH_BASE_URL        optional public site URL override
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import html as html_lib
import json
import os
import re
import time
from pathlib import Path
from urllib.parse import quote, unquote

import requests
from werkzeug.utils import secure_filename

import config
import palettes
import rendering
import store

# --------------------------------------------------------------------------- #
#  Configuration                                                              #
# --------------------------------------------------------------------------- #

ENV_TOKEN = "REXTBOOKS_PUBLISH_GITHUB_TOKEN"
ENV_REPO = "REXTBOOKS_PUBLISH_GITHUB_REPO"
ENV_BRANCH = "REXTBOOKS_PUBLISH_GITHUB_BRANCH"
ENV_PATH = "REXTBOOKS_PUBLISH_GITHUB_PATH"
ENV_BASE_URL = "REXTBOOKS_PUBLISH_BASE_URL"
ENV_API_BASE = "REXTBOOKS_PUBLISH_GITHUB_API"   # override for testing/staging

DEFAULT_BRANCH = "main"
DEFAULT_PATH = "docs"
DEFAULT_API_BASE = "https://api.github.com"
DEFAULT_PALETTE_KEY = "popular"

ROOT = Path(__file__).resolve().parent
SKIN_DIR = ROOT / "static" / "publish"
FAVICON_PATH = ROOT / "static" / "favicon.svg"
BOOKS_DIR = Path(config.BOOKS_DIR)

KIND_LABEL = {"heading": "Heading", "subheading": "Subheading", "section": "Section"}
_HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")
_REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_BRANCH_RE = re.compile(r"^[A-Za-z0-9._/-]+$")
_PATH_SEG_RE = re.compile(r"^[A-Za-z0-9._-]+$")


class PublishError(Exception):
    """A user-facing publishing failure (status is the HTTP status to use)."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


class GitHubApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


class NonFastForwardError(Exception):
    """The branch moved while we were building a commit — safe to retry."""


def _clean_env(name: str) -> str:
    return (os.environ.get(name) or "").strip()


def _normalize_publish_path(raw: str | None) -> str:
    if raw is None:
        return DEFAULT_PATH
    text = raw.strip().replace("\\", "/").strip("/")
    if not text:
        return ""
    parts = [p for p in text.split("/") if p]
    for part in parts:
        if part in (".", "..") or not _PATH_SEG_RE.match(part):
            raise ValueError("publish path contains an invalid segment")
    return "/".join(parts)


def _derive_pages_url(repo: str) -> str:
    owner, _, name = repo.partition("/")
    if not owner or not name:
        return ""
    if name.lower() == f"{owner.lower()}.github.io":
        return f"https://{owner}.github.io"
    return f"https://{owner}.github.io/{name}"


def publish_settings() -> dict:
    """Resolve the publishing target from environment variables."""
    token = _clean_env(ENV_TOKEN)
    repo = _clean_env(ENV_REPO)
    branch = _clean_env(ENV_BRANCH) or DEFAULT_BRANCH
    path_raw = os.environ.get(ENV_PATH)
    api_base = (_clean_env(ENV_API_BASE) or DEFAULT_API_BASE).rstrip("/")
    base_url = _clean_env(ENV_BASE_URL).rstrip("/")
    missing: list[str] = []
    try:
        path = _normalize_publish_path(path_raw)
    except ValueError:
        path = DEFAULT_PATH
        missing.append(f"{ENV_PATH} contains an invalid path")
    if not token:
        missing.append(f"{ENV_TOKEN} is not set")
    if not repo:
        missing.append(f"{ENV_REPO} is not set")
    elif not _REPO_RE.match(repo):
        missing.append(f"{ENV_REPO} must be in owner/repository form")
    if not branch or not _BRANCH_RE.match(branch) or ".." in branch:
        branch = DEFAULT_BRANCH
        missing.append(f"{ENV_BRANCH} is not a valid branch name")
    if not base_url and _REPO_RE.match(repo):
        base_url = _derive_pages_url(repo)
    return {
        "configured": not missing,
        "missing": missing,
        "token": token,
        "repo": repo,
        "branch": branch,
        "path": path,
        "baseUrl": base_url,
        "apiBase": api_base,
    }


def public_status(admin: bool) -> dict:
    """Browser-safe publishing status (never includes the token)."""
    s = publish_settings()
    return {
        "configured": s["configured"],
        "admin": bool(admin),
        "repo": s["repo"],
        "branch": s["branch"],
        "path": s["path"],
        "baseUrl": s["baseUrl"],
        "missing": s["missing"],
    }


def _published_url(base_url: str, slug: str) -> str:
    if base_url:
        return f"{base_url.rstrip('/')}/books/{quote(slug)}/"
    return f"/books/{quote(slug)}/"


def normalize_slug(raw: str | None, fallback: str = "book") -> str:
    text = (raw or "").strip().lower()
    text = re.sub(r"[^a-z0-9]+", "-", text)
    text = re.sub(r"-{2,}", "-", text).strip("-")[:64].strip("-")
    if not text:
        text = re.sub(r"[^a-z0-9]+", "-", (fallback or "book").lower()).strip("-")[:64].strip("-")
    if not text:
        raise PublishError("Enter a web address (slug) using letters, numbers and hyphens.")
    return text


def default_slug(book: dict) -> str:
    title = book.get("title") or book.get("topic") or "book"
    bid = re.sub(r"[^a-z0-9]", "", str(book.get("id") or "").lower())[:6]
    fallback = f"book-{bid}" if bid else "book"
    return normalize_slug(title, fallback=fallback)


def palette_snapshot(key: str | None) -> dict:
    """Capture a palette's roles at publish time so later edits/deletions to
    the palette can't silently change an already-published book."""
    key = (key or "").strip() or DEFAULT_PALETTE_KEY
    allp = palettes.all_palettes()
    if key not in allp:
        raise PublishError("Unknown colour palette — pick another skin and try again.", 400)
    p = allp[key]
    roles: dict[str, str] = {}
    for role in palettes.ROLES:
        value = str(p.get(role) or "").strip()
        if not _HEX.match(value):
            raise PublishError(f'Palette "{key}" has an invalid {role} colour.', 400)
        roles[role] = value.upper()
    return {
        "key": key,
        "label": str(p.get("label") or key)[:40],
        "roles": roles,
    }


def _normalized_palette(raw) -> dict:
    """Normalize any manifest palette object, filling gaps from the default."""
    pal = raw if isinstance(raw, dict) else {}
    roles_raw = pal.get("roles") if isinstance(pal.get("roles"), dict) else pal
    fallback = palettes.PALETTES[DEFAULT_PALETTE_KEY]
    roles: dict[str, str] = {}
    for role in palettes.ROLES:
        value = str((roles_raw or {}).get(role) or "")
        roles[role] = value.upper() if _HEX.match(value) else fallback[role].upper()
    return {
        "key": str(pal.get("key") or DEFAULT_PALETTE_KEY),
        "label": str(pal.get("label") or pal.get("key") or fallback["label"])[:40],
        "roles": roles,
    }


def _utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


# --------------------------------------------------------------------------- #
#  Colour helpers (same skin-token algorithm as the design sample)            #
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
        glass = _rgba(_mix(bg, "#ffffff", 0.065), 0.66)
        glass_solid = _rgba(_mix(bg, "#ffffff", 0.085), 0.94)
        glass_hi = _rgba(_mix(bg, "#ffffff", 0.11), 0.74)
        shine = "inset 0 1px 0 rgba(255,255,255,0.09), inset 0 0 0 1px rgba(255,255,255,0.06)"
        shadow_sm = "0 1px 2px rgba(0,0,0,0.42), 0 1px 1px rgba(0,0,0,0.28)"
        shadow_md = "0 18px 44px -16px rgba(0,0,0,0.60), 0 3px 12px -2px rgba(0,0,0,0.42)"
        bg_2 = _mix(bg, raw_accent, 0.14)
        glow_1 = _mix(bg, raw_heading, 0.10)
        glow_2 = _mix(bg, raw_accent, 0.22)
        ok = "#58c98a"
        err = "#f0765b"
    else:
        glass = _rgba(_mix(bg, "#ffffff", 0.52), 0.62)
        glass_solid = _rgba(_mix(bg, "#ffffff", 0.64), 0.94)
        glass_hi = _rgba(_mix(bg, "#ffffff", 0.44), 0.74)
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
#  Markdown / tree helpers                                                    #
# --------------------------------------------------------------------------- #

def split_blocks(md: str) -> list[str]:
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


def _build_book_tree(book: dict) -> list[dict]:
    def convert(nodes) -> list[dict]:
        out: list[dict] = []
        for raw in nodes or []:
            if not isinstance(raw, dict):
                continue
            typ = raw.get("type")
            if typ == "section":
                continue
            if typ not in ("heading", "subheading"):
                typ = "subheading"
            node = {
                "type": typ,
                "title": raw.get("title") or "Untitled",
                "children": [],
                "section_markdown": None,
                "section_title": None,
                "section_html": None,
            }
            sections = [c for c in (raw.get("children") or []) if isinstance(c, dict) and c.get("type") == "section"]
            parts: list[str] = []
            for sec in sections:
                md = (sec.get("content") or "").strip()
                if not md:
                    continue
                md = strip_leading_heading(md, node["title"])
                parts.append(md)
                if node["section_title"] is None:
                    node["section_title"] = sec.get("title") or (node["title"] + " — Content")
            if parts:
                node["section_markdown"] = "\n\n".join(parts)
            node["children"] = convert([c for c in (raw.get("children") or [])
                                        if isinstance(c, dict) and c.get("type") != "section"])
            out.append(node)
        return out
    return convert(book.get("nodes") or [])


def _annotate_tree(nodes: list[dict]) -> None:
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

    walk(nodes, 1)


def _walk_sections(nodes: list[dict], chain: tuple[str, ...] = ()):
    for n in nodes:
        crumb_chain = chain + (n["title"],)
        if n.get("section_html") is not None:
            yield n, " / ".join(crumb_chain)
        yield from _walk_sections(n.get("children") or [], crumb_chain)


# --------------------------------------------------------------------------- #
#  Image handling — copy/download images into the published book folder       #
# --------------------------------------------------------------------------- #

IMG_SRC_RE = re.compile(r'(<img\b[^>]*?\bsrc=")([^"]+)(")', re.IGNORECASE | re.DOTALL)
_EXT_BY_CTYPE = {
    "image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp",
    "image/gif": ".gif", "image/svg+xml": ".svg", "image/avif": ".avif",
}


def _store_asset(data: bytes, preferred_name: str, assets: dict[str, bytes]) -> str:
    name = secure_filename(preferred_name or "") or "image"
    if "." not in name:
        name += ".jpg"
    stem, dot, ext = name.rpartition(".")
    if not stem:
        name = "image." + (ext or "jpg")
        stem, dot, ext = "image", ".", name.rsplit(".", 1)[1]
    candidate = name
    n = 2
    while candidate in assets and assets[candidate] != data:
        candidate = f"{stem}-{n}{dot}{ext}"
        n += 1
    assets[candidate] = data
    return candidate


def _optimise_image(raw: bytes, preferred_name: str) -> tuple[bytes, str]:
    """Resize/re-encode one image for the static site.

    Photos and opaque PNGs (often multi-megabyte screenshots saved as PNG) are
    encoded as JPEG — far smaller and much faster than PNG ``optimize=True``,
    which can take several seconds per image. Transparent PNGs keep their alpha
    and stay PNG. Returns the (possibly unchanged) bytes and filename; never
    raises (a bad image is published untouched rather than failing the book).
    """
    try:
        from io import BytesIO
        from PIL import Image
    except Exception:
        return raw, preferred_name
    try:
        im = Image.open(BytesIO(raw))
        fmt = (im.format or "").upper()
        if fmt not in ("JPEG", "PNG"):
            return raw, preferred_name
        im.load()
        w, h = im.size
        scale = 1800 / max(w, h)
        if scale < 1:
            im = im.resize((max(1, round(w * scale)), max(1, round(h * scale))), Image.LANCZOS)
        opaque = im.mode in ("RGB", "L")
        if not opaque and fmt == "PNG":
            if "A" in im.getbands():
                opaque = im.getchannel("A").getextrema()[0] >= 255
            else:
                opaque = "transparency" not in im.info
        buf = BytesIO()
        name = preferred_name
        if fmt == "JPEG" or (fmt == "PNG" and opaque):
            if im.mode not in ("RGB", "L"):
                im = im.convert("RGB")
            im.save(buf, "JPEG", quality=85, optimize=True, progressive=True)
            out = buf.getvalue()
            if fmt == "PNG":
                name = (Path(preferred_name).stem or "image") + ".jpg"
        else:
            im.save(buf, "PNG", compress_level=6)
            out = buf.getvalue()
        if len(out) < len(raw):
            return out, name
        return raw, preferred_name
    except Exception:
        return raw, preferred_name


def _rewrite_section_images(fragment: str, book_id: str, assets: dict[str, bytes],
                            remote_cache: dict[str, str | None]) -> str:
    def repl(m: re.Match) -> str:
        raw = html_lib.unescape(m.group(2))
        local_name: str | None = None
        if raw.startswith("/assets/"):
            parts = raw.split("?", 1)[0].strip("/").split("/")
            if len(parts) >= 3 and parts[1] == book_id:
                name = unquote(parts[2])
                folder = store.assets_dir(book_id)
                src = folder / Path(name).name
                try:
                    if (str(src.resolve()).startswith(str(folder.resolve())) and src.is_file()):
                        data, asset_name = _optimise_image(src.read_bytes(), src.name)
                        local_name = _store_asset(data, asset_name, assets)
                except OSError:
                    local_name = None
        elif raw.startswith(("http://", "https://")):
            if raw in remote_cache:
                local_name = remote_cache[raw]
            else:
                try:
                    resp = requests.get(raw, timeout=(5, 20),
                                        headers={"User-Agent": "Rextbooks-Publisher/1.0"})
                    if resp.ok and resp.content:
                        ctype = resp.headers.get("Content-Type", "").split(";")[0].strip().lower()
                        base = Path(unquote(raw.split("?", 1)[0])).name or "image"
                        ext = _EXT_BY_CTYPE.get(ctype) or Path(base).suffix or ".jpg"
                        if not ext.startswith("."):
                            ext = "." + ext
                        preferred = base if base.lower().endswith(ext.lower()) else f"{Path(base).stem or 'image'}{ext}"
                        data, asset_name = _optimise_image(resp.content, preferred)
                        local_name = _store_asset(data, asset_name, assets)
                    else:
                        local_name = None
                except Exception:
                    local_name = None
                remote_cache[raw] = local_name
        if local_name:
            return m.group(1) + "assets/" + quote(local_name) + m.group(3)
        return m.group(0)

    return IMG_SRC_RE.sub(repl, fragment)


def _render_sections(nodes: list[dict], book_id: str, assets: dict[str, bytes],
                     remote_cache: dict[str, str | None]) -> None:
    for n in nodes:
        md = n.get("section_markdown")
        if md is not None:
            html = rendering.render_markdown(md)
            html = _rewrite_section_images(html, book_id, assets, remote_cache)
            n["section_html"] = html
        _render_sections(n.get("children") or [], book_id, assets, remote_cache)


# --------------------------------------------------------------------------- #
#  HTML templates (shared skin assets are in static/publish/publish.{css,js}) #
# --------------------------------------------------------------------------- #

def esc(value) -> str:
    return html_lib.escape(str(value), quote=True)


def _raw_palette_colors(palette: dict) -> list[str]:
    return [palette["bg"], palette["heading"], palette["accent"], palette["text"], palette["muted"]]


def _swatch_dots(colors: list[str]) -> str:
    return "".join(f'<i style="background:{esc(c)}"></i>' for c in colors)


def _render_book_picker(books: list[dict], current_slug: str | None, href_for,
                        current_label: str | None = None) -> str:
    label = current_label
    if label is None:
        current = next((b for b in books if b.get("slug") == current_slug), None)
        label = current.get("title") if current else "All books"
    options = []
    for b in books:
        pal = _normalized_palette(b.get("palette"))
        active = b.get("slug") == current_slug
        options.append(
            f'<li class="book-picker-opt{" active" if active else ""}" role="option" '
            f'tabindex="-1" data-href="{esc(href_for(b.get("slug") or ""))}" '
            f'aria-selected="{str(active).lower()}">'
            f'<span class="bp-dot" style="background:{pal["roles"]["accent"]};"></span>'
            f'<span class="bp-title">{esc(b.get("title") or "Untitled")}</span>'
            f'<span class="bp-skin">{esc(pal["label"])}</span></li>'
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


def _render_topbar(home_href: str, picker_html: str, actions_html: str) -> str:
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


def _render_outline(nodes: list[dict]) -> str:
    def render_node(node: dict) -> str:
        has_kids = bool(node.get("children")) or node.get("section_html") is not None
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


def _render_reader(nodes: list[dict]) -> tuple[str, str, int, int]:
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
            if node.get("section_html") is not None:
                crumb = node["title"]
                parts.append(
                    f'<div class="section-card markdown-body" id="{esc(node["section_anchor"])}" '
                    f'data-crumb="{esc(crumb)}" data-chapter="{esc(node["title"])}" '
                    f'data-topic="{esc(node["title"])}">'
                    f'{node["section_html"]}</div>'
                )
            for child in node.get("children") or []:
                parts.append(render_topic(child, 2, (node["title"],)))
        else:
            parts.append(render_topic(node, 2, ()))

    crumbs = [crumb for _node, crumb in _walk_sections(nodes)]
    first_crumb = crumbs[0] if crumbs else ""
    chapter_count = sum(1 for n in nodes if n["type"] == "heading")
    return "".join(parts), first_crumb, chapter_count, len(crumbs)


def _book_page_html(*, title: str, author: str, blurb: str, slug: str,
                    palette_key: str, palette_label: str, palette_roles: dict[str, str],
                    tokens: dict[str, str], dark: bool, topbar_html: str,
                    outline_html: str, outline_meta: str, reader_html: str,
                    first_crumb: str, chapters: int, sections: int) -> str:
    swatches = _swatch_dots(_raw_palette_colors(palette_roles))
    author_chip = f'<span class="hero-author">by {esc(author)}</span>' if author else ""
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
              {author_chip}
              <span class="meta-chip accent">{chapters} chapter{'s' if chapters != 1 else ''}</span>
              <span class="meta-chip">{sections} section{'s' if sections != 1 else ''}</span>
              <span class="skin-chip" title="Colour skin baked into this book at publish time"><span class="skin-dots">{swatches}</span>{esc(palette_label)} skin</span>
            </div>
          </header>
          {reader_html}
          <footer class="reader-footer">
            <strong>Rextbooks</strong> · published edition · this page carries the <strong>{esc(palette_label)}</strong> colour skin baked from its export palette.
          </footer>
        </article>
      </div>
    </section>
  </main>

  <script src="../../assets/publish.js"></script>
</body>
</html>
'''


def _library_page_html(entries: list[dict], tokens: dict[str, str], dark: bool) -> str:
    picker = _render_book_picker(entries, None, lambda slug: f"books/{slug}/index.html", "All books")
    default_roles = palettes.PALETTES[DEFAULT_PALETTE_KEY]
    actions = (
        f'<span class="skin-chip"><span class="skin-dots">{_swatch_dots(_raw_palette_colors(default_roles))}</span>Rextbooks skin</span>'
        f'<a class="btn ghost" href="#library-grid">Browse</a>'
    )
    topbar = _render_topbar("index.html", picker, actions)
    cards = []
    for meta in entries:
        pal = _normalized_palette(meta.get("palette"))
        roles = pal["roles"]
        t, _card_dark = skin_tokens(roles)
        swatches = _swatch_dots(_raw_palette_colors(roles))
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
        chapters = meta.get("chapters") or 0
        sections = meta.get("sections") or 0
        preview_heading = meta.get("previewHeading") or meta.get("title") or "Read"
        preview = meta.get("preview") or meta.get("blurb") or ""
        cards.append(
            f'<a class="library-card" href="books/{esc(meta.get("slug") or "")}/index.html" style="{esc(card_style)}">'
            f'<div class="card-top"><span class="card-swatches">{swatches}</span>'
            f'<span class="card-skin">{esc(pal["label"])} skin</span></div>'
            f'<h2 class="card-title">{esc(meta.get("title") or "Untitled")}</h2>'
            f'<p class="card-blurb">{esc(meta.get("blurb") or "")}</p>'
            f'<div class="card-preview"><strong>{esc(preview_heading)}</strong>'
            f'<span>{esc(preview)}</span></div>'
            f'<div class="card-foot"><span>{chapters} chapter{"s" if chapters != 1 else ""} · '
            f'{sections} section{"s" if sections != 1 else ""}</span>'
            f'<span class="card-cta">Read book →</span></div></a>'
        )
    count = len(entries)
    return f'''<!DOCTYPE html>
<html lang="en" data-skin="{DEFAULT_PALETTE_KEY}" data-skin-dark="{str(dark).lower()}">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Rextbooks · Published library</title>
  <meta name="description" content="Textbooks published from Rextbooks." />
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
        <p>The same glassy Rextbooks feel you know from the editor — without the AI assistant — rebuilt as fast, interactive static books. Each book keeps its own baked colour skin: switch books from the topbar and the whole page changes with it.</p>
        <div class="library-notes">
          <span class="meta-chip accent">{count} published book{'s' if count != 1 else ''}</span>
          <span class="meta-chip">Colour skin baked per book</span>
          <span class="meta-chip">Collapsible outline &amp; section links</span>
          <span class="meta-chip">Callouts · Structured blocks · Diagrams</span>
        </div>
      </section>

      <section class="library-grid" id="library-grid" aria-label="Published books">
        {"".join(cards)}
      </section>

      <p class="library-footer">Published with <strong>Rextbooks</strong>. Each page is self-contained — shared CSS and JS plus that book's own images — served straight from GitHub Pages.</p>
    </div>
  </main>

  <script src="assets/publish.js"></script>
</body>
</html>
'''


# --------------------------------------------------------------------------- #
#  Build a book's static files                                                #
# --------------------------------------------------------------------------- #

def build_book_files(book: dict, slug: str, palette: dict,
                     author: str | None = None, *,
                     entries: list[dict] | None = None) -> tuple[dict[str, bytes], dict]:
    """Render one book page + images. Paths are relative to the publish root.

    ``entries`` is the full manifest list for the book picker; when omitted the
    page is rendered with just this book (useful for local previews/tests).
    Returns ``(files, manifest_entry)``.
    """
    context, _assets, preview = _build_cached_book(book, slug, _normalized_palette(palette),
                                                   (config.get_author() if author is None else author or "").strip())
    now = _utc_now()
    entry = {
        "slug": slug,
        "bookId": book.get("id") or "",
        "title": context["title"],
        "topic": (book.get("topic") or context["title"]).strip(),
        "author": context["author"],
        "blurb": context["blurb"],
        "path": f"books/{slug}/index.html",
        "palette": context["palette"],
        "chapters": context["chapters"],
        "sections": context["sections"],
        "previewHeading": preview["previewHeading"],
        "preview": preview["preview"],
        "publishedAt": now,
        "updatedAt": now,
    }
    picker_entries = _normalized_entries_for_picker(entries if entries is not None else [entry])
    files = _render_cached_book(context, preview, picker_entries, entry)
    return files, entry


def _render_book_output(*, book: dict, slug: str, palette: dict, tokens: dict[str, str],
                        dark: bool, author: str, title: str, blurb: str, tree: list[dict],
                        assets: dict[str, bytes], entry: dict, chapters: int, sections: int,
                        outline_html: str, outline_meta: str, reader_html: str,
                        first_crumb: str, entries: list[dict]) -> tuple[dict[str, bytes], dict]:
    picker = _render_book_picker(entries, slug, lambda target: f"../{target}/index.html")
    swatches = _swatch_dots(_raw_palette_colors(palette["roles"]))
    actions = (
        '<a class="btn ghost" href="../../index.html">Library</a>'
        f'<span class="skin-chip" title="The colour skin baked into this book at publish time">'
        f'<span class="skin-dots">{swatches}</span>{esc(palette["label"])} skin</span>'
        '<button class="mini-btn outline-toggle" id="outline-toggle" type="button" '
        'aria-label="Open outline" aria-expanded="false" aria-controls="outline-pane">☰</button>'
    )
    topbar = _render_topbar("../../index.html", picker, actions)
    page = _book_page_html(
        title=title, author=author, blurb=blurb, slug=slug,
        palette_key=palette["key"], palette_label=palette["label"],
        palette_roles=palette["roles"], tokens=tokens, dark=dark,
        topbar_html=topbar, outline_html=outline_html, outline_meta=outline_meta,
        reader_html=reader_html, first_crumb=first_crumb,
        chapters=chapters, sections=sections,
    )
    files: dict[str, bytes] = {f"books/{slug}/index.html": page.encode("utf-8")}
    for name, blob in assets.items():
        files[f"books/{slug}/assets/{name}"] = blob
    return files, entry


def build_library_files(manifest: dict) -> dict[str, bytes]:
    """Shared assets + library page + manifest + .nojekyll."""
    entries = []
    for raw in manifest.get("books") or []:
        if not isinstance(raw, dict):
            continue
        e = dict(raw)
        e["palette"] = _normalized_palette(e.get("palette"))
        if not e.get("slug"):
            continue
        entries.append(e)
    # Normalize manifest itself too, so books.json always has usable palettes.
    clean_manifest = {
        "version": manifest.get("version", 1),
        "generatedAt": manifest.get("generatedAt") or _utc_now(),
        "site": manifest.get("site") or "Rextbooks Library",
        "books": entries,
    }
    default_tokens, default_dark = skin_tokens(palettes.PALETTES[DEFAULT_PALETTE_KEY])
    css = (SKIN_DIR / "publish.css").read_bytes()
    js = (SKIN_DIR / "publish.js").read_bytes()
    favicon = FAVICON_PATH.read_bytes() if FAVICON_PATH.exists() else b""
    files: dict[str, bytes] = {
        ".nojekyll": b"",
        "assets/publish.css": css,
        "assets/publish.js": js,
        "books.json": (json.dumps(clean_manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
        "index.html": _library_page_html(entries, default_tokens, default_dark).encode("utf-8"),
    }
    if favicon:
        files["assets/favicon.svg"] = favicon
    return files


# --------------------------------------------------------------------------- #
#  GitHub API client                                                          #
# --------------------------------------------------------------------------- #

class GitHubClient:
    def __init__(self, *, token: str, repo: str, branch: str, path: str,
                 api_base: str = DEFAULT_API_BASE, timeout: tuple[float, float] = (10, 40)):
        self.token = token
        self.repo = repo
        self.branch = branch
        self.path = path.strip("/")
        self.api_base = api_base.rstrip("/")
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "Rextbooks-Publisher/1.0",
        })
        self._blob_cache: dict[str, bytes] = {}

    # ---- low-level ------------------------------------------------------
    def repo_path(self, rel: str) -> str:
        rel = rel.lstrip("/")
        return f"{self.path}/{rel}" if self.path else rel

    def _request(self, method: str, path: str, **kwargs):
        url = f"{self.api_base}{path}"
        try:
            resp = self.session.request(method, url, timeout=self.timeout, **kwargs)
        except requests.RequestException as exc:
            raise PublishError(f"Could not reach GitHub ({type(exc).__name__}). Try again.", 502)
        if resp.status_code >= 400:
            msg = ""
            try:
                body = resp.json()
                if isinstance(body, dict):
                    msg = str(body.get("message") or "")
            except Exception:
                msg = (resp.text or "").strip()
            msg = re.sub(r"\s+", " ", msg)[:300]
            raise GitHubApiError(resp.status_code, msg or f"HTTP {resp.status_code}")
        if resp.status_code == 204 or not resp.content:
            return None
        try:
            return resp.json()
        except ValueError:
            return None

    def _translate(self, exc: GitHubApiError) -> PublishError:
        msg_low = exc.message.lower()
        if exc.status in (409,) or (exc.status == 422 and ("fast forward" in msg_low or "already exists" in msg_low)):
            return PublishError("The library changed while publishing. Please try again.", 409)
        if exc.status in (401, 403):
            return PublishError(
                "GitHub rejected the publishing token, or it lacks permission to write to this repository. "
                "Check the token's Contents: read & write permission.", 502)
        if exc.status == 404:
            return PublishError(
                f"GitHub repository \"{self.repo}\" was not found, or the token cannot access it.", 502)
        return PublishError(f"GitHub API error ({exc.status}): {exc.message}", 502)

    # ---- reading --------------------------------------------------------
    def get_branch_state(self) -> dict:
        ref_path = quote(self.branch, safe="/")
        try:
            ref = self._request("GET", f"/repos/{self.repo}/git/ref/heads/{ref_path}")
        except GitHubApiError as exc:
            if exc.status == 404:
                # Distinguish an empty repo (no commits yet) from a missing branch.
                try:
                    info = self._request("GET", f"/repos/{self.repo}")
                except GitHubApiError as inner:
                    raise self._translate(inner)
                if info and not info.get("size") and info.get("default_branch"):
                    return {"headSha": None, "treeSha": None, "tree": {}, "refExists": False, "empty": True}
                raise PublishError(
                    f'Branch "{self.branch}" was not found in {self.repo}. Check '
                    f"{ENV_BRANCH} or initialize the branch in GitHub.", 502)
            raise self._translate(exc)
        obj = (ref or {}).get("object") or {}
        head_sha = obj.get("sha")
        if not head_sha:
            raise PublishError("GitHub returned an unexpected branch reference.", 502)
        try:
            commit = self._request("GET", f"/repos/{self.repo}/git/commits/{head_sha}")
        except GitHubApiError as exc:
            raise self._translate(exc)
        tree_sha = ((commit or {}).get("tree") or {}).get("sha")
        tree = self._get_tree(tree_sha) if tree_sha else {}
        return {"headSha": head_sha, "treeSha": tree_sha, "tree": tree, "refExists": True, "empty": False}

    def _get_tree(self, tree_sha: str) -> dict[str, dict]:
        try:
            data = self._request("GET", f"/repos/{self.repo}/git/trees/{tree_sha}?recursive=1")
        except GitHubApiError as exc:
            raise self._translate(exc)
        if not data:
            return {}
        if data.get("truncated"):
            raise PublishError(
                "The repository tree is too large for safe incremental publishing. "
                "Use a dedicated library repository instead.", 502)
        return {e["path"]: e for e in (data.get("tree") or []) if e.get("type") == "blob" and e.get("path")}

    def _get_blob(self, sha: str) -> bytes:
        if sha in self._blob_cache:
            return self._blob_cache[sha]
        try:
            data = self._request("GET", f"/repos/{self.repo}/git/blobs/{sha}")
        except GitHubApiError as exc:
            raise self._translate(exc)
        if not isinstance(data, dict):
            raise PublishError("GitHub returned an unexpected file response.", 502)
        content = data.get("content") or ""
        encoding = data.get("encoding") or "base64"
        try:
            if encoding == "base64":
                raw = base64.b64decode(content)
            else:
                raw = content.encode("utf-8")
        except Exception:
            raise PublishError("Could not decode a file from the GitHub repository.", 502)
        self._blob_cache[sha] = raw
        return raw

    def read_manifest(self, tree: dict[str, dict]) -> dict:
        path = self.repo_path("books.json")
        entry = tree.get(path)
        if not entry:
            return {"version": 1, "books": []}
        raw = self._get_blob(entry.get("sha") or "")
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception:
            raise PublishError("The published library's books.json is not valid JSON — fix or remove it in the repo, then try again.", 502)
        if not isinstance(data, dict):
            raise PublishError("The published library's books.json has an unexpected shape.", 502)
        books = data.get("books")
        if books is None:
            data["books"] = []
        elif not isinstance(books, list):
            raise PublishError("The published library's books.json has an unexpected books list.", 502)
        else:
            data["books"] = [b for b in books if isinstance(b, dict) and b.get("slug")]
        return data

    # ---- writing --------------------------------------------------------
    @staticmethod
    def _git_blob_sha(data: bytes) -> str:
        return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()

    def _create_blob(self, data: bytes) -> str:
        payload = {"content": base64.b64encode(data).decode("ascii"), "encoding": "base64"}
        try:
            res = self._request("POST", f"/repos/{self.repo}/git/blobs", json=payload)
        except GitHubApiError as exc:
            raise self._translate(exc)
        sha = (res or {}).get("sha")
        if not sha:
            raise PublishError("GitHub did not return a blob id.", 502)
        return sha

    def push_files(self, files: dict[str, bytes], delete_prefixes: list[str],
                   message: str, state: dict) -> dict:
        """Create one commit from ``files`` relative to the configured path.

        ``delete_prefixes`` are full repo-relative folder prefixes (e.g.
        ``docs/books/old-slug/``) whose stale files should be deleted. Only
        those prefixes are touched; every other repo path is preserved via
        ``base_tree``.
        """
        desired: dict[str, bytes] = {}
        for rel, data in files.items():
            desired[self.repo_path(rel)] = data
        remote_tree = state.get("tree") or {}
        entries: list[dict] = []
        for path, data in sorted(desired.items()):
            sha = self._git_blob_sha(data)
            existing = remote_tree.get(path)
            if existing and existing.get("sha") == sha:
                continue
            new_sha = self._create_blob(data)
            entries.append({"path": path, "mode": "100644", "type": "blob", "sha": new_sha})

        prefixes = [p for p in delete_prefixes if p]
        if prefixes:
            for path, info in remote_tree.items():
                if path in desired:
                    continue
                if any(path.startswith(pref) for pref in prefixes):
                    entries.append({
                        "path": path,
                        "mode": info.get("mode") or "100644",
                        "type": "blob",
                        "sha": None,
                    })

        head_sha = state.get("headSha")
        if not entries:
            return {
                "changed": False,
                "sha": head_sha,
                "htmlUrl": f"https://github.com/{self.repo}/commit/{head_sha}" if head_sha else "",
                "treeSha": state.get("treeSha"),
            }

        tree_payload: dict = {"tree": entries}
        if state.get("treeSha"):
            tree_payload["base_tree"] = state["treeSha"]
        try:
            tree_res = self._request("POST", f"/repos/{self.repo}/git/trees", json=tree_payload)
        except GitHubApiError as exc:
            raise self._translate(exc)
        new_tree_sha = (tree_res or {}).get("sha")
        if not new_tree_sha:
            raise PublishError("GitHub did not return a tree id.", 502)

        commit_payload = {"message": message, "tree": new_tree_sha}
        if head_sha:
            commit_payload["parents"] = [head_sha]
        try:
            commit_res = self._request("POST", f"/repos/{self.repo}/git/commits", json=commit_payload)
        except GitHubApiError as exc:
            raise self._translate(exc)
        commit_sha = (commit_res or {}).get("sha")
        if not commit_sha:
            raise PublishError("GitHub did not return a commit id.", 502)

        ref_path = quote(self.branch, safe="/")
        try:
            if state.get("refExists"):
                self._request(
                    "PATCH", f"/repos/{self.repo}/git/refs/heads/{ref_path}",
                    json={"sha": commit_sha, "force": False},
                )
            else:
                self._request(
                    "POST", f"/repos/{self.repo}/git/refs",
                    json={"ref": f"refs/heads/{self.branch}", "sha": commit_sha},
                )
        except GitHubApiError as exc:
            msg_low = exc.message.lower()
            if exc.status in (409, 422) and ("fast forward" in msg_low or "already exists" in msg_low):
                raise NonFastForwardError()
            raise self._translate(exc)

        return {
            "changed": True,
            "sha": commit_sha,
            "htmlUrl": (commit_res or {}).get("html_url") or f"https://github.com/{self.repo}/commit/{commit_sha}",
            "treeSha": new_tree_sha,
        }


def _client_from_settings(settings: dict) -> GitHubClient:
    return GitHubClient(
        token=settings["token"], repo=settings["repo"], branch=settings["branch"],
        path=settings["path"], api_base=settings.get("apiBase") or DEFAULT_API_BASE,
    )


# --------------------------------------------------------------------------- #
#  Publish / info operations                                                  #
# --------------------------------------------------------------------------- #

def _find_published_entry(books: list[dict], book_id: str) -> dict | None:
    if not book_id:
        return None
    found = [b for b in books if b.get("bookId") == book_id and b.get("slug")]
    if not found:
        return None
    found.sort(key=lambda b: str(b.get("updatedAt") or ""), reverse=True)
    return found[0]


def _suggest_slug(book: dict, books: list[dict]) -> str:
    base = default_slug(book)
    book_id = book.get("id") or ""
    occupied = {b.get("slug"): b.get("bookId") for b in books if b.get("slug")}
    if base not in occupied or occupied.get(base) == book_id:
        return base
    short = re.sub(r"[^a-z0-9]", "", str(book_id).lower())[:6]
    if short:
        if f"{base}-{short}" not in occupied:
            return f"{base}-{short}"
    n = 2
    while f"{base}-{n}" in occupied:
        n += 1
    return f"{base}-{n}"


def publish_info(book: dict) -> dict:
    settings = publish_settings()
    if not settings["configured"]:
        return {**public_status(True), "configured": False, "suggestedSlug": default_slug(book),
                "published": None, "publishedUrl": "", "booksCount": 0}
    client = _client_from_settings(settings)
    state = client.get_branch_state()
    manifest = client.read_manifest(state["tree"])
    books = [b for b in (manifest.get("books") or []) if isinstance(b, dict) and b.get("slug")]
    existing = _find_published_entry(books, book.get("id") or "")
    slug = existing["slug"] if existing else _suggest_slug(book, books)
    return {
        **public_status(True),
        "suggestedSlug": slug,
        "published": existing,
        "publishedUrl": _published_url(settings["baseUrl"], slug) if existing else "",
        "booksCount": len(books),
    }


def _build_cached_book(book: dict, slug: str, palette: dict, author: str) -> tuple[dict, dict, dict]:
    """Build section HTML/images once; page shell can be re-rendered cheaply."""
    book_id = book.get("id") or ""
    title = (book.get("title") or book.get("topic") or "Untitled").strip() or "Untitled"
    topic = (book.get("topic") or title).strip()
    blurb = config.format_blurb(topic)
    tokens, dark = skin_tokens(palette["roles"])
    tree = _build_book_tree(book)
    _annotate_tree(tree)
    assets: dict[str, bytes] = {}
    _render_sections(tree, book_id, assets, {})
    section_items = list(_walk_sections(tree))
    chapters = sum(1 for n in tree if n["type"] == "heading")
    preview_heading = section_items[0][0]["title"] if section_items else title
    preview_text = plain_preview(section_items[0][0]["section_markdown"] or "") if section_items else blurb
    if not preview_text:
        preview_text = blurb
    outline_html = _render_outline(tree)
    reader_html, first_crumb, chapters, sections = _render_reader(tree)
    outline_meta_bits = []
    if author:
        outline_meta_bits.append(f"by {author}")
    outline_meta_bits.append(f"{chapters} chapter{'s' if chapters != 1 else ''}")
    outline_meta = " · ".join(outline_meta_bits)
    context = {
        "book": book, "slug": slug, "palette": palette, "tokens": tokens, "dark": dark,
        "author": author, "title": title, "blurb": blurb, "tree": tree, "assets": assets,
        "chapters": chapters, "sections": sections, "outline_html": outline_html,
        "outline_meta": outline_meta, "reader_html": reader_html,
        "first_crumb": first_crumb,
    }
    preview = {
        "previewHeading": preview_heading,
        "preview": preview_text,
    }
    return context, assets, preview


def _render_cached_book(context: dict, preview: dict, entries: list[dict],
                        entry: dict) -> dict[str, bytes]:
    ctx = dict(context)
    page_entry = dict(entry)
    page_entry.update(preview)
    files, _entry = _render_book_output(
        book=ctx["book"], slug=ctx["slug"], palette=ctx["palette"], tokens=ctx["tokens"],
        dark=ctx["dark"], author=ctx["author"], title=ctx["title"], blurb=ctx["blurb"],
        tree=ctx["tree"], assets=ctx["assets"], entry=page_entry,
        chapters=ctx["chapters"], sections=ctx["sections"],
        outline_html=ctx["outline_html"], outline_meta=ctx["outline_meta"],
        reader_html=ctx["reader_html"], first_crumb=ctx["first_crumb"],
        entries=entries,
    )
    return files


def publish_book(book: dict, raw_slug: str | None, palette_key: str | None,
                 *, author: str | None = None, settings: dict | None = None,
                 client: GitHubClient | None = None) -> dict:
    settings = settings or publish_settings()
    if not settings.get("configured"):
        missing = "; ".join(settings.get("missing") or [])
        raise PublishError("Publishing is not configured. " + (missing or "Set the GitHub publishing environment variables."), 503)

    book_id = book.get("id") or ""
    slug = normalize_slug(raw_slug if raw_slug is not None else default_slug(book), default_slug(book))
    palette = palette_snapshot(palette_key)
    author = (config.get_author() if author is None else author or "").strip()
    client = client or _client_from_settings(settings)

    context, assets, preview = _build_cached_book(book, slug, palette, author)

    attempts = 4
    for attempt in range(attempts):
        try:
            state = client.get_branch_state()
            manifest = client.read_manifest(state["tree"])
            books = [b for b in (manifest.get("books") or []) if isinstance(b, dict) and b.get("slug")]

            existing_slug = next((b for b in books if b.get("slug") == slug), None)
            if (existing_slug and existing_slug.get("bookId") and book_id
                    and existing_slug.get("bookId") != book_id):
                raise PublishError(
                    f'The web address "{slug}" is already used by another published book '
                    f'("{existing_slug.get("title") or "Untitled"}"). Pick a different slug.', 409)

            existing_by_book = _find_published_entry(books, book_id)
            old_slug = None
            if existing_by_book and existing_by_book.get("slug") != slug:
                old_slug = existing_by_book.get("slug")
                books = [b for b in books if b is not existing_by_book]

            now = _utc_now()
            entry = {
                "slug": slug,
                "bookId": book_id,
                "title": context["title"],
                "topic": (book.get("topic") or context["title"]).strip(),
                "author": author,
                "blurb": context["blurb"],
                "path": f"books/{slug}/index.html",
                "palette": palette,
                "chapters": context["chapters"],
                "sections": context["sections"],
                "previewHeading": preview["previewHeading"],
                "preview": preview["preview"],
                "publishedAt": (existing_by_book or existing_slug or {}).get("publishedAt") or now,
                "updatedAt": now,
            }
            new_books: list[dict] = []
            replaced = False
            for b in books:
                if b.get("slug") == slug:
                    new_books.append(entry)
                    replaced = True
                else:
                    new_books.append(b)
            if not replaced:
                new_books.append(entry)

            new_manifest = dict(manifest)
            new_manifest["version"] = manifest.get("version", 1)
            new_manifest["generatedAt"] = now
            new_manifest["site"] = manifest.get("site") or "Rextbooks Library"
            new_manifest["books"] = new_books

            library_files = build_library_files(new_manifest)
            book_files = _render_cached_book(context, preview, _normalized_entries_for_picker(new_books), entry)
            files: dict[str, bytes] = {}
            files.update(book_files)
            files.update(library_files)

            delete_prefixes = [client.repo_path(f"books/{slug}/")]
            if old_slug and old_slug != slug:
                delete_prefixes.append(client.repo_path(f"books/{old_slug}/"))

            message = f'Publish "{context["title"]}" ({slug})'
            commit = client.push_files(files, delete_prefixes, message, state)
            url = _published_url(settings.get("baseUrl") or "", slug)
            return {
                "ok": True,
                "slug": slug,
                "url": url,
                "commitSha": commit.get("sha"),
                "commitUrl": commit.get("htmlUrl"),
                "changed": bool(commit.get("changed")),
                "published": entry,
                "updatedAt": entry.get("updatedAt"),
            }
        except NonFastForwardError:
            if attempt + 1 >= attempts:
                raise PublishError("The library kept changing while publishing. Please try again.", 409)
            time.sleep(0.35 * (attempt + 1))
        except GitHubApiError as exc:
            raise client._translate(exc)
    raise PublishError("Publishing failed after several attempts. Please try again.", 502)


def _normalized_entries_for_picker(entries: list[dict]) -> list[dict]:
    out = []
    for e in entries:
        if not isinstance(e, dict) or not e.get("slug"):
            continue
        copy = dict(e)
        copy["palette"] = _normalized_palette(copy.get("palette"))
        out.append(copy)
    return out
