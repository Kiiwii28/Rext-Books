"""Custom generation tones.

Built-in tones live as editable prompt blocks in ``prompts.defaults.json``
(``tone.technical`` etc.). Users can add their own named tone with a free-text
style description here; the description is used by ``prompts.tone_hint`` in
exactly the same STYLE line as a built-in tone.

Storage mirrors custom export palettes: the authoritative copy is in
``local_settings.json`` next to the app (``customTones``), and the browser
mirrors each entry in IndexedDB (local-store.js) so a hosted instance's
ephemeral disk wipe can be filled back via ``/api/tones/restore`` without
losing a book's selected tone key.
"""

from __future__ import annotations

import re
import time
import uuid

import config

CUSTOM_PREFIX = "custom-tone-"
MAX_CUSTOM = 50
_MAX_LABEL = 40
_MAX_DESCRIPTION = 2000
_KEY_RE = re.compile(r"^custom-tone-[A-Za-z0-9_-]{1,64}$")


def _clean(raw: dict) -> dict | None:
    """A validated copy of a custom tone, or None if it is incomplete."""
    if not isinstance(raw, dict):
        return None
    label = str(raw.get("label") or "").strip()[:_MAX_LABEL]
    description = str(raw.get("description") or raw.get("text") or "").strip()[:_MAX_DESCRIPTION]
    if not label or not description:
        return None
    return {"label": label, "description": description}


def custom_tones() -> dict[str, dict]:
    """Re-validate stored tones on read (local_settings.json is hand-editable)."""
    out: dict[str, dict] = {}
    for key, raw in config.get_custom_tones().items():
        tone = _clean(raw)
        if tone and isinstance(key, str) and key.startswith(CUSTOM_PREFIX):
            created = raw.get("created") if isinstance(raw, dict) else 0
            out[key] = {**tone, "custom": True, "created": created if isinstance(created, (int, float)) else 0}
    return out


def all_tones() -> dict[str, dict]:
    return custom_tones()


def get(key: str | None) -> dict | None:
    if not key:
        return None
    return custom_tones().get(key)


def create_custom(raw: dict) -> tuple[str, dict]:
    tone = _clean(raw)
    if tone is None:
        raise ValueError("A custom tone needs a name and a description.")
    if len(config.get_custom_tones()) >= MAX_CUSTOM:
        raise ValueError(f"You can keep up to {MAX_CUSTOM} custom tones — delete one first.")
    key = CUSTOM_PREFIX + uuid.uuid4().hex[:10]
    stored = {**tone, "created": time.time()}
    config.save_custom_tone(key, stored)
    return key, {**tone, "custom": True, "created": stored["created"]}


def delete_custom(key: str) -> bool:
    if not isinstance(key, str) or not key.startswith(CUSTOM_PREFIX):
        return False
    return config.delete_custom_tone(key)


def restore_custom(key: str, raw: dict) -> tuple[str, dict, bool]:
    """Restore one browser-cached custom tone only if missing on the server.

    Keeps the original key so a book's saved tone setting still matches."""
    if not isinstance(key, str) or not _KEY_RE.fullmatch(key):
        raise ValueError("Invalid custom tone key.")
    tone = _clean(raw)
    if tone is None:
        raise ValueError("A custom tone needs a name and a description.")
    existing = custom_tones().get(key)
    if existing:
        return key, existing, False
    if len(config.get_custom_tones()) >= MAX_CUSTOM:
        raise ValueError(f"You can keep up to {MAX_CUSTOM} custom tones — delete one first.")
    created = raw.get("created") if isinstance(raw, dict) else None
    if not isinstance(created, (int, float)) or isinstance(created, bool):
        created = time.time()
    stored = {**tone, "created": created}
    config.save_custom_tone(key, stored)
    return key, {**tone, "custom": True, "created": created}, True
