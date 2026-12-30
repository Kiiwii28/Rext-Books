# Rextbooks 📚

**Recursive Textbooks** — grow a textbook with an LLM, block by block.

Start from a topic. Generate an **outline** (headings). For any heading, generate
**subheadings**. For any subheading, generate its **section** content. Then
rearrange, edit, add, delete, and rewrite blocks by hand, Notion-style — and
export the finished book.

Generation runs against an **OpenAI-compatible** chat API, streamed
token-by-token. **DeepSeek** and **Google Gemini** are both built in — pick the
provider and model in **⚙ Settings**, no restart needed, and each provider keeps
its own key and model.

## Requirements

- Python 3.9+
- A DeepSeek **or** Google Gemini API key (or any other OpenAI-compatible
  endpoint, via the env overrides below)
- (optional) Pango/cairo for PDF export — see below

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env        # then put your key in .env
```

`.env`:

```
# Which provider is active (a choice saved in ⚙ Settings wins over this).
LLM_PROVIDER=deepseek                  # or: gemini

DEEPSEEK_API_KEY=sk-...
DEEPSEEK_MODEL=deepseek-v4-flash        # cheapest; change if the API rejects it
DEEPSEEK_BASE_URL=https://api.deepseek.com

GEMINI_API_KEY=AIza...
GEMINI_MODEL=gemini-3.8-flash           # Google retires old model names — Test key names the current one
GEMINI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai
```

`LLM_MODEL` / `LLM_BASE_URL` / `LLM_API_KEY` are generic overrides for whichever
provider is active. Only the selected provider's key is ever needed.

`.env` is gitignored and read only on the server — the key never reaches the browser.

**Prompt text is data.** Every instruction the app sends lives in
`prompts.defaults.json` — the golden source of truth. Open **⚙ Settings →
Prompts** to see all of it, edit any block (tone hints, depth hints, length
targets, diagram/image wording, Spark mode text, the image-search judge…), and
**Save prompts**; edits are written to `prompts.local.json` (also gitignored) as
sparse overrides and apply to the next generation. **Reset** on a block deletes
that override, so it reverts to whatever `prompts.defaults.json` says *now* —
including any later prompt fixes — and **Reset all** clears every override. The
groups are sub-tabs (Content, Tone & depth, Outline & subheadings, …), and the
panel's *Preview* builds the exact system/user messages for a chosen mode, tone,
depth and length, so you can see what the model will actually be told. Blocks
marked ⚠ are parsed by the app (numbered-list output, Mermaid/Vega fences,
structured-block fences, callout syntax, `image-search` blocks, the Spark
title line, the image judge's one-word verdict) — editing those can silently
break that feature. The golden file is
read at startup, so editing it by hand needs a server restart; overrides do not.
**Export prompts** downloads your saved override configuration as a JSON file
(only modified blocks are included, so unmodified blocks keep following the
golden file on the destination machine). **Export All** is beside it and
downloads a full `rextbooks-prompts-all` snapshot instead: every block’s
metadata (`group`, `label`, `help`, `tier`, `modified`) plus both its
**current** effective text and **golden source** text, with golden-file
metadata and counts for auditing or archiving the complete prompt setup.
**Import prompts** replaces all current overrides from either file — for a
full Export All snapshot only blocks whose current text differs from its own
golden snapshot are imported, so a newer local golden file is never
overwritten by old unchanged defaults. Useful for moving between machines or
keeping prompt versions.

**Test a prompt before saving it.** Most prose-style blocks carry a **🧪 Test**
button: it opens a dialog showing the golden text beside a fixed sample
output (a short section about a made-up book, or an outline / subheadings list,
built through the real prompt assembly), plus an editable copy of your prompt
and its own sample output. Change the text — e.g. add “Please use a table.” to
the Terminology prompt — and press **Generate sample** to see the effect
without saving; closing copies the edit back into the card so *Save prompts* can
keep it. Only blocks whose effect an ordinary generation can show are offered
(app-parsed rules are not), and the golden sample is cached per model so
re-opening a test is instant. It uses the model you're currently on, so a test
does cost one small generation.


**Or skip `.env` entirely** and configure everything from inside the running
app: **⚙ Settings** in the topbar → pick a **provider**, its **model**, paste
the matching key → **Save**. The model field is a dropdown of known names for
that provider (Gemini currently offers `gemini-4-helium`, `gemini-helium`,
`gemini-3.8-flash`, `gemini-3.6-flash`, `gemini-3.5-flash-lite` and
`gemini-3.1-flash-lite`) and also accepts any other
name the provider recognises, so switching between models to compare speed or
quality is just a pick + Save. Pasting a key and pressing **Enter** (or hitting
**Test key**) saves it immediately — the Save button is only needed for the
other fields. Keys are written to `local_settings.json` next to
the app (also gitignored, also never sent back to the browser) and override
`.env` if both are present — so a packaged build can be handed to someone else
with their own key, without them touching a file. Each provider has its own
key and model, so switching is instant and lossless. If neither is set, the app
opens Settings automatically on first launch.

## Run

```bash
python app.py
```

Open <http://127.0.0.1:5000>.

## Features

- **Tutorial (🎓)** — a guided, spotlighted tour of the whole app: topbar,
  panels, the block toolbar, Spark/Bulk/context, the prompt box, section
  editing. **Next**/**Back** step through it, **Skip** (or `Esc`) ends it
  anywhere, and the button always restarts from the top. It only shows steps
  for things that actually exist right now — with no book open you get the
  topbar/AI-panel tour; open a book with some content and the block-level
  steps join in too.
- **Recursive generation** — outline → subheadings → section content, each step a
  streamed LLM call scoped to the selected block.
- **Notion-style blocks** — drag to reorder, collapse, add, delete, rename inline.
- **Resizable panels** — drag the divider between the Outline and AI Assistant
  panels to resize; double-click it to reset. Remembered across reloads.
- **Recurse (`↳`)** — add a nested sub-topic under any heading/subheading, so trees
  go arbitrarily deep. On a subheading with sub-topics the dock offers a
  **Sub-topics / Content** toggle.
- **Edit section text** — click ✎ on a section for an in-place Markdown editor with
  live preview (`Ctrl/Cmd+Enter` = Done, first `Esc` = cancel). Drag the handle below
  the textarea to resize it (sticks — typing won't snap it back, and the size is
  remembered next time); **⛶** expands the whole editor to fill the screen for
  longer edits (`Esc` exits fullscreen first, a second `Esc` cancels).
- **Reprompt a section** — ↻ on a section, or just select it. When a section already
  has text the dock shows **Replace** (fresh) / **Refine** (revise the current draft).
- **Prompt tags** — pick a **tone** (Technical / Academic / Blog / Conversational /
  Informative / Casual) and **depth** (Beginner / Intermediate / Advanced) in the
  dock; they're added to every generation and saved per book.
- **Custom tones** — click **＋** beside the Tone label to name a tone and describe
  its voice (the dialog is pre-filled with an example you can edit). Custom tones
  save to `local_settings.json` and are mirrored in the browser vault (IndexedDB),
  so they survive a server wipe and are selectable beside the built-ins.
- **Section undo/redo** — after generating a section, use **↶** / **↷** on its
  toolbar to walk back and forward through content generations and edits. Each
  section keeps up to 20 versions with the book, so history survives reload and
  travels with exported/imported JSON.
- **Extra context** — **＋ Add context** in the dock, then click other blocks in the
  outline to feed them to the LLM as reference for the current generation. Ticking a
  heading/subheading auto-ticks its whole subtree; untick any child you don't want.
  The chip row collapses to the top nodes (`Roots +N`). Budget is ~400k chars
  (`REXTBOOKS_CONTEXT_CHARS` overrides it; otherwise sized per provider) — DeepSeek
  v4 and Gemini 2.5 both take ~1M input tokens, so half a textbook of context is
  fine. Per-generation; clears when you pick another block.
- **Bulk generate (`⧉`)** — **⧉ Bulk** in the dock, tick two or more *sibling* blocks
  (same parent, same kind), then **Generate**. Each block is generated by its own
  separate, sequential request — so the model writes each at full length instead of
  splitting one answer — sharing the tone, depth, extra context and an optional
  shared instruction. Its per-block prompt names the full chain of parents above it.
  **⧉ Bulk** and **＋ Add context** work together: switch freely between the two
  pickers (the queued blocks stay listed under **Bulk queue**, removable there),
  and you can tick the very blocks being bulk-generated as context for one
  another — e.g. queue A, B, C and also tick A–D as context, and each of A, B, C
  is generated seeing the *other* three (itself is always excluded automatically).
  Ticking a heading (or a subheading whose children are further subheadings,
  not content) is a shortcut for ticking every one of its children at once —
  still just the one level below it, still all the same kind — instead of
  ticking each by hand. A subheading that already holds its own content still
  ticks itself, so bulk-regenerating several already-written sections works
  exactly as before.
- **Spark (`⚡`)** — cross-breed two blocks. Click **⚡ Spark**, pick exactly two
  blocks, then choose one of ten modes (Cross-Pollinate, Unified Theory, Contrarian,
  Socratic Questioning, Temporal Dimension, Scale Shifting, Metaphor Mapping, Missing
  Node Detection, What If?, Connections Map). Edit the default prompt and generate —
  a new synthesised subheading + section is inserted next to your current selection.
- **Diagrams** — in Advanced, a master toggle plus **frequency** (Low / Medium /
  High) and three engine checkboxes: **Mermaid** (flow / hierarchy / sequence
  diagrams), **Structured blocks** (server-rendered `stats`, `compare`, `steps`
  and `timeline` cards — no JavaScript needed), and **Vega-Lite charts** (`vega`
  JSON fences rendered to SVG in the app and PDF, rasterized in EPUB). When more
  than one engine is enabled, the prompt includes explicit selection guidance:
  structured blocks for headline numbers/comparisons/procedures, Mermaid for
  connected or relational diagrams, and Vega-Lite for quantitative charts with
  axes — preferring the simplest format that fits. Every diagram/chart/structured
  block can carry one italic caption line (`*Figure: …*`), which the app folds
  into a numbered figure caption; clicking a rendered diagram/chart in the preview
  opens a zoom lightbox. Mermaid loads from the CDN's package ESM entry (not
  jsDelivr's `+esm` bundle, whose lazily loaded diagram chunks ignored the
  configured theme), is themed from the current palette, and is prompted to stay
  compact (≤~10 nodes) with labelled arrows and optional `accent` / `muted` /
  `warn` node classes; figures are height-capped so a tall one can't overflow a
  PDF page. The renderer normalizes common small-model mistakes: diagram-type
  fence info strings (`` ```pie `` → `` ```mermaid `` with the declaration on the
  first line), missing closing fences before a caption or next block, `style X
  accent` → `class X accent`, and Vega specs get a landscape default size,
  zero-based bar axes and grouped-bar `xOffset`/`yOffset`; invalid keys inside
  encoding channels are stripped and a stray single-view `resolve` is removed.
  Only the enabled engines are described in a prompt, with a dynamic rule naming
  the enabled and disabled formats. Exported Mermaid and Vega diagrams derive
  their colours from the selected export palette in both PDF and EPUB. Structured
  blocks in PDF/EPUB now mirror the frontend cards: outer tinted card, uppercase
  titles, dashed step separators and timeline dots.
- **Callouts** — an opt-in toggle in Advanced with its own frequency (Low / Medium
  / High), written by the model as Obsidian-style blockquotes (`> [!type] Heading`
  + optional `> body`). The app renders them as rounded tinted cards with Lucide
  icons in the preview, PDF and EPUB, matched to the 13 types in the Callout Notes
  guide: `now`, `attention`, `idea`, `definition`, `follow`, `done`, `ml`, `hint`,
  `mn`, `note`, `eg`, `details`, `cite`. Headings are mandatory and contextual;
  each type is used at most once per generation and nested callouts are
  disallowed. Only those exact IDs exist — an unknown/invented type falls back
  harmlessly to the `note` style (anything malformed remains an ordinary
  blockquote). Markdown export keeps the raw syntax, so the same callouts render
  with your Obsidian Callout Manager setup. Callout text, diagrams, images and
  their captions are visual enrichment and do not count toward the Length prose
  target. The registry lives in `callouts.py` and
  `prompts.defaults.json`. The prompt asks for each type at most once; if the
  model repeats a type anyway, it still renders as a normal callout.
- **Images in sections** — in the editor, **🖼 Image** → paste, drop, upload a file,
  or add a link. Files are stored under `books/assets/<bookId>/`.
- **Independent enrichment quotas** — images, diagrams and callouts each have
  exact frequency ranges that do not change with the **Length** setting or with
  the other categories' frequencies: images and diagrams are Low 1–2 / Medium
  2–4 / High 4–6, and callouts are Low 1–2 / Medium 3–5 / High 5–7. The system
  prompt gives them their own `INDEPENDENT ENRICHMENT QUOTAS` section (separate
  from the style/Length defaults), and `app.py` enforces them after generation:
  it counts image-search blocks, rendered diagrams and rendered callouts, and
  if any enabled count is outside its range, runs up to three full-text
  `shared.quota_repair` feedback rounds before resolving images. The Length
  setting counts prose words only, visual enrichment sits on top of that target,
  and the extension request is told to keep all existing enrichment counts
  unchanged. Body prose stays normal Markdown (lists, tables, bold, italics)
  even when enrichment is enabled — “plain text” restrictions apply only inside
  diagram/structured/Vega blocks, not to the prose around them. Each streaming
  request sends an explicit output-token cap (DeepSeek 32,768, Gemini 65,536,
  overridable with `REXTBOOKS_MAX_OUTPUT_TOKENS`) so replies are not cut short
  by a provider default.
- **Books are private to your browser** — every book is stamped with an id kept in
  your browser's signed cookie, and the API only ever lists/opens/deletes books
  with that id. Opening the hosted app on another device is therefore a clean
  slate; it never shows anyone else's books. Combined with the browser vault below,
  the same browser gets its books back after a redeploy. Moving a book between
  devices is a deliberate action: **Export → JSON + images** on one, **Import** on
  the other (the `.zip` carries the pictures too).
  (Books created before this existed have no owner and stay visible everywhere — on a
  hosted instance the disk is wiped on each deploy, so none survive there.)
- **Custom export palettes survive a server wipe** — palettes you create in the
  Export dialog are saved to `local_settings.json` on the server *and* mirrored in
  this browser's IndexedDB vault (`static/js/local-store.js`). If the server loses
  them after a redeploy/spin-down, the next Export-panel open pushes them back
  with their original keys via `POST /api/palettes/restore`, so books set to a
  custom palette keep matching. Deleting a palette removes both copies. Like
  books, the vault copy is per-browser.
- **Books survive a server wipe** — every book the browser has opened or edited is
  also mirrored in the browser itself (IndexedDB, `static/js/local-store.js`). Saves
  are written there *before* the network call, so an edit still lands if the save
  fails, and anything the server has lost (a redeploy, or a free-tier spin-down that
  erases the container's disk) is pushed back on the next page load — same ids, same
  content, with a `[vault] wrote N book(s) back to the server` line in the console.
  Deleting a book clears it from both places, so it can't come back. Limits: the copy
  is per-browser (another device or a cleared site-data cache has nothing to restore).
- **Images survive a server wipe too** — every image the browser shows (generated
  Wikimedia/Pexels picks and local uploads under `books/assets/`) is mirrored in a
  third IndexedDB store. When a book is opened or restored, any cached image the
  server has lost is pushed back under its original filename via
  `POST /api/books/<id>/assets/<filename>` (gap-fill only), so saved Markdown,
  preview and PDF/EPUB exports keep working after a redeploy. Deleting a book
  clears its cached images as well.
- **Works on a phone** — below 900px wide the two panels become one swipeable,
  scroll-snapping pair (Outline first, AI Assistant one swipe away) with a bottom
  tab bar, a floating **✨ AI for this block** shortcut once a block is selected,
  a collapsed tone/depth/context section so the prompt and Generate stay above the
  fold, and ↑/↓ buttons for reordering (HTML5 drag doesn't fire on touch). The
  topbar there is just the logo, **＋** (new book), 🎓 and **⋮** — Import, Export,
  Delete, Settings and the light/dark toggle live in the ⋮ menu, and each item
  clicks the same hidden button the desktop layout shows, so there is only one
  implementation of each action. Outline rows give the title a full-width line of
  its own with the block tools underneath, so a long heading or a deeply nested
  one wraps normally instead of being squeezed into a one-letter-per-line column.
  Above 900px nothing changes — every mobile rule lives in the same media query,
  and the touch-only rules under `(hover: none)`.
- **Key bundles ("master keys")** — one passcode fills in several provider keys at
  once, for someone who shouldn't be pasting a Gemini key, a DeepSeek key and a
  Pexels key separately. Bundles are configuration you own: `REXTBOOKS_KEY_BUNDLES`
  (JSON, the one to use on a host) or `key_bundles.json` beside the app (gitignored).
  Each person's passcode unlocks **their own** bundle in **their own browser** — a
  signed cookie holds only an opaque bundle id, never the passcode or a key — so two
  people on one instance don't overwrite each other. A bundle that holds keys for
  both Gemini and DeepSeek lets you **switch between them**, and that choice stays in
  your browser rather than changing everyone else's. Enter it via the **🔑 icon
  beside the Settings title** (a small popover, shown only when the server has
  bundles configured); while unlocked, key fields it supplies are disabled because
  writing them would change the shared settings file. Model limits are optional —
  leave them out and every model is allowed. To restrict, name what's **not**
  allowed with `"excludeModels": ["gemini-3.8-flash"]` (or name the only allowed
  ones with `"models": [...]`, or pin one with `"model": "…"`). Settings then
  offers only the surviving models and the server refuses anything else. See the
  Render notes for the JSON shape and a passcode generator.
- **Full prompt debug (admin)** — in the AI dock's **Advanced** section, **Full
  prompt sent to LLM** expands the exact system, outline, context and user
  messages the next generation will send, plus provider/model, message count,
  character/word/token estimates, active quotas and prose floor. Admin-only: the
  endpoint never calls the LLM and returns 403 without admin access.
- **Admin keys** — add `"admin": true` to a bundle and it becomes an admin key.
  Unlocking that passcode in Settings is the only thing that reveals the
  **Prompts**, **Passkeys** and **Usage** tabs; without one they don't exist, and
  the server returns 403 on the prompt/admin endpoints regardless of what the UI
  asks for. (With no key bundles configured at all — a plain local install —
  everything is allowed, since there's no admin to distinguish.) **Usage** shows
  the LLM token totals (prompt/completion/cached/reasoning, per provider and
  model, with a daily today figure) recorded only from the usage block DeepSeek
  and Gemini already include in their normal replies — opening the tab makes no
  API calls. A stopped stream that never received its final chunk isn't counted.
  The **Passkeys** tab is a
  visual editor for the key bundles: pick one from the dropdown, change its
  label/passcode, provider keys and Pexels key, tick exactly which models it may
  use (a checkbox tree per provider: leave a provider unticked to allow all its
  models), toggle Admin, add or delete passkeys — then **Generate key string**
  gives the one-line JSON to paste into `REXTBOOKS_KEY_BUNDLES` (or
  `key_bundles.json`), with a Copy button. Nothing is written by the editor
  itself: the generated string is the change, so you can review it and paste it.
  Because the editor needs the existing keys to be able to regenerate them, its
  endpoint is admin-only and is the one response that includes real keys — never
  send it to anyone without an admin passcode.
- **Export** — **PDF** (15 palettes), **EPUB**, **Pages** (an Obsidian-ready vault
  zip; tick **Diagrams as images** to rasterize both Mermaid and Vega-Lite
  diagrams), **Markdown**, or **JSON + images**
  (a `.zip` holding the book's own JSON plus an `Images/` folder with every picture
  it references, so a re-import keeps the pictures instead of showing broken
  links). **Content to include** in the Export dialog picks which parts of the
  book actually go in the file — tick a heading and its whole subtree comes along,
  untick anything you don't want, same cascading-select as Extra Context; defaults
  to everything. **Import** takes that `.zip` (or a plain `.json` book, the older
  format) from the topbar; a bundle's images are copied into the new book's own
  `books/assets/<new id>/` folder and its `Images/…` links rewritten to match, so
  nothing comes back broken. Every save also drops a
  versioned snapshot in `books/.trash/` (auto-pruned to 8) so a bad edit can't lose
  work — `GET /api/books/<id>/versions`, `POST /api/books/<id>/restore {file}`.
- **Author** — set in **⚙ Settings**; appears on the front page of PDF/EPUB exports
  (and as a byline in Markdown exports).

### PDF export

PDF is rendered by a **headless Chrome / Edge / Chromium** browser, if one is
installed on the machine running the server — no Python package required (Edge
ships with Windows 11, Chrome/Chromium are common elsewhere). The PDF then looks
exactly like the on-screen preview: cover page, table of contents with working
links, and the full palette colour.

The PDF also gets a proper **navigation pane / bookmarks outline** — nesting
every heading and subheading (down to a section's own internal `##` headings)
the same way your outline tree nests, each entry jumping straight to its page.
This comes from Chrome's own `--generate-pdf-document-outline` flag, built from
the real `<h1>`–`<h6>` tags in the rendered page — no extra dependency, and it
tracks pagination exactly (so it's correct even when content reflows across
pages as the book grows). Only the headless-Chrome path builds it; the
WeasyPrint and browser-print-dialog fallbacks below don't.

**Large books are rendered in memory-bounded chunks automatically.** A whole
textbook in one Chromium pass can exhaust a small hosted instance (Render's free
container has 512 MB), so the exporter splits at chapter/major-heading page
breaks, resizes and localises images, renders each chunk in its own browser
pass, and merges the results with `pypdf` — then restores running headers,
page numbers, the outline and clickable contents links across the merged PDF.
The per-pass budget shrinks further when a Linux cgroup memory limit is
detected. Small books still use one pass; the export dialog and output are the
same, and Lite mode compresses each chunk before merging so the peak stays low.

Detection is automatic (`GET /health` → `pdfEngine`). Set `REXTBOOKS_CHROME` to a
browser path to override. As a headless-server alternative you can
`pip install weasyprint` (needs Pango/cairo) — it's used if no browser is found.

If neither is available, the Export dialog's **PDF** option opens a palette-styled
print page and you choose *Save as PDF* (enable *Background graphics*).
**Markdown export always works.**

### EPUB export

`epub.py` builds the `.epub` by hand (no third-party ebook library) — same
palette/typography as the PDF, and a proper nested navigation: both an EPUB3
`nav.xhtml` and an EPUB2-compatible `toc.ncx`, built straight from the book's
heading/subheading tree. Chapters split one-per-top-level-heading, every image
(local or remote) downloaded and embedded as a real file since EPUB readers
don't fetch anything over the network, and CSS that wraps long code/tables and
caps image height so nothing overflows a reader's screen.

**Mermaid and Vega-Lite diagrams are rasterized to PNG, not shipped as live SVG.** One
headless-Chrome pass (loaded from a temp *file*, not the live `/preview` URL —
see below) renders every diagram the same way the PDF/app do, but Mermaid's
SVG output uses `foreignObject` (HTML labels embedded in SVG), 8-digit
alpha-hex colours, and Obsidian-style live renderers can substitute their own
theme, all of which EPUB readers/Pages vaults handle poorly (dropped label
text, solid-black shapes, or the wrong colours are the typical failure). So
instead every Mermaid/Vega diagram gets screenshotted (at 2x for crisp
high-DPI rendering) and embedded as a plain image — same look everywhere, at
the cost of no longer being vector. A book can have 100+ diagrams, so they're
stacked into a handful of tall batch screenshots and cropped apart with Pillow
rather than launching a Chrome instance per diagram (which took minutes on a
130-diagram book; batched, it's under a minute). If Pillow or a headless
browser isn't available, a diagram silently stays as live inline SVG (or, with
no browser at all, plain text) rather than failing the export.

The initial render loads a **temp file**, not the running server's own
`/preview` URL — if it renders from `/preview`, Chrome's request lands back on
the exact request-handler thread that's blocked waiting for Chrome, which
stalls badly under Werkzeug's dev server (a book that exports in under 90
seconds from a file took 4+ minutes hitting the live URL).

## Publishing to GitHub Pages

Rextbooks can publish a whole book as a static, interactive page in a dedicated
GitHub Pages repository. The published site keeps the Rextbooks look — glass
topbar, book picker, collapsible outline, reading pane, scroll-spy, figure
lightbox, themed Mermaid/Vega diagrams — without the AI assistant or editor
chrome, and works on desktop and mobile. A published library has an
`index.html` landing page plus one `books/<slug>/index.html` per book; each
book's export palette is **baked into the page at publish time**, so changing
or deleting a palette later never silently changes an already-published book.

**One-time setup (already done if you configured the Render variables):**

1. Create a **dedicated public repository** for the published library and
   enable **GitHub Pages** with **Source: Deploy from a branch**, branch
   `main`, folder `/docs`.
2. Create a **fine-grained personal access token** limited to that repository
   with **Contents: read & write** (and nothing else).
3. Set these environment variables (`.env` locally, **Environment** on Render):

| Variable | Required | Meaning |
| --- | --- | --- |
| `REXTBOOKS_PUBLISH_GITHUB_TOKEN` | yes | Fine-grained PAT with Contents: read & write on the Pages repo. Never sent to the browser. |
| `REXTBOOKS_PUBLISH_GITHUB_REPO` | yes | `owner/repository` of the dedicated Pages repo. |
| `REXTBOOKS_PUBLISH_GITHUB_BRANCH` | no | Branch Pages serves. Default `main`. |
| `REXTBOOKS_PUBLISH_GITHUB_PATH` | no | Folder Pages serves. Default `docs`; set to an empty string for the repo root. |
| `REXTBOOKS_PUBLISH_BASE_URL` | no | Public site URL override (no trailing slash), e.g. a custom domain. Derived as `https://<owner>.github.io/<repo>` (or `https://<owner>.github.io` for `<owner>.github.io`) when omitted. |

The **Publish** button (and **⋮ → Publish to library** on phones) appears in
the topbar once publishing is configured **and** you have admin rights:
a local single-user install is always admin, while a hosted instance with key
bundles needs an admin bundle unlocked. The token is only read by the server;
`GET /api/publish/status` returns just the repo/branch/folder/URL details.

**Publishing a book:**

1. Open the book, click **Publish**, pick a web address (`slug`, lowercase
   letters/numbers/hyphens; the page lives at `<library>/books/<slug>/`) and a
   **Colour skin**, then click **Publish book**. The dialog shows the target
   repository, branch, folder, library URL, chapter/section counts and the
   final page URL before anything is sent.
2. The server builds the static pages and copies the book's images into
   `books/<slug>/assets/` — local `/assets/<book>/...` images are resized and
   recompressed (opaque PNGs become JPEG; transparent PNGs stay PNG), remote
   images are fetched once and stored with the site, and data URIs stay inline.
   A generated `books.json` manifest records the library, plus the shared
   library `index.html`, `assets/publish.css`, `assets/publish.js`,
   `assets/favicon.svg` and `.nojekyll`.
3. **Republishing updates the same published book in place** (matched by the
   book's internal id) — use the same slug to update it, change the slug to
   move it (the old `books/<old-slug>/` folder is removed), or change the skin
   to restyle only that book. Other published books are preserved; using a slug
   that belongs to a different book is rejected with a clear 409 error. The
   result shows the live URL, the GitHub commit, and a reminder that GitHub
   Pages can take about a minute to refresh.

Publishing commits through GitHub's Git Data API with `base_tree` and a
non-force ref update, so it only adds/updates/deletes files under the
configured publish path: the target book's own folder, the shared library
page/manifest/skin assets, and — on a slug rename — that same book's old
folder. Files outside the publish folder (README, workflows, other branches,
etc.) are never touched, and unchanged files are skipped by blob SHA. An empty
repository is bootstrapped with its first commit and branch; concurrent
library changes are retried rather than force-pushed. Both publish routes are
admin-gated and owner-scoped, and build failures never delete the existing
published copy.

> Published pages are **public** on GitHub Pages. Keep the Pages repo separate
> from the private app repo, and treat the publishing token as a secret. On
> Render, values typed into ⚙ Settings are lost on restart — put the publish
> variables (and keys) in the service's Environment settings.

## Packaging a copy for someone else

`launcher.py` is the entry point for a zero-install handoff: it starts the
server without the dev reloader, opens the person's browser to it, and (on
Windows) drops a desktop shortcut with a proper icon the first time it runs —
built from wherever the folder actually ends up, so the whole thing can be
copied, renamed, or moved and it still works. If it's already running,
launching it again just opens another tab instead of erroring.

It runs on **port 5001**, not 5000 — deliberately different from the dev
server's port, so a packaged copy left running in the background (it launches
via `pythonw.exe`, with no console window and nothing in the taskbar to
notice) can never silently squat on the dev server's port and serve stale
content under it without anyone realizing.

The actual package is a **portable folder**, not a compiled `.exe` — Windows'
Smart App Control (on by default on most new Windows 11 installs) silently
blocks unsigned executables with no user override, which killed a PyInstaller
build in testing. A folder containing the official embeddable Python
distribution + the app's dependencies pre-installed + `launcher.py`, launched
via a `.vbs` that calls the (already Microsoft-signed) `pythonw.exe`, sails
through that same policy untouched — same one-click experience, no install
step, no console window.

To rebuild it:

```bash
# 1. Fetch the embeddable Python build matching your venv's version from
#    https://www.python.org/ftp/python/<version>/python-<version>-embed-amd64.zip
#    and unzip it into dist-portable/Rextbooks/python/

# 2. Point it at a sibling lib folder — edit dist-portable/Rextbooks/python/python312._pth
#    to add "..\pylibs" (relative to the python/ folder) as an extra line.

# 3. Install the runtime deps into that folder (not the app's own .venv):
pip install --target dist-portable/Rextbooks/pylibs --no-compile \
  Flask requests python-dotenv Markdown

# 4. Copy every .py file in the project root (app.py, config.py, epub.py,
#    export.py, etc.), templates/, static/, launcher.py, and an .ico into
#    dist-portable/Rextbooks/, then zip it.
```

No `.env` or `local_settings.json` goes into the package — the recipient
pastes their own key into **⚙ Settings**, which opens automatically the first
time there's no key configured at all.

## How it works

### Backend (Flask)

| File | Role |
| --- | --- |
| `app.py` | Routes: pages, book CRUD, SSE generation, render, images, export |
| `config.py` | Loads `.env`; provider presets, active provider/model/key selection |
| `llm.py` | Streaming + plain Chat Completions calls, for any OpenAI-compatible provider (DeepSeek, Gemini, …) |
| `deepseek.py` | Deprecated alias for `llm.py` |
| `prompts.py` | Prompt assembly (RULES vs overridable DEFAULTS), tone/depth, refine, context, templates — the text itself comes from `prompts.defaults.json` |
| `prompt_store.py` | Loads the golden prompt text + sparse user overrides; reset/save for Settings → Prompts |
| `prompt_demo.py` | Fixed sample request builder for the Settings → Prompts Test button (golden vs candidate through real prompt assembly) |
| `callouts.py` | Obsidian-style callout registry, Markdown → callout HTML, word-count stripping, export CSS |
| `structured_blocks.py` | Server-rendered `stats` / `compare` / `steps` / `timeline` blocks + export CSS |
| `images.py` | Validate + store section images (magic-byte sniff, size caps) |
| `palettes.py` | The 15 export colour palettes |
| `export.py` | `book_to_markdown` / `book_to_html` / `book_to_pdf` (recursive, any depth) |
| `bundle.py` | `book_to_bundle` — the JSON export's `.zip` (book JSON + `Images/`), and the unpack/rebind side the import route uses |
| `epub.py` | `book_to_epub` — nav.xhtml + toc.ncx, embedded images, rasterized Mermaid/Vega diagrams |
| `pages.py` | Obsidian-style Pages `.zip` export (optional diagrams as images) |
| `compress.py` | Lite-mode image compression (PDF post-pass + EPUB/bundle bytes-in-bytes-out) |
| `publish.py` | Static GitHub Pages builder + incremental GitHub Git Data API publisher |
| `tones.py` | Built-in and custom tone registry (custom tones stored in `local_settings.json`) |
| `pdfgen.py` | Renders a URL to PDF via a headless Chrome/Edge/Chromium; also dumps the post-JS DOM for EPUB |

Books are `books/<id>.json`. The browser owns the tree and PUTs the whole book
(debounced, serialized autosave); the server just reads/writes files. Set
`BOOKS_DIR` to keep books elsewhere (tests use this so they never touch `./books`).
`node` types nest freely: `heading` → `subheading` → `subheading` → … → `section`.

### Frontend (`static/`, no build step — native ES modules)

| File | Role |
| --- | --- |
| `js/api.js` | fetch wrappers, SSE reader, image upload, export hrefs |
| `js/store.js` | in-memory tree, mutations, section history/undo-redo, settings, serialized autosave, pub/sub |
| `js/local-store.js` | IndexedDB vault for books, assets, palettes and tones; restores copies lost by the server |
| `js/prompts.js` | templates, "selected block → mode" mapping, tone/depth lists |
| `js/block.js` | one block: toolbar, collapse, section render + Markdown editor + image panel |
| `js/mermaid-render.js` | lazy-loads mermaid.js, renders `pre.mermaid` blocks, themed + cached |
| `js/vega-render.js` | lazy-loads vega-embed, renders `pre.vega` charts to SVG, themed + cached |
| `js/figure-zoom.js` | click-to-zoom lightbox for rendered diagrams/charts in the preview |
| `js/tree.js` | recursive render, native drag-and-drop, edit lock |
| `js/ai-dock.js` | right panel: target, tone/depth, Sub-topics/Content, Replace/Refine, context + Spark, streaming |
| `js/export-panel.js` | export modal: PDF/EPUB/MD/Pages/JSON-bundle + palette swatches |
| `js/publish-panel.js` | admin Publish dialog: slug, palette snapshot, publish to GitHub Pages |
| `js/spark-panel.js` | Spark modal: two sources, ten modes, prompt, streaming, node insertion |
| `js/main.js` | bootstrap, book switching, import |
| `js/book-picker.js` | custom-styled book switcher (a native `<select>`'s dropdown can't be skinned) |
| `js/mobile-view.js` | syncs the phone bottom tab bar with the native swipe carousel |
| `js/mobile-menu.js` | phone ⋮ menu that clicks the hidden desktop action buttons |
| `js/tour.js` | the 🎓 Tutorial — spotlighted, step-by-step walkthrough |
| `js/settings-panel.js` | ⚙ Settings modal — provider, model, per-provider API keys, author |
| `js/passkeys-panel.js` | admin Passkeys tab — key-bundle editor and key-string generator |
| `js/usage-panel.js` | admin Usage tab — recorded LLM token totals (no external calls) |
| `js/resize.js` | draggable divider between the Outline and AI Assistant panels |
| `css/style.css` | mint-green base, translucent teal glass panels, shine + iridescence |

### Node types

`heading` → `subheading` (nests any depth) → `section`. Generating content for a
subheading creates or updates its single `section` child.

### The AI dock

The **mode** is decided by what block is selected, not by the prompt text:

- nothing selected → **outline** → creates top-level headings
- a heading selected → **subheadings** → creates subheadings under it
- a subheading / section selected → **content** → writes/updates the section body

The prompt textarea is pre-filled and editable. Each mode's system prompt in
`prompts.py` is split into **RULES** (invariants the app depends on — parseable
list output, section scope, no stray top-level headings; always enforced) and
**DEFAULTS** (house style — length, structure; the editable prompt overrides
these). The image, diagram and callout frequency quotas are a separate
`INDEPENDENT ENRICHMENT QUOTAS` section: images/diagrams are Low 1–2, Medium
2–4, High 4–6, and callouts are Low 1–2, Medium 3–5, High 5–7. `app.py` counts
the rendered/requested enrichment items after generation and runs bounded
quota-repair feedback rounds if any enabled count is out of range, so neither
Length nor one category's frequency can change another's range. Editing the
prompt still can't change which node type a mode creates — that's enforced in
`app.py`, not the prompt. **Reset** restores the default text.

The **Length** setting counts *prose* words only: the closing **Summary** and
**Terminology** sections, callouts, diagram blocks and figure captions,
image-search blocks/images and their captions are all extra and sit on top of
the target, both in the prompt text and in the app's own under-length check.
`_body_word_count` in `app.py` drops the trailing recap sections before calling
`_prose_word_count`, which strips callout blocks, fenced code (diagrams,
Vega-Lite, structured blocks, image-search requests), Markdown tables, figure
captions and Markdown images. So visual enrichment can't inflate the word count
or cause a section to reach its target with a short body. The floors are Low
200, Medium 600 and High 1700 prose words; when a finished section is short,
`shared.length_extension` asks for new prose only, `_splice_extension` inserts
that addition before any closing Summary/Terminology tail (so the recap stays
at the end and the added prose is counted), and quotas are checked again
afterward. Quota repairs run before the length check, so a whole-text repair
cannot silently shorten the prose after the floor has passed.
