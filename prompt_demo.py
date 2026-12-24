"""Prompt tester — a fixed sample request that shows what one prompt block does.

The Settings → Prompts tab can run any *prose* prompt block on a fixed sample
book (a short section, or an outline / subheadings list) and show the output.
The golden text and the user's edited text go through the same assembly with the
same sample, so the only difference between the two outputs is that one block
(plus the model's own sampling).

Deliberately limited to blocks whose effect is visible in a single ordinary
generation, and never to a block the app *parses* (``tier: "careful"``) — a
broken list format or fence is structural, not something an example output can
usefully demonstrate.

Nothing here is persisted: the edited text is applied through
``prompt_store.temporary`` for the one call only.
"""

from __future__ import annotations

import threading

import config
import llm
import prompt_store
import prompts

#: The fixed sample book every demo runs against. Deliberately mundane and
#: short so both outputs stay readable and comparable.
SAMPLE = {
    "topic": "Urban ecology",
    "title": "Why city bees thrive",
    "ancestors": ["City wildlife"],
    "count": 3,
}

#: Base settings for a content demo. Every value has to be one where the block
#: under test is actually part of the assembled prompt. ``length`` is Low so a
#: sample output is short enough to read (and to finish within the token cap),
#: while still including the Summary and Terminology defaults.
_CONTENT_BASE = {
    "tone": "Informative",
    "depth": "Intermediate",
    "length": "Low",
    "summary_section": True,
    "terminology_section": True,
    "diagram_frequency": "Medium",
    "diagram_kinds": ["mermaid"],
    "image_frequency": "Medium",
    "use_images": False,
    "use_callouts": False,
    "callout_frequency": "Medium",
}

_CONTENT_KEYS = {
    "content.intro",
    "content.defaults.opening",
    "content.defaults.summary",
    "content.defaults.terminology",
    "content.defaults.diagram_compact",
    "content.defaults.diagram_polish",
    "content.defaults.figure_caption",
    "content.rules.callouts.off",
}


def _content(**overrides) -> dict:
    args = dict(_CONTENT_BASE)
    args.update(overrides)
    return {"mode": "content", "args": args}


def _spec(key: str) -> dict | None:
    """The demo scenario for ``key``, or None when that block can't usefully be
    shown with a sample generation (or the app parses it)."""
    if key in _CONTENT_KEYS:
        return _content()

    if key == "content.defaults.examples":
        # Worked examples are dropped when Length is Low, so this one needs a
        # length where the block is actually in the prompt.
        return _content(length="Medium")
    if key == "content.defaults.no_summary":
        return _content(summary_section=False)
    if key == "content.defaults.no_terminology":
        return _content(terminology_section=False)

    # Callout blocks only enter the prompt when callouts are enabled.
    if key in ("content.rules.callouts.on", "content.defaults.callout_guide"):
        return _content(use_callouts=True)

    # Diagram-kind-specific blocks only enter the prompt when that kind is on.
    if key in ("content.rules.diagram.blocks", "content.defaults.diagram_blocks"):
        return _content(diagram_kinds=["blocks"])
    if key in ("content.rules.diagram.vega", "content.defaults.diagram_vega"):
        return _content(diagram_kinds=["vega"])

    # Format-selection guidance only appears when multiple kinds are enabled.
    if key in ("content.defaults.diagram_choose.intro", "content.defaults.diagram_choose.rule"):
        return _content(diagram_kinds=["mermaid", "blocks", "vega"])
    if key == "content.defaults.diagram_choose.blocks":
        return _content(diagram_kinds=["mermaid", "blocks"])
    if key == "content.defaults.diagram_choose.mermaid":
        return _content(diagram_kinds=["mermaid", "vega"])
    if key == "content.defaults.diagram_choose.vega":
        return _content(diagram_kinds=["mermaid", "vega"])

    # Frequency variants only appear in the prompt when that setting is chosen.
    for level in ("low", "medium", "high"):
        if key == f"content.defaults.diagram_frequency.{level}":
            return _content(diagram_frequency=level.capitalize())
        if key == f"content.defaults.callout_frequency.{level}":
            return _content(use_callouts=True, callout_frequency=level.capitalize())
        if key == f"content.defaults.image_frequency.{level}":
            return _content(use_images=True, image_frequency=level.capitalize())
        if key == f"content.defaults.length.{level}":
            return _content(length=level.capitalize())

    if key in ("content.defaults.image_query_short", "content.defaults.image_caption"):
        return _content(use_images=True)

    # Tone/depth hints are only included when that tone/depth is selected.
    if key.startswith("tone."):
        tone = key.split(".", 1)[1].capitalize()
        if tone in prompts.TONES:
            return _content(tone=tone)
    if key.startswith("depth."):
        depth = key.split(".", 1)[1].capitalize()
        if depth in prompts.DEPTHS:
            return _content(depth=depth)

    # List modes: the outline / subheadings system prompts.
    if key in ("outline.intro", "outline.defaults.count", "outline.defaults.order",
               "outline.defaults.length", "list.rules.short_titles"):
        return {"mode": "outline", "args": {}}
    if key in ("subheadings.intro", "subheadings.defaults.count",
               "subheadings.defaults.order", "subheadings.defaults.length"):
        return {"mode": "subheadings", "args": {}}

    return None


def _describe(spec: dict) -> str:
    """One line describing what the sample request will ask for."""
    mode, args = spec["mode"], spec["args"]
    if mode == "outline":
        return (f"Sample outline — a textbook on “{SAMPLE['topic']}” under "
                f"{SAMPLE['count']} main headings.")
    if mode == "subheadings":
        return (f"Sample subheadings — under “{SAMPLE['title']}”"
                f" (nested under “{SAMPLE['ancestors'][0]}”) in a textbook on "
                f"“{SAMPLE['topic']}”.")
    bits = []
    if args.get("tone"):
        bits.append(f"tone {args['tone']}")
    if args.get("depth"):
        bits.append(f"depth {args['depth']}")
    bits.append(f"length {args.get('length', 'Medium')}")
    bits.append("Summary " + ("on" if args.get("summary_section", True) else "off"))
    bits.append("Terminology " + ("on" if args.get("terminology_section") else "off"))
    kinds = args.get("diagram_kinds") or []
    bits.append(f"diagrams {args.get('diagram_frequency', 'Medium')}"
                + (f" ({', '.join(kinds)})" if kinds else ""))
    if args.get("use_callouts"):
        bits.append(f"callouts {args.get('callout_frequency', 'Medium')}")
    else:
        bits.append("callouts off")
    if args.get("use_images"):
        bits.append(f"images {args.get('image_frequency', 'Medium')}")
    else:
        bits.append("images off")
    return (f"Sample section — “{SAMPLE['title']}” in a textbook on "
            f"“{SAMPLE['topic']}”: " + ", ".join(bits) + ".")


def spec_for(key: str) -> dict | None:
    """Public spec lookup: ``{mode, args, scenario}`` or None."""
    spec = _spec(key)
    if spec is None:
        return None
    return {**spec, "scenario": _describe(spec)}


def testable(key: str) -> bool:
    return _spec(key) is not None


def build_messages(key: str, text: str | None = None) -> list[dict]:
    """Assemble the sample generation's messages.

    ``text`` swaps just this block for the duration of the build (nothing is
    saved); None uses the current text exactly as a real generation would."""
    spec = _spec(key)
    if spec is None:
        raise ValueError(f"prompt {key!r} cannot be demonstrated with a sample generation")
    mode = spec["mode"]
    user_prompt = prompts.default_prompt(
        mode, topic=SAMPLE["topic"], title=SAMPLE["title"],
        ancestors=SAMPLE["ancestors"], count=SAMPLE["count"],
    )
    if text is None:
        return prompts.build_messages(mode, user_prompt, **spec["args"])
    with prompt_store.temporary({key: text}):
        return prompts.build_messages(mode, user_prompt, **spec["args"])


# Golden outputs are cached per (block, provider, model): the golden text only
# changes on a server restart, and a demo is meant to be re-read, not re-run.
_golden_cache: dict[tuple[str, str, str], tuple[str, bool]] = {}
_cache_lock = threading.Lock()


def run(key: str, text: str | None = None) -> tuple[str, bool]:
    """Generate the sample output — with ``text`` if given, else the current
    text (which is the golden text unless the user has an override).

    Returns ``(text, truncated)``. No max_tokens cap on purpose: a cap that's
    too small for a thinking model silently stops the reply mid-sentence
    (observed with Gemini — hidden reasoning spending the budget), and the
    whole point of the sample is to see the ending. Gemini's endpoint also
    intermittently drops a stream mid-word with no finish reason (see
    llm.stream_chat's ``incomplete``), so a cut-off sample is retried a couple
    of times before being reported as truncated."""
    if _spec(key) is None:
        raise ValueError(f"prompt {key!r} cannot be demonstrated with a sample generation")
    messages = build_messages(key, text)
    result = ("", True)
    for _attempt in range(3):
        meta: dict = {}
        out = "".join(llm.stream_chat(messages, temperature=0.4, meta=meta))
        cut = bool(meta.get("truncated") or meta.get("incomplete"))
        result = (out, cut)
        if not cut and out.strip():
            return result
    return result


def golden_output(key: str) -> tuple[str, bool, bool]:
    """Run the sample with the *golden* text, cached.
    Returns (output, truncated, cached)."""
    ident = (key, config.get_llm_provider(), config.get_llm_model())
    with _cache_lock:
        hit = _golden_cache.get(ident)
    if hit is not None:
        return hit[0], hit[1], True
    out, truncated = run(key, prompt_store.default_text(key))
    with _cache_lock:
        _golden_cache[ident] = (out, truncated)
    return out, truncated, False
