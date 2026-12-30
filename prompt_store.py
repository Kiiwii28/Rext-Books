"""Prompt text, loaded from data instead of being baked into code.

``prompts.defaults.json`` (repo root) is the **golden source of truth** for
every prompt string the app sends. The code in ``prompts.py`` / ``sparks.py`` /
``images.py`` only decides *which* strings to use and how to assemble them;
the words themselves come from here. When a prompt is fixed or improved, edit
the golden file — that is the change. Nothing else needs updating.

User tweaks live in ``prompts.local.json`` next to it, written by the Settings
→ Advanced panel. That file holds only the blocks the user changed; anything
missing falls back to the golden file. "Reset" simply deletes the override, so
a reset always reverts to whatever the golden file says *now* — never to a
frozen copy that would miss later prompt fixes.

Both files are read per call (the override file is mtime-cached), so an edit
made in the UI takes effect on the next generation with no restart. A change to
the golden file itself is a code change and needs a restart.
"""

from __future__ import annotations

import contextlib
import copy
import json
import re
import threading
from datetime import datetime, timezone

from config import BASE_DIR

DEFAULTS_FILE = BASE_DIR / "prompts.defaults.json"
LOCAL_FILE = BASE_DIR / "prompts.local.json"
EXPORT_FORMAT = "rextbooks-prompts"
EXPORT_VERSION = 1
EXPORT_ALL_FORMAT = "rextbooks-prompts-all"
EXPORT_ALL_VERSION = 1

_lock = threading.Lock()
_overrides_cache: tuple[float, dict] | None = None

# Per-thread temporary overrides (used by the prompt tester to try out an
# edit without saving it). A stack so nesting works; never written to disk.
_temp = threading.local()

_PLACEHOLDER = re.compile(r"\{(\w+)\}")


def _load_defaults() -> dict:
    """The golden file's full data, read once at import. A missing or malformed
    file is a developer error, not something to paper over: a silent fallback
    would mean the app is running prompts nobody can find."""
    try:
        data = json.loads(DEFAULTS_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise RuntimeError(
            f"Prompt defaults file is missing: {DEFAULTS_FILE}. It is part of the "
            "app (see README) — restore it from the repository.") from exc
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(
            f"Prompt defaults file could not be read: {DEFAULTS_FILE}: {exc}") from exc
    blocks = data.get("blocks")
    if not isinstance(blocks, dict) or not blocks:
        raise RuntimeError(f"{DEFAULTS_FILE} has no 'blocks' object.")
    return data


_DEFAULTS_DATA: dict = _load_defaults()
_BLOCKS: dict[str, dict] = _DEFAULTS_DATA["blocks"]
_DEFAULTS_META: dict = _DEFAULTS_DATA.get("_meta") or {}


def _load_overrides() -> dict:
    global _overrides_cache
    try:
        mtime = LOCAL_FILE.stat().st_mtime
    except OSError:
        return {}
    with _lock:
        if _overrides_cache and _overrides_cache[0] == mtime:
            return _overrides_cache[1]
        try:
            raw = json.loads(LOCAL_FILE.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            # A hand-edited, broken override file must never take the app down:
            # fall back to the golden defaults until it is fixed or reset.
            return {}
        data = raw.get("blocks") if isinstance(raw, dict) else None
        overrides = {k: v for k, v in (data or {}).items()
                     if isinstance(k, str) and isinstance(v, str) and v.strip()}
        _overrides_cache = (mtime, overrides)
        return overrides


def get(key: str, **fmt) -> str:
    """The text for ``key``: a temporary override (prompt tester), else the
    user override, else the golden text. Pass format kwargs only for templates
    that contain placeholders."""
    text = None
    for layer in reversed(getattr(_temp, "layers", ())):
        if key in layer:
            text = layer[key]
            break
    if text is None:
        text = _load_overrides().get(key)
    if text is None:
        block = _BLOCKS.get(key)
        if block is None:
            raise KeyError(f"unknown prompt block: {key!r}")
        text = block["text"]
    return text.format(**fmt) if fmt else text


def default_text(key: str) -> str:
    """The golden (never overridden) text for ``key``."""
    block = _BLOCKS.get(key)
    if block is None:
        raise KeyError(f"unknown prompt block: {key!r}")
    return block["text"]


@contextlib.contextmanager
def temporary(overrides: dict[str, str]):
    """Try out ``{key: text}`` for the duration of the block, in this thread
    only — nothing is written, and ``get`` falls back to the saved text after."""
    layers = list(getattr(_temp, "layers", ()))
    _temp.layers = layers + [dict(overrides)]
    try:
        yield
    finally:
        _temp.layers = layers


def is_overridden(key: str) -> bool:
    return key in _load_overrides()


def blocks() -> list[dict]:
    """Everything the Advanced panel needs, in a stable order."""
    overrides = _load_overrides()
    out = []
    for key, block in _BLOCKS.items():
        override = overrides.get(key)
        out.append({
            "key": key,
            "group": block.get("group", "Other"),
            "label": block.get("label", key),
            "help": block.get("help", ""),
            "tier": block.get("tier", "safe"),
            "default": block["text"],
            "value": override if override is not None else block["text"],
            "modified": override is not None,
        })
    out.sort(key=lambda b: (b["group"], b["label"]))
    return out


def check_placeholders(key: str, text: str) -> list[str]:
    """Placeholders a replacement text dropped (or invented). Formatting a
    template with a missing {name} raises, so this is worth catching at save
    time rather than at generation time."""
    block = _BLOCKS.get(key)
    if block is None:
        return [f"unknown prompt block: {key}"]
    want = set(_PLACEHOLDER.findall(block["text"]))
    got = set(_PLACEHOLDER.findall(text))
    problems = []
    if want - got:
        problems.append("missing placeholder(s): " + ", ".join(sorted(want - got)))
    if got - want:
        problems.append("unknown placeholder(s): " + ", ".join(sorted(got - want)))
    return problems


def overrides() -> dict[str, str]:
    """A copy of the saved sparse overrides, sorted by block id."""
    return dict(sorted(_load_overrides().items()))


def _exported_at() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def export_config() -> dict:
    """Portable sparse prompt-config payload containing only the user's
    overrides (blocks not listed use the golden defaults)."""
    return {
        "format": EXPORT_FORMAT,
        "version": EXPORT_VERSION,
        "exportedAt": _exported_at(),
        "blocks": overrides(),
    }


def export_all() -> dict:
    """Full prompt-config snapshot: every block's metadata plus both its
    current effective text (override applied) and golden source text.

    Unlike `export_config()` (sparse overrides only), this is a complete
    snapshot for auditing, diffing or archiving the prompt setup.
    """
    rows: dict[str, dict] = {}
    for block in sorted(blocks(), key=lambda b: b["key"]):
        rows[block["key"]] = {
            "group": block["group"],
            "label": block["label"],
            "help": block["help"],
            "tier": block["tier"],
            "modified": block["modified"],
            "golden": block["default"],
            "current": block["value"],
        }
    modified = sum(1 for row in rows.values() if row["modified"])
    return {
        "format": EXPORT_ALL_FORMAT,
        "version": EXPORT_ALL_VERSION,
        "exportedAt": _exported_at(),
        "counts": {
            "total": len(rows),
            "modified": modified,
            "unmodified": len(rows) - modified,
        },
        "goldenMeta": copy.deepcopy(_DEFAULTS_META),
        "blocks": rows,
    }


def overrides_from_full_export(data: dict) -> dict | None:
    """Extract user modifications from a full `export_all()` snapshot.

    Only blocks whose `current` text differs from the snapshot's own `golden`
    text are returned, so importing a full export restores deliberate edits
    without overwriting a newer local golden file with old unchanged defaults.
    Returns None when the payload has no usable `blocks` object.
    """
    raw_blocks = data.get("blocks")
    if not isinstance(raw_blocks, dict):
        return None
    out: dict[str, str] = {}
    for key, entry in raw_blocks.items():
        if isinstance(entry, str):
            out[key] = entry
            continue
        if not isinstance(entry, dict):
            continue
        current = entry.get("current")
        if not isinstance(current, str):
            current = entry.get("text")
        if not isinstance(current, str):
            continue
        golden = entry.get("golden")
        if isinstance(golden, str) and current.strip() == golden.strip():
            continue
        out[key] = current
    return out


def replace_overrides(updates: dict) -> tuple[list[str], list[str], int]:
    """Replace ALL saved overrides with a validated config (used by Import).

    Values equal to the current golden text are omitted rather than written as
    pointless overrides, so importing a full snapshot from another version
    still lets the local golden file supply unchanged blocks. Unknown ids and
    non-string values are skipped and reported back as warnings. Returns
    ``(warnings, unknown_keys, saved_count)``."""
    unknown: list[str] = []
    warnings: list[str] = []
    new: dict[str, str] = {}
    for key in sorted(updates):
        value = updates[key]
        if isinstance(value, dict):
            current = value.get("current")
            value = current if isinstance(current, str) else value.get("text")
        if not isinstance(value, str):
            unknown.append(str(key))
            continue
        if key not in _BLOCKS:
            unknown.append(str(key))
            continue
        text = value.replace("\r\n", "\n")
        if not text.strip():
            continue
        if text.strip() == _BLOCKS[key]["text"].strip():
            continue
        warnings += [f"{key}: {p}" for p in check_placeholders(key, text)]
        new[key] = text
    _write_overrides(new)
    return warnings, sorted(set(unknown)), len(new)


def set_overrides(updates: dict[str, str]) -> list[str]:
    """Apply ``{key: text}``. An empty/blank text deletes the override (reset).
    Returns a list of validation warnings (saved anyway — the file is yours)."""
    unknown = [k for k in updates if k not in _BLOCKS]
    if unknown:
        raise KeyError("unknown prompt block(s): " + ", ".join(sorted(unknown)))
    warnings: list[str] = []
    overrides = dict(_load_overrides())
    for key, text in updates.items():
        text = (text or "").replace("\r\n", "\n")
        if not text.strip():
            overrides.pop(key, None)
            continue
        warnings += [f"{key}: {p}" for p in check_placeholders(key, text)]
        overrides[key] = text
    _write_overrides(overrides)
    return warnings


def reset(keys: list[str] | None = None) -> None:
    """Delete overrides for ``keys`` (or all of them when None)."""
    if keys is None:
        try:
            LOCAL_FILE.unlink()
        except FileNotFoundError:
            pass
        _invalidate()
        return
    overrides = dict(_load_overrides())
    for key in keys:
        overrides.pop(key, None)
    _write_overrides(overrides)


def _write_overrides(overrides: dict) -> None:
    payload = {"_note": "Local prompt overrides — reset from Settings → Advanced. "
                        "Blocks not listed here use prompts.defaults.json.",
               "blocks": dict(sorted(overrides.items()))}
    data = json.dumps(payload, indent=2, ensure_ascii=False)
    with _lock:
        tmp = LOCAL_FILE.with_suffix(".tmp")
        tmp.write_text(data + "\n", encoding="utf-8")
        tmp.replace(LOCAL_FILE)
    _invalidate()


def _invalidate() -> None:
    global _overrides_cache
    with _lock:
        _overrides_cache = None
