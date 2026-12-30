# Change Log

Changes made to Rextbooks by Claude Code, most recent first. Entries below
2026-09-20 are reconstructed after the fact from conversation history and
file-modification timestamps (git commits during this period bundled many
changes into a couple of commits, so exact per-feature times aren't all
independently verifiable) — dates are accurate, times are best-effort.
From 2026-09-20 onward, entries are logged at the time each change is made.

---

## 2026-12-30 14:31 (Settings → Prompts: Export All button)

- Added a full prompt-config export alongside the existing sparse **Export
  prompts** button. `prompt_store.export_all()` returns format
  `rextbooks-prompts-all` (version 1, `exportedAt`, `counts` total/modified/
  unmodified, `goldenMeta`, and `blocks` keyed by block id with `group`,
  `label`, `help`, `tier`, `modified`, `golden` and `current` text for every
  block — 125 at present). New admin-only `GET /api/prompts/export-all` serves
  it as `rextbooks-prompts-all-YYYY-MM-DD.json` with `Cache-Control: no-store`.
- Settings → Prompts now has **Export All** immediately after **Export
  prompts** (`#prompts-export-all`, wired through `api.js`/`prompts-panel.js`/
  `main.js`); it downloads the full JSON and reports how many blocks were
  exported and modified, warning if unsaved textarea edits exist. The panel
  help note explains full vs sparse export.
- Import now also accepts `rextbooks-prompts-all` files: `overrides_from_full_export`
  keeps only blocks whose `current` differs from that snapshot's own `golden`
  text, so restoring a full snapshot carries deliberate edits without
  overwriting newer local golden text with old unchanged defaults. Sparse
  `rextbooks-prompts` import is unchanged.
- Tested with a Flask test client (125 blocks; counts and metadata; override
  reflected in current but golden preserved; full-export round-trip restores
  only the modified override; stale export golden snapshot yields zero
  overrides; malformed full format 400; non-admin 403) and a scratch browser
  (button order/label, help note, click downloads and status `Exported all 125
  prompts (current + golden source; 0 modified)`). Python/JS syntax checks
  passed; synced `app.py`, `prompt_store.py`, `templates/index.html`,
  `static/js/api.js`, `static/js/prompts-panel.js`, `static/js/main.js` to
  `dist-portable/Rextbooks/` and restarted local (5000) and portable (5001)
  servers; both serve the new button and JS.

## 2026-12-29 15:27 (Full-prompt preview scrollbars)

- Fixed the admin **Full prompt sent to LLM** box clipping its messages: the
  message cards were flex children with `overflow: hidden` and default
  `flex-shrink: 1`, so they were silently squashed to fit the 46vh container
  instead of overflowing, leaving their text clipped and preventing the
  container from ever becoming scrollable. `.ai-full-prompt-msg` now uses
  `flex: 0 0 auto`, and `.ai-full-prompt-messages` keeps its own vertical
  scrollbar; `.ai-body` also got explicit `flex: 1 1 auto; min-height: 0` so
  the whole AI dock panel reliably scrolls down to the last controls/panel.
- Browser-verified: three 984px cards inside the 414px message pane now scroll
  fully (`scrollTop` reaches 2556) and the outer AI body reaches its bottom;
  synced `static/css/style.css` to `dist-portable/Rextbooks/` and confirmed
  both local servers (5000/5001) serve the fix.

## 2026-12-29 11:45 (Prompt reliability, custom tones, undo/redo, Helium, prompt debug, token caps)

- **Prose Markdown preserved with enrichment enabled**: added golden blocks
  `content.rules.prose_markdown` and `shared.prose_reminder` (the latter is
  always the final system block when images/diagrams/callouts are active) so
  the repeated “plain text only” wording in diagram/structured/Vega guides is
  explicitly scoped to their code blocks, not to the surrounding prose;
  `shared.quota_repair` and `shared.length_extension` now also require
  preserving/matching existing Markdown formatting. Live DeepSeek check with
  callouts+enrichment enabled now produces bullets/tables/bold/italics again
  (previous run had zero bold); prompt size with all enrichment ~6.3k tokens.
- **Explicit output-token caps**: `config.py` presets now carry
  `max_output_tokens` (DeepSeek 32768, Gemini 65536) and
  `get_max_output_tokens()` honours `REXTBOOKS_MAX_OUTPUT_TOKENS`;
  `app._stream_chat_response` passes `max_tokens` on every `llm.stream_chat`
  round (main content, continuation, quota repair). Fake-stream test confirmed
  `max_tokens: 32768` reaches the provider call and the stream finishes with
  `done` + `truncated: false`.
- **Gemini Helium models**: added `gemini-4-helium` and `gemini-helium` to the
  Gemini preset list (both confirmed present in the Google model list with
  1M input / 65536 output tokens). Local Gemini key now returned HTTP 401, so
  no live Gemini generation was run; DeepSeek live generation was tested.
- **Custom tones**: new `tones.py` registry + `config.py` storage in
  `local_settings.json` (`customTones`, key `custom-tone-<10hex>`, max 50,
  label ≤40, description ≤2000); new `GET/POST /api/tones`,
  `POST /api/tones/restore` (gap-fill) and `DELETE /api/tones/<key>` routes;
  `prompts.tone_hint()` resolves custom tone descriptions. Frontend adds a
  `＋` beside Tone opening a modal pre-filled with an example description;
  created tones appear as chips and are mirrored in IndexedDB
  `local-store.js` DB version 4 (`tones` store), restored after a server wipe.
  Browser and backend create/delete/restore/reload tests passed.
- **Admin full-prompt debug**: refactored generation request assembly into
  `app._prepare_ai_generation()` and added admin-only
  `POST /api/ai/prompt-preview` (never calls the LLM) returning exact messages
  + provider/model/mode/quota/word-floor/token metadata. AI dock Advanced now
  has an admin-only **Full prompt sent to LLM** dropdown showing each message
  and metadata; `GET /api/settings` gained `admin: _is_admin()` so local
  no-bundle installs show admin controls (previous `key_bundle_info().admin`
  was false locally), with `settings-panel.js`/`main.js`/`ai-dock.js` updated.
  Verified 200 for admin, 403 for non-admin bundles, and browser rendering.
- **Section undo/redo**: `store.js` keeps per-section `history` (`versions`/
  `index`, up to 20 versions, seeded with the prior content including empty),
  `setContent` records edits, `undoSection`/`redoSection` step it; `block.js`
  renders ↶/↷ on section toolbars when history exists. History rides in the
  section node so it persists in book JSON/vault; browser test generated A/B,
  undid/redid, reloaded and confirmed history remained.
- **Docs/cleanup**: README and `experiments/render/README.md` updated for
  Helium, custom tones, undo/redo, prompt debug, prose rules and
  `REXTBOOKS_MAX_OUTPUT_TOKENS`; `.env.example` and `CLAUDE.md` architecture
  notes updated; repaired pre-existing corrupted backend/frontend file tables
  in README while editing it. Local-store DB 4 openDb timeout guard added so a
  stale tab cannot block app boot. JS syntax checks, golden prompt JSON checks
  and Python compile/import checks passed.
- **Portable sync + restarts (11:52)**: copied every changed backend/template/
  frontend file (including new `tones.py`) into `dist-portable/Rextbooks/` and
  verified SHA-256 matches + embedded-Python compile/import; stopped the
  scratch 5099 server and removed its temp data; restarted the local dev server
  on 5000 and portable launcher on 5001; smoke-tested `/health`, `/api/tones`,
  `/api/settings` admin flag, and new template/JS hooks on both.

## 2026-12-28 17:00 (Published library landing-page copy)

- Updated the generated published-library hero in `publish.py`
  (`_library_page_html`): heading is now **"Rextbooks, published as a living
  library."** and the blurb is now **"Rextbooks-generated knowledge hub.
  Generated recursively. Enriched with images, diagrams, charts and callouts."**
  followed by a line break and **"Published as fast, interactive static books.
  Switch between books from the topbar and explore."**
- Verified `build_library_files` emits the new copy and no longer contains the
  old heading; copied `publish.py` to `dist-portable/Rextbooks/` and compiled
  it with the embedded Python. The already-published `BookShelf` library page
  updates on the next publish/republish after this code is deployed.

## 2026-12-28 15:20 (Production GitHub Pages publishing)

- **New backend** (`publish.py`): builds a static published library from the
  real book tree — shared library page (`index.html`), `books.json` manifest,
  `.nojekyll`, shared skin assets (`static/publish/publish.css`/`publish.js`
  moved from the approved sample, so production and the experiment share one
  copy), and per-book `books/<slug>/index.html` + `books/<slug>/assets/*`.
  Uses `rendering.render_markdown` so callouts, structured blocks and diagrams
  match the app; each book's export palette is snapshotted into the manifest
  and baked as inline CSS variables (`skin_tokens`) at publish time. Publish
  images are resized to 1800px max edge and recompressed with Pillow: opaque
  PNGs convert to JPEG (far smaller/faster than PNG `optimize=True`),
  transparent PNGs preserve alpha, remote images are fetched once, local
  `/assets/<book>/...` paths and data URIs work. Benchmark on the largest book
  (The Mind as a Machine, 89 sections): **60s / 18.0 MB → 13.7s / 12.1 MB**.
- **Incremental, non-destructive GitHub sync** (`GitHubClient`): uses GitHub's
  Git Data API with `base_tree`, skips unchanged blobs by git SHA, creates
  blobs + tree entries only for changed/new files, deletes stale entries only
  under the target book's folder (and the old folder when a slug is renamed),
  creates a commit and updates the branch non-force. Bootstraps an empty repo
  (initial commit + branch); retries non-fast-forward ref updates up to 4
  times; rejects a slug owned by a different book id with 409; merges the
  manifest so other published books stay untouched. Config from env:
  `REXTBOOKS_PUBLISH_GITHUB_TOKEN` (fine-grained PAT, Contents read/write),
  `REXTBOOKS_PUBLISH_GITHUB_REPO`, optional `..._BRANCH` (main),
  `..._PATH` (docs), `..._BASE_URL` (derived from repo when omitted), plus
  `REXTBOOKS_PUBLISH_GITHUB_API` for test overrides.
- **Routes** (`app.py`): `GET /api/publish/status` (browser-safe status, never
  the token), `GET /api/books/<id>/publish-info` and
  `POST /api/books/<id>/publish` — admin-only via `_is_admin()`/`_admin_only()`
  and owner-scoped via `store.get_book(..., owner=_owner())`; publish errors
  return JSON with the right status, unexpected failures log and return
  generic 500 JSON.
- **Frontend**: Publish button in the topbar (plus `⋮ → Publish to library` on
  mobile) appears only when publishing is configured and an admin bundle is
  unlocked; `settings-panel.js` gained an `onAdminChange` callback so
  unlocking/locking an admin bundle updates it live. New
  `static/js/publish-panel.js` + `api.js` wrappers + `#publish-modal` show the
  target repo/branch/folder/library URL, slug with live URL preview, palette
  swatches (with vault restore/synthetic snapshot for deleted custom palettes),
  chapter/section counts, validation, result link/commit metadata and
  "Update published copy" state; successful publish saves the chosen palette to
  the book's settings. Also fixed the mobile topbar rule to hide `#btn-publish`
  below 900px (the menu item is the phone entry point).
- **Docs**: README new "Publishing to GitHub Pages" section (setup, env
  table, workflow, safety guarantees); `.env.example` and
  `experiments/render/README.md` env tables updated with the publish vars;
  `CLAUDE.md` architecture + portable-sync notes updated.
- **Tests**: compile/import clean; fake GitHub REST server integration covered
  empty-repo first publish, second book preserving the first, slug rename
  deleting old folder + stale assets, slug conflict 409, non-fast-forward
  retry, manifest/library contents and blob skipping; Flask scratch server
  (isolated books dir, test key bundles) verified admin/user gating, token
  never exposed, owner isolation (404 for another browser's book), bad
  palette, empty-book publish and UI unlock revealing Publish without reload;
  browser test of the Publish modal (validation error, palette selection,
  publish, result link/commit, Update label) and of the generated static site
  (two books, images, Mermaid SVGs, outline, book picker, skins, library page).
  Portable copy synced (`publish.py` + changed app/template/static files) and
  local dev/portable servers restarted cleanly on ports 5000/5001.

## 2026-12-28 14:46 (Published-book static skin sample — GitHub Pages direction)

- **New experiment** (`experiments/publish-sample/`): built a static sample of
  the proposed published-book HTML skin (no production app files changed).
  `build.py` reads partial excerpts from three real books (The Mind as a
  Machine, Business Management, Herbs and Healing), renders their Markdown via
  `rendering.render_markdown`, resizes/copies selected local images, and writes
  a self-contained site under `site/` plus a `books.json` manifest.
- **Published UI** (`src/publish.css`, `src/publish.js`): same glass topbar and
  custom book picker as the app; the AI dock is removed and replaced by a wide
  reading pane next to the collapsible outline tree (same chevrons, expand/
  collapse-all, section rows). Adds section jump links, scroll-spy active
  highlight, breadcrumb path, reading-progress bar, mobile outline drawer,
  figure lightbox, and themed Mermaid/Vega rendering from CSS variables.
- **Baked colour skins**: each book page gets its export palette baked into
  inline CSS variables at publish time (computed for readable contrast): The
  Mind as a Machine = `popular`, Business Management = `exclusive`, Herbs and
  Healing = `midnight` (dark). Switching books via the topbar loads that book's
  page and changes the whole skin; the library page previews each book's skin
  in its card and manifest (`books.json`) stores the palette key/roles.
- **Sample checks**: built site (~1.9 MB, 3 books, 11 excerpt sections) and
  verified in headless browser at 1280×900 and 390×844: all images load, all
  Mermaid diagrams render/theme per palette (wide diagrams keep natural width
  and scroll instead of collapsing to 300 px), book picker navigation changes
  skin, outline collapse/expand and section-jump scroll/active state work,
  lightbox opens/closes, mobile drawer works, no horizontal page overflow.
  README added; preview server on 5098 for viewing.

## 2026-12-27 14:00 (Render large-PDF chunking + Pages Mermaid/Vega rasterization)

- **Problem 1 — large PDF exports crashed the Render site.** A whole textbook in
  one headless-Chrome pass exceeded Render's free 512 MB container: the renderer
  held every image bitmap and diagram SVG in memory at once, and an OOM killed
  the service. `export.py` now splits large books into memory-bounded browser
  passes:
  - `book_to_html` was factored into `_book_html_parts` / `_html_shell`;
    `_split_chapter_for_pdf` splits at page-breaking `h2.major-heading` headings,
    `_split_oversized_pdf_segment` splits one huge heading subtree at h3-h6 as a
    last resort, and `_pdf_chunk_plan` packs segments under per-pass limits.
  - `_pdf_chunk_limits` reads Linux cgroup v2/v1 memory limits (when present):
    ≤700 MB containers (Render free 512 MB) get 110k HTML chars / 5 images /
    9 diagrams / 1200 px per pass; ≤1500 MB gets 150k / 6 / 12 / 1300 px;
    otherwise 180k / 8 / 18 / 1400 px.
  - `_localise_pdf_images` / `_pdf_image_target` resolve local `/assets/...` and
    remote images to resized local temp files (fetched once per source across
    chunks) so Chrome never decodes full-size photos or re-fetches assets.
  - `_render_chunked_pdf` renders each chunk as a `file://` page (cover + TOC in
    chunk 0 only), compresses each chunk immediately when Lite is on
    (`chunked_lite_done` skips the global post-merge compress), then `_merge_pdfs`
    merges the chunk PDFs with pypdf, preserving each chunk's outline.
  - After merging, the existing page-number and running-header passes run on the
    full PDF; `_restore_toc_links` rebuilds contents-page link annotations from
    `_toc_heading_titles` (all TOC levels 1-3) and the outline page map, stripping
    the partial chunk-0 links first. `_assert_rendered_book` and the small-book
    single-pass preview-URL path are unchanged.
- **Problem 2 — Pages "Diagrams as images" left diagrams in Obsidian's live
  rendering/theme and did not rasterize Vega.** `pages.py` now rasterizes both
  Mermaid and Vega-Lite fences: `_rasterize_book_diagrams` renders the book once
  through the shared headless-Chrome DOM dump and `epub._rasterize_all_mermaid`
  (all kinds), then `_replace_diagram_fences` swaps each ` ```mermaid ` /
  ` ```vega ` fence for `![[image.png]]` (or leaves it live when that figure
  failed). `_pages_render_order` reorders each node's children to put its own
  section before nested subheadings, matching Pages' note-writing order so
  image↔fence positional matching stays correct for nested trees. Separately,
  `epub._rasterize_all_mermaid`'s filtered-`kinds` replacer no longer consumes an
  iterator entry when skipping a non-selected figure kind (an exhausted iterator
  used to abort the whole rasterization pass). Export dialog hint updated.
- **Tests**: forced 3-chunk synthetic PDF (book with Mermaid, local image, two
  chapters): 5 pages, 5 TOC link annotations pointing at the right pages
  (2,2,3,4,4), outline/headers/page numbers correct; same with Lite on;
  single-pass small book through the live scratch preview URL still renders;
  earlier full Business Management chunked export (13 chunks, 450 pages,
  36.2 MB, outline 93 entries, headers/numbers) and 512-profile chunk-count
  checks stand; pypdf merge of a 450-page/36 MB PDF peaked ~98 MB Python
  allocations. Pages mixed Mermaid+Vega probe produced two PNGs and zero live
  fences; nested-tree probe verified Parent→img1 (own section), Nested
  child→img2, Leaf→img3; viewed rasterized Mermaid and Vega PNGs to confirm
  themed rendering (Mermaid flowchart, Vega bar chart with axes/bars). Docs
  updated (`README.md`, `CLAUDE.md`, `experiments/render/README.md`); portable
  copy synced, dev server (port 5000) restarted, and the desktop-shortcut
  portable local instance (port 5001) restarted with the updated files.

## 2026-12-26 08:50 (Length counts prose only; visual enrichment no longer shortens the text)

- **Problem**: with independent image/diagram/callout quotas enabled, the model was
  counting visual enrichment toward the Length target, so high enrichment settings
  produced a much shorter body while the total response word count looked right
  (e.g. `HHH-Low` had 357 prose words but 752 total words; `HLL-Med` 777 prose /
  936 total; `HHH-Med` 334 prose before extension).
- **Prompt changes** (`prompts.defaults.json`): all three
  `content.defaults.length.*` blocks now define Length as **prose only** and say
  callouts, diagrams, image requests and all captions sit on top; never shorten
  the prose for enrichment. The quota header, all nine individual frequency
  blocks, `shared.precedence`, `shared.quota_repair`, `content.defaults.summary`
  and `content.defaults.terminology` repeat that visual enrichment is extra to
  the Length word count. `content.defaults.length.*` only asks for enrichment
  when a quota is enabled (so disabled-feature prompts still don't suggest
  adding visuals). `shared.length_extension` now asks for new prose only and
  states it is inserted before any closing Summary/Terminology automatically.
- **Prose-only counting** (`app.py`): `_prose_word_count` now also strips
  `*Figure:` caption lines and Markdown images (plus a following italic
  caption/attribution line), in addition to callouts, fenced code (diagrams,
  Vega-Lite, structured blocks, image-search blocks) and Markdown tables.
  `_body_word_count` uses a new `_recap_tail_start` helper to drop trailing
  Summary/Terminology headings. `_LENGTH_MIN_WORDS` raised to
  `{"Low": 200, "Medium": 600, "High": 1700}` (the bottom of each prompt
  range) so every Length setting has a prose floor even with high enrichment.
- **Enforcement order + extension placement** (`app.py`): quota enforcement
  moved ahead of the length floor in the finished branch of
  `_stream_chat_response` (so a whole-text quota repair cannot shorten prose
  after the floor passed), then the length check runs; after a length extension
  the loop rechecks quotas and length. The extension prompt receives `{needed}`
  (computed as `max(120, floor - written + 150)`) so the model adds roughly the
  gap rather than 500 words for a 50-word gap. `_splice_extension` inserts the
  extension output before a closing Summary/Terminology tail (otherwise the
  recap was buried mid-section and `_body_word_count` kept cutting at the old
  recap, ignoring the added prose). A partial extension from a cut-off response
  is also spliced and quota-checked.
- **Tests**: unit checks confirmed prose counting excludes callouts, diagram
  fences/captions, image-search blocks, Markdown images/attribution and table
  rows, and `_splice_extension` moves an addition ahead of Summary/Terminology;
  the 81-combination prompt invariance and `prompt_demo` golden check passed
  (123 blocks, 54 testable, 0 failures; `{needed}` renders). Live
  `gemini-3.5-flash-lite` scratch-server runs with the final code (prose /
  total words, enrichment counts):
  - Low: LLL-Low 233 / 510 (1/1/2) vs HHH-Low 273 / 744 (4/4/6).
  - Medium: LLL-Med 725 / 1048 (1/1/2, extended from 487) vs HHH-Med
    816 / 1474 (4/4/6, extended from 519).
  - High: LLL-High 1797 / 2163 (1/1/2, extended from 1090) vs HHH-High
    1826 / 2489 (4/4/7, extended from 898).
  In every pair the prose stayed inside its Length range and barely changed
  between low and high visual enrichment, while total words moved by hundreds
  of enrichment words. (One transient Gemini 503 during a retry was ignored;
  the retry succeeded and is the result recorded above.) Docs updated
  (`README.md`, `CLAUDE.md`); portable copy synced and dev server restarted.

## 2026-12-25 10:06 (independent, enforced image/diagram/callout quotas)

- **Decoupled quotas** (`prompts.py`, `prompts.defaults.json`, `app.py`):
  images and diagrams now target Low 1-2 / Medium 2-4 / High 4-6; callouts
  target Low 1-2 / Medium 3-5 / High 5-7. The old frequency blocks were
  rewritten as hard, self-contained quota statements with no "scale down for
  a short subsection", "sparingly", "never force", "where it genuinely helps"
  or per-feature maximum ambiguity. `prompts.py` no longer appends frequency
  text among the ordinary DEFAULTS; it emits a separate
  `INDEPENDENT ENRICHMENT QUOTAS` section after the Length default, listing
  only enabled categories in fixed images → diagrams → callouts order (the
  section header is the new `shared.frame.quotas_header` block). Image quotas are now
  emitted only when `useImages` is actually on — previously the image
  frequency text (which asked for `image-search` blocks) leaked into the
  prompt even with images off. `content.defaults.diagram_choose.rule`,
  `content.defaults.diagram_blocks`, `content.defaults.callout_guide` and
  `content.rules.image.search` were adjusted to stop telling the model to skip
  optional decoration, and `shared.precedence` now states the quotas are fixed
  relative to Length and each other. `shared.length_extension` tells the
  under-length extension not to add/remove images, diagrams or callouts.
  Also repaired the Vega format-guide example, whose `"year"` field had been
  left corrupted by an earlier prompt edit.
- **Enforcement** (`app.py`): `_enrichment_counts` counts image-search blocks
  plus rendered Mermaid/Vega/structured diagrams and rendered callouts via
  `render_markdown`; `_quota_feedback_prompt` builds concrete add/remove
  instructions (new `shared.quota_repair` golden block). After the initial
  stream and any length extension, `_stream_chat_response` runs up to
  `MAX_QUOTA_REPAIRS = 3` full-text feedback rounds on content generations
  (skipped for refine and for disabled categories), emits each accepted
  revision as a `revise` event/status, counts its tokens in the existing usage
  totals, and then resolves images as before. `/api/ai/generate` computes
  independent targets from `prompts.quota_bounds` and passes them in.
- **Tests**: assembled prompts for all 3×3×3×3 = 81 combinations of
  Length × image × diagram × callout frequencies; each quota line had exactly
  one text per frequency independent of the other settings, disabled
  features produced no quota section/quota, and the `prompt_demo` golden
  check passed (123 blocks, 54 testable, 0 failures). Live Gemini
  `gemini-3.5-flash-lite` scratch-server generations across 10 configurations
  all ended in range (values in parentheses are final images/diagrams/callouts):
  MMM- Medium (2/3/4), HHH + Low Length (4/6/6), LLL + High Length (1/1/1),
  HLL-Medium (4/2/1), LHL-Medium (2/6/1), LLH-Low (1/1/6), Pexels-only
  images-High + Low/Low (4/1/1), Vega-only diagrams-High + Low/Low (1/4/1),
  MHH-Low (2/4/6), HMM-Medium (5/4/5). Several needed one quota-repair round
  (e.g. LLL-HighLen initially returned 0 images / 5 diagrams; HLL/LHL repair
  trimmed excess diagrams); every emitted image placeholder resolved successfully.
  Docs updated (`README.md`, `CLAUDE.md`); portable copy synced and dev server
  restarted.

## 2026-12-25 09:48 (browser-cached images + data-less Vega charts)

- **Images lost on refresh — mirrored in the browser vault** (`local-store.js`,
  `main.js`, `block.js`, `ai-dock.js`, `api.js`, `app.py`, `images.py`): after a
  server disk wipe the book JSON was restored from IndexedDB but
  `books/assets/<id>/` was not, so saved `<img src="/assets/...">` references
  became placeholder cards. IndexedDB is now version 3 with a third `assets`
  object store keyed by `/assets/<bookId>/<filename>`; `local-store.js` gained
  `putAsset`/`getAssetBlob`/`listAssets`/`removeAssetsForBook`/`cacheAssetFromUrl`/
  `cacheAssetsFromText`/`cacheBookAssets` (concurrent fetches deduped; external
  URLs ignored). Images are cached as soon as they render (`block.js`
  `watchImages`), after upload/search/swap, and from the generation stream's
  final/revised text (`ai-dock.js`); `openBook` also scans all book content so
  collapsed sections get cached. On load, `restoreMissingAssets()` compares the
  cached filenames with new `GET /api/books/<id>/assets` and reposts only the
  missing ones through new `POST /api/books/<id>/assets/<filename>`
  (`images.restore_image`, raw bytes, gap-fill only, validates filename/image
  bytes, keeps existing server files and the original filename, owner-checked).
  `block.js` also falls back to the cached Blob (`URL.createObjectURL`) if a
  server asset disappears mid-session; deleting a book/asset removes the cached
  records (`removeBook` now purges its assets). Verified with the scratch server
  and real browser: upload + render cached the image; deleted both the server
  book JSON and its asset directory; reload restored book and image (console:
  `[vault] restored 1 image(s)` / `wrote 1 book(s)`), `<img>` loaded with
  `naturalWidth=1`, zero placeholders; also tested backend list/restore/gap-fill/
  bad-name/bad-bytes/other-session cases and local-store delete cleanup.
- **Vega-Lite charts with axes/legend but no data lines** (`rendering.py`,
  `prompts.defaults.json`): charts like the user's "Cognitive Trajectory Across
  the Lifespan" had axes and an `Ability Domain`/`Intelligence Type` legend but
  no marks because the model's spec referenced data fields that did not exist
  (wide table / malformed or reversed `fold` transform / renamed fields). Added
  `rendering._repair_vega_data()` before `_vega_fix_view`: executes valid `fold`
  transforms server-side into real rows (drops malformed ones), folds wide
  numeric series columns into tidy `series`/`value` rows when the value channel
  points at a missing/non-numeric field, resolves case/space variants, and
  remaps missing y/color/x channels by title/field hints and numeric/categorical
  shape (e.g. `Cognitive Capacity Index` → `value`, `Intelligence Type` → the
  folded series key; handles reversed fold `as` names). Valid specs are
  unchanged apart from materialising fold rows. Prompt rule/guide updated to
  require long/tidy data (one row per point per series, up to ~24 rows) and no
  wide columns/`fold`, keeping the encoding fields matched to data keys.
  Verified 6 synthetic broken/valid cases; headless-Chrome render of two
  reconstructed screenshot-style charts now shows both lines; `/render` returns
  repaired specs; `prompt_demo` golden check 121 blocks / 54 testable / 0
  failures.
- Docs updated (`README.md`, `CLAUDE.md`, `experiments/render/README.md`).
  Synced the changed files to `dist-portable/Rextbooks/`, compiled, and
  restarted the dev server.

## 2026-12-24 17:50 (callout title MathML rendered raw + glued heading repair)

- Investigated two callout-rendering bugs visible in the user's screenshots:
  1. Callout titles containing inline math showed raw HTML/MathML such as
     `<span class="math-inline"><math xmlns="http://www.w3.org/1998/Math/MathML"
     ...>` (the "link/URL" text) instead of a rendered formula. Cause:
     `render_markdown` converts LaTeX to MathML **before** `apply_callouts`, so
     `_render_callout` received a generated `<span class="math-inline">` in the
     title and `_html.escape` escaped that whole span. Fixed in `callouts.py`
     with `_escape_title`, which preserves only server-generated math spans
     while still escaping ordinary title text; the title content is now wrapped
     in `<span class="callout-title-text">` so the flex title layout keeps the
     icon + wrapped title aligned.
  2. A section heading appeared with literal `##` inside a green callout (e.g.
     `...treatments.## Case Study: ...`). The model had glued the next section
     heading onto the callout title/body line, so the whole heading became
     plain text inside the card. Added `_split_glued_heading` in `callouts.py`:
     an embedded ATX marker (after sentence punctuation, or `##`+ anywhere in
     the title/body) is split out and emitted after the callout, so it renders
     as a real heading again. `Tip # 1` / `C#` titles and inline code spans are
     not split; verified.
- CSS (`style.css` and `callouts.export_css`): `.callout-title-text` flex +
  `min-width: 0` and `overflow-wrap: anywhere` on callout titles/bodies so long
  titles/URLs stay inside the card in preview, PDF and EPUB.
- Verified rendered HTML for math titles, glued headings, nested callouts,
  normal/bold titles, C# titles and body headings; rendered every saved book
  section (0 errors); `export.book_to_html` includes the real MathML span and
  puts the recovered heading outside the callout; headless Chrome screenshot
  visually confirmed the fixed cards. Synced `callouts.py`,
  `style.css` and the previously updated `prompts.defaults.json` to
  `dist-portable/Rextbooks/`, compiled, and restarted the dev server.

## 2026-12-24 17:40 (images skipped when diagrams + callouts are both enabled)

- Investigated the report that images stop generating when **images + callouts
  + all diagram engines** are enabled together (images+callouts and
  images+diagrams both worked). Reproduced against the scratch server with
  `gemini-3.5-flash-lite`: in 6 all-features Medium runs, 3 generated **no**
  ```image-search block at all (server logs showed no image-resolution attempt
  because `_PLACEHOLDER_RE` never matched). The image rule and defaults were
  present in the assembled prompt in every combination — no app-side omission
  or resolver bug. Root cause is prompt instruction competition: the old
  image-frequency text ("Use images sparingly — about one where it truly adds
  value") read as optional and, once multiple diagram sections and callouts
  were already present, the model often treated visual enrichment as satisfied
  and skipped requesting an image. Context capacity is not the issue (~19,993
  chars / ~4,998 prompt tokens vs a 1M window).
- Fixed in `prompts.defaults.json` only (golden prompt text, as required):
  `content.defaults.image_frequency.medium` now says **Include about one
  image: write a fenced ```image-search request block ...** and both Medium and
  High explicitly state that images are a separate requirement from diagrams
  and callouts — diagrams/callouts do NOT count as images, so an image-search
  block must be added in addition to them. Low remains unchanged/optional.
  Verified the candidate wording 4/4 all-features Medium runs requested and
  resolved an image, and the golden file after restart 3/3 (plus
  images+callouts, images+diagrams and images-only still resolve 1/1 each).
  `prompt_demo` golden check: 121 blocks, 54 testable, 0 failures. Synced the
  golden file to `dist-portable/Rextbooks/` and restarted the dev server.

## 2026-12-24 16:55 (prompt config export/import + browser-cached custom palettes)

- **Prompt config import/export** (`prompt_store.py`, `app.py`, `prompts-panel.js`,
  `api.js`, `templates/index.html`, `main.js`, `style.css`): new admin-only
  `GET /api/prompts/export` returns `{format:"rextbooks-prompts", version:1,
  exportedAt, blocks}` containing the saved sparse overrides (filename
  `rextbooks-prompts-YYYY-MM-DD.json`); `POST /api/prompts/import` replaces all
  overrides from that format (also accepts `{overrides: …}` or a raw `{key: text}`
  map), skipping unknown ids with warnings and omitting values equal to the current
  golden text so full snapshots from another version still honour local defaults.
  Settings → Prompts gets **Export prompts** / **Import prompts** buttons (import
  confirms first, reports imported count/warnings/unknown ids, refreshes the panel;
  export notes if unsaved edits were excluded). Verified admin gating (anon 403),
  export/import round-trip, replace semantics, unknown keys, golden-equal clearing,
  blank values, raw map and `{text: ...}` object values.
- **Custom palette browser persistence** (`local-store.js`, `export-panel.js`,
  `palettes.py`, `app.py`, `api.js`): IndexedDB DB bumped to v2 with a `palettes`
  object store; every created/seen custom palette is mirrored in the browser and
  removed on delete. Opening the Export panel now restores any browser-cached
  custom palette the server lost (redeploy/spin-down) via new
  `POST /api/palettes/restore` (`palettes.restore_custom`, gap-fill only, keeps
  original key/created timestamp, validates key/_clean colours, respects
  MAX_CUSTOM), and caches server-side customs. Verified restore endpoint
  create/delete/restore/invalid cases and local-store put/list/remove in a real
  browser; export-panel/prompts-panel modules load cleanly.

## 2026-12-24 16:47 (reverted duplicate-callout demotion)

- Removed the render-time duplicate-callout suppression added at 16:27:
  `callouts._demote_duplicate_callout` and the `seen_types` tracking in
  `apply_callouts` are gone. Repeated callout types now render as normal styled
  callouts again, and the prompt rule saying not to repeat a type is unchanged.
  Reason: the user prefers consistent callout styling even when the model
  repeats a type, rather than having a repeat silently become a plain
  blockquote. Verified two `note` + two `attention` callouts render as four
  styled callouts (0 demotions, all text preserved); `strip_callouts` word-count
  behavior unchanged. Docs updated and portable copy re-synced/compiled.

## 2026-12-24 16:27 (disabled-engine leaks, callout duplicates, Vega guardrails & structured-block export parity)

- **Disabled diagram engines could still be suggested** (`prompts.defaults.json`,
  `prompts.py`): a Vega-only prompt contained Mermaid in the image rule and
  named all three formats in the frequency/caption/choice wording, which is why
  Mermaid diagrams appeared even with its checkbox off. Rewrote those blocks to
  be engine-neutral, made the multi-engine preference rule generic, and added
  `content.rules.diagram.only` (with `{enabled}`/`{disabled}` filled at assembly
  time) whenever a subset of engines is selected, explicitly forbidding every
  disabled engine. Verified every non-empty engine subset has no positive mention
  of a disabled format; a real Gemini Vega-only generation produced exactly one
  `vega` fence, zero Mermaid/structured fences, and 0 errors.
- **Duplicate callout types** (`callouts.py`, `prompts.defaults.json`): the
  prompt now adds an explicit final duplicate check (including across
  continuation/extension text and naming `note`/`attention`), and the renderer
  enforces the rule deterministically per section — the first callout of a type
  renders normally, later callouts of the same type become plain HTML
  blockquotes with their title/body preserved instead of repeated styled cards.
  Word-count stripping still removes duplicates too.
- **Vega guardrails** (`rendering.py`, `prompts.defaults.json`): added
  encoding-channel key cleaning (strips stray keys such as `"group": "group"`),
  dropped `resolve` on single views, honoured explicit `stack: null/false` by
  adding `xOffset`/`yOffset`, and added concise field/type/valid-key guidance to
  the Vega prompt. Did not copy the external guardrail block verbatim — its
  `zero:false` bar advice conflicts with our zero-baseline normalizer; our
  renderer already fixes sizing, truncated domains, grouping and invalid keys.
- **Structured blocks PDF/EPUB parity** (`structured_blocks.py`): export CSS
  now mirrors the live `style.css` cards — outer tinted/bordered card with
  padding and radius, uppercase letter-spaced title, larger stat cards/values,
  compare-head colours and radii, dashed separators on steps, and the timeline
  line with circular dots and stacked period/description. Verified visually on
  a rendered PDF page.
- **Tested**: prompt matrix (`mermaid`, `blocks`, `vega` subsets) leak-free;
  synthetic duplicate callouts demoted (1 styled + 3 plain quotes, all text
  preserved); malformed Vega spec with `group`/truncated domain/`resolve`
  normalised and rendered as grouped bars; PDF structured-block page inspected;
  all 16 real books / 380 sections re-rendered cleanly; 54/121 prompt_demo golden
  checks pass.

## 2026-12-24 15:41 (diagram fixes: malformed fences, Vega sizing, palette colours & format-choice guidance)

- **Mermaid recovery** (`rendering.py`): diagram-type fences such as
  ` ```pie ` / ` ```flowchart ` (with the declaration missing from the line
  inside) are relabelled back to a real ` ```mermaid ` block, with the
  declaration prepended. `_repair_unclosed_fences` closes a Mermaid/Vega/
  structured fence left open before a caption, heading or the next app fence,
  so trailing prose and following diagrams no longer get swallowed into one
  broken block; generic/unlabelled code blocks are left alone (that caught a
  real pseudocode book full of `# comments`). `_repair_mermaid_source` also
  turns `style X accent|muted|warn` into the intended `class X …` statement and
  collapses a duplicated-node stitch glitch like `E- E[Label]` → `E[Label]`.
- **Vega sizing & bars** (`rendering.py`): valid ` ```vega ` specs now get a
  landscape 520×280 default when none is given (Vega-Lite's nominal band step
  made 2-category charts a 40px sliver), a truncated bar value-axis domain is
  dropped and `zero: false` reset so bars start at 0, and a bar chart with a
  nominal colour field gains the missing `xOffset`/`yOffset` so series group
  side by side instead of stacking.
- **Palette-themed diagrams** (`export.py`, `static/js/mermaid-render.js`,
  `static/js/vega-render.js`): Vega category colours and mark now come from the
  export palette (`_diagram_series` derives accent/heading/muted + tints); the
  live chart config reads the app's CSS palette variables. Mermaid gets a full
  palette-derived theme for `pie1..12`, `cScale0..11`, quadrant fills,
  git/branch colours and nested `xyChart` (pastel fills from the palette series
  mixed with the page background so text stays readable); semantic `warn` uses
  the palette's heading/accent rather than a hardcoded orange. Both Mermaid
  scripts were switched from jsDelivr's `+esm` bundle to
  `mermaid@12.4.1/dist/mermaid.esm.min.mjs`: `+esm` duplicates the config module
  inside each lazily-loaded diagram chunk, so `pie`/`quadrantChart`/
  `xychart-beta` read a stale default config and ignored `themeVariables`
  entirely (verified in headless Chrome; direct ESM fixed all of them).
- **Engine-choice prompts + testability** (`prompts.defaults.json`, `prompts.py`,
  `prompt_demo.py`): added five `content.defaults.diagram_choose.*` blocks
  (intro, structured-block guide, Mermaid guide, Vega-Lite guide, preference
  rule) assembled only when more than one diagram kind is enabled; rewrote the
  Mermaid/Vega/frequency guides to teach exact `mermaid`/`vega` fences, closing
  fences, `class` (never `style`), landscape chart size/zero axes/offsets, and
  added `_spec` cases so all five are testable (54 of 120 blocks now).
- **Tested**: reproduced both production failures in headless Chrome; verified
  the pie/quadrant/xychart/git/timeline/flow and Vega outputs in a romantic
  palette PDF + EPUB (palette pastel slices, bars, legend, readable text);
  live probes for `mermaid-render.js` and `vega-render.js` confirm app-palette
  fills. Two Gemini (`gemini-3.5-flash-lite`) all-three-enabled generations:
  the first hit an early-stop continuation and returned a missing closing fence
  + `style … accent` + `E- E[` — all repaired and rendering as 7 figures with
  7 captions; the updated prompt run produced 9 valid figures across all three
  formats, correctly used `class D warn`, needed no fence repair, and rendered
  cleanly (0 Mermaid/Vega errors). Regression-rendered every section of all
  16 real books (380 sections): zero changes by the fence repair.

## 2026-12-24 (callouts implemented from Callout Notes guide)

- **Registry** (`callouts.py`): replaced the provisional 12 generic types with
  the user's 13 guide types — `now`, `attention`, `idea`, `definition`,
  `follow`, `done`, `ml`, `hint`, `mn`, `note`, `eg`, `details`, `cite` — and
  removed aliases (only exact IDs resolve; anything else still falls back to
  the `note` style with the written name as its title). Each entry now carries
  the guide's exact light accent (`color`, used for the 10% block tint and
  border), a same-hue darkened `ink` for readable light-mode title/icon text
  (contrast ~4.5 on the tinted card; backgrounds unchanged) and a brightened
  `dark` counterpart for dark mode. Icons are matched to the guide's Lucide
  shapes (`mouse-pointer-click`, `triangle-alert`, `lightbulb`,
  `notebook-pen`, `arrow-down-from-line`, `check`, `search`, `flame`,
  `notebook-tabs`, `pencil`, `send-horizontal`, `text-align-center`, `quote`);
  `flame` and `send-horizontal` are the older Lucide shapes from the PDF.
- **Rendering**: title-only callouts (heading, no body) now omit the empty
  `.callout-body` element entirely. The parser still tolerates nested raw
  Markdown, but the prompt now forbids nesting.
- **CSS** (`style.css` and `callouts.export_css`): new rounded tinted-card
  look matching the guide — full 1px accent border (no left bar), 10px radius,
  15px/600 title, 14.5px body indented under the title text; dark theme uses a
  12% tint + 30% border with the brightened accents. `:root` and both dark
  variable blocks now define `--callout-*` and `--callout-*-ink` for all 13
  types.
- **Prompts** (`prompts.defaults.json`): all six callout blocks rewritten for
  the 13 types and the user's rules — contextual heading mandatory (never the
  type id / default label), body preferred but optional (heading-only may be a
  full sentence; heading+body heading should be punchy and short), each type
  used at most once, no nesting, no fold markers, no synonyms, and
  frequency blocks with hard caps (Low ≤1, Medium 2–4, High 4–7) that count
  any callouts already present in a draft. `common.refine_rule` unchanged.
- **Preview**: regenerated `callouts-guide-preview.html` with the final
  contrast-adjusted light/dark palettes. The old provisional
  `callouts-preview.html` is still in the repo untouched.
- **Tested with Gemini (`gemini-3.5-flash-lite`) on the scratch server**:
  - First High run produced valid types, contextual headings and heading-only
    `done`, but the automatic under-length extension round reused `attention`
    and `eg`; added the draft-aware single-use wording.
  - Second Medium run was all-unique (definition, attention, eg, note, details,
    idea) but overshot Medium with 6 callouts; added explicit frequency caps
    including callout counts in the draft.
  - Third Medium run produced 3 unique callouts (definition, attention, eg)
    with contextual headings, valid syntax and no nesting; usage 3 rounds.
  - Visual/export check: rendered a book with all 13 types + heading-only +
    list body + unknown `warning` fallback; live preview screenshot verified in
    both light and dark themes; PDF and EPUB contain all callouts with pastel
    tints, icons and readable title colours; Markdown export keeps the raw
    syntax; word-count stripping still excludes callouts.

## 2026-12-24 (callout guide received — preview only, no app changes yet)

- Read the 9-page `Callout Notes` guide (13 types: `now`, `attention`,
  `idea`, `definition`, `follow`, `done`, `ml`, `hint`, `mn`, `note`, `eg`,
  `details`, `cite`) and built a standalone `callouts-guide-preview.html`
  matching its colours (extracted from the PDF), Lucide icons, Segoe UI
  Semibold headings / regular body, and rounded tinted-card layout, with light
  and dark themes side by side and the guide's extra examples. App files
  (`callouts.py`, `style.css`, `prompts.defaults.json`, etc.) are intentionally
  untouched until the user signs off; proposed LLM prompts were shared in chat.

## 2026-12-24 (final checks after callouts/diagrams/usage work)

- Swept every Mermaid diagram type named in the prompt guide against
  Mermaid 12.4.1 in headless Chrome: all 17 render. Found two shorthand
  examples in `content.defaults.diagram_compact` that were invalid syntax in
  12.4.1 (`gantt` needed an explicit start date, `gitGraph` needed a commit
  on the feature branch + `checkout main` before merging); corrected both in
  `prompts.defaults.json` and re-verified. Updated the last stale `10.9.1`
  references (prompt help text and a `rendering.py` comment).
- Re-synced the 26 changed/new files into `dist-portable/Rextbooks/` and
  compiled the portable copy's Python files with its embedded interpreter.
- Checked admin gating on the scratch server: anonymous `GET
  /api/admin/usage` → 403, unlocked admin → 200, reset → all provider
  counters 0.
- Added `callouts-preview.html` (standalone, light/dark toggle) showing the 12
  provisional callout types plus alias/fallback/nesting examples rendered by
  the real pipeline and `style.css`, for sign-off against the user's Callout
  Manager guide.

## 2026-12-24 (LLM token tracking + admin Usage tab)

- `config.py` — provider presets gain `stream_usage: True` (DeepSeek and
  Gemini's OpenAI-compatible layer both accept `stream_options.include_usage`);
  `llm_profile()` passes it through. New persisted `llmUsage` block in
  `local_settings.json` with `record_llm_usage()` / `get_llm_usage()` /
  `reset_llm_usage()` / `llm_usage_report()` — totals per provider, per model
  and per day (60-day buckets), tracking calls, prompt/completion/total, cached
  prompt and reasoning tokens. **No extra API calls** (no balance/quota
  endpoint is ever contacted).
- `llm.py` — `_build_payload` sends `stream_options: {"include_usage": true}`;
  `_usage_snapshot` normalises the final chunk's usage block (DeepSeek's
  `prompt_cache_hit_tokens`, Gemini's `prompt_tokens_details.cached_tokens`;
  reasoning under `completion_tokens_details.reasoning_tokens`), captured
  before the empty-choices skip. `stream_chat` records centrally (wrapped so
  bookkeeping can never break a stream) and attaches the snapshot to `meta`.
  Covers generate/continuation/extension rounds, Spark, prompt tests and the
  internal image-judge/query-rewrite calls; stopped streams with no final
  chunk simply aren't counted.
- `app.py` — `_stream_chat_response` sums usage across rounds and includes it
  in the SSE `done` event; new admin-only `GET /api/admin/usage` and
  `POST /api/admin/usage/reset`.
- UI — new admin-only **Usage** tab (`usage-panel.js`, tab markup in
  `index.html`, wired in `main.js` / `settings-panel.js`), provider cards with
  totals, today, last-used and a per-model table, plus Reset counters. The AI
  dock status line appends the last generation's token count (and bulk totals);
  Spark usage is still counted in the admin totals even though its modal closes.
- Verified on the scratch server with real Gemini calls: usage arrived in the
  stream (first attempt missed it because `llm_profile()` wasn't forwarding the
  new preset flag — fixed), the `done` event carried the totals, the admin tab
  stayed hidden until the admin bundle was unlocked and then showed the Gemini
  totals/model breakdown, and the UI generation showed
  `Content updated ✓ · 3,284 tokens (3,111 in / 173 out)`.

## 2026-12-24 (Obsidian-style callouts — infrastructure + provisional 12 types)

- New `callouts.py`: registry of 12 provisional Obsidian built-in callout types
  with aliases, default titles, inline-SVG icons and light/dark colours;
  `apply_callouts()` converts `> [!type] Title` + `> body` blockquotes into
  `.callout` HTML (recursively for nested callouts; ordinary/malformed
  blockquotes are left untouched; unknown types use the `note` style with the
  written name as title, like Obsidian); `strip_callouts()` removes callout runs
  for word counting; `export_css(p)` generates explicit per-type CSS for PDF and
  EPUB. **Provisional**: to be replaced with the user's Callout Manager naming,
  colours and usage mapping when supplied.
- `rendering.py` integrates callouts before Markdown conversion (bodies still
  get MathML/reflow/figures/images) and replaces icon placeholders after; new
  `render_fragment()` is the callout-body entry point.
- `app.py` — `_prose_word_count` strips callouts, so callout text is extra to
  the Length target (like Summary/Terminology); `/api/ai/generate` accepts
  `useCallouts` / `calloutFrequency`; preview endpoint accepts them too.
- Prompt data (`prompts.defaults.json`, all `tier: "careful"` except frequency):
  `content.rules.callouts.off/.on`, `content.defaults.callout_guide`,
  `content.defaults.callout_frequency.low/.medium/.high`; `prompt_demo._spec`
  entries so every one is testable; `common.refine_rule` mentions preserving
  callout blocks.
- Live UI: Advanced gets a "💬 Enrich with callouts" toggle + Low/Medium/High
  frequency (off by default), dimmed/disabled while off — same pattern as
  images; persisted in book settings; sent by single and bulk generation.
- CSS added to `style.css` (theme-aware colour variables in light and dark),
  `export._doc_css` and `epub._epub_css` (via `callouts.export_css`).
- Tested with Gemini on the scratch server: a callouts-only generation produced
  four different types, which rendered to 4 callout cards with icons in the
  preview and export HTML; word-count stripping verified.

## 2026-12-24 (Diagrams: structured blocks, Vega-Lite, Mermaid polish)

- **Structured blocks** — new `structured_blocks.py` renders four fenced formats
  to server-side HTML (no JS): ```` ```stats ```` (value/label/note cards),
  ```` ```compare ```` (two-column left/right lists), ```` ```steps ````
  (numbered "Title: description") and ```` ```timeline ```` (period:
  description). Malformed fences stay as code blocks. CSS for preview + export +
  EPUB; prompt rule/guide blocks added (`content.rules.diagram.blocks`,
  `content.defaults.diagram_blocks`, testable in Prompts).
- **Vega-Lite charts** — ` ```vega ` fences are validated server-side
  (`rendering.py`: strict JSON object, size cap, rejects any `url`/`href` key),
  wrapped as `.vega-figure`, and rendered client-side by new
  `vega-render.js` (`vega-embed@8` from CDN, cached, themed, error/retry
  state). Export HTML gets `_vega_script(p)`; the EPUB DOM dump resolves charts
  to SVG and `_rasterize_all_mermaid` (generalised to match either
  `mermaid`/`vega` figures, including an optional `figcaption`, and handling
  vega-embed's extra `<pre>` classes) rasterizes both kinds to PNG. Prompt rule
  + guide blocks added (guide uses the v6 `$schema`, matching Vega-Lite 6.5,
  to avoid the v5-schema console warning). Forbidden external data is rejected
  before it reaches the browser.
- **Diagram controls** — Advanced now has a master "📊 Let the model add
  diagrams" checkbox + Low/Medium/High frequency + three engine checkboxes
  (Mermaid, Structured blocks, Vega-Lite charts); off/on dims and disables the
  rest. Defaults: diagrams + Mermaid on, structured/Vega opt-in (`store.js`).
  `prompts.build_messages(diagram_kinds=…)` includes only the matching rules and
  format guides; `[]`/master-off becomes the generic "no diagrams" rule. All
  three kind guides and rules are testable in the Prompts tab.
- **Mermaid quick wins** — upgraded from 10.9.1 to **12.4.1** in both
  `mermaid-render.js` and `export._mermaid_script` (tested load/render of
  flowchart); the prompt now asks for labelled edges (`-->|verb phrase|`) and
  optional semantic node classes `accent` / `muted` / `warn`
  (`content.defaults.diagram_polish`). The three classes are styled by CSS
  injected into the rendered SVG itself (computed theme colours in preview, the
  export palette's colours in exports) so it survives EPUB rasterization —
  verified `g.node.accent`/`g.node.muted` got the right fill/stroke in the live
  preview.
- **Figure captions + numbering** — a following `*Figure: …*` italic paragraph is
  folded into the preceding Mermaid/Vega/structured `<figure>` as
  `<figcaption class="fig-caption">Figure N: …</figcaption>` (per section, in
  document order) by `rendering._finalize_figures`; prompt block
  `content.defaults.figure_caption` (and `spark.defaults.figure_caption`) asks
  the model for one after every figure. CSS in all three stylesheets.
- **Zoom lightbox** — new `figure-zoom.js` (delegated click on rendered Mermaid
  or Vega figures in section previews; Escape/backdrop closes; mounted in
  `main.js`), with `.figure-lightbox` CSS and a zoom-in cursor.
- Tested with Gemini on the scratch server, one feature at a time: callouts
  (4 types), structured blocks (compare + stats + captions), Vega (valid bar
  chart spec + caption), Mermaid (labelled edges + `accent`/`muted` classes +
  caption). Preview rendered all figures (4 callouts, 1 stats card, 2 compare
  columns, 1 bar chart, 1 flowchart, 4 captions); PDF export (8 pages) contained
  all headings/captions/chart text; EPUB XHTML parsed as XML and had 2 rasterized
  diagram PNGs; Markdown export kept callout + fence syntax; Pages export
  rasterized Mermaid only; JSON bundle unchanged. UI verified in the real
  browser: new controls visible/checked, callout toggle disables its frequency
  chips, lightbox opens/closes, admin Usage tab unlock + totals, and a UI
  generation reported its token count.

---

## 2026-12-23 (admin keys: Prompts/Passkeys tabs gated, new Passkeys editor)

**Admin is now a property of a key bundle, and the prompt/passkey tools live
behind it.**

- `config.py` — `_parse_bundles` accepts `"admin": true` on a bundle entry and
  keeps the raw `passcode` in memory (it used to be hashed away, so nothing
  server-side could regenerate the env JSON). `key_bundle_info()` reports
  `admin` for the unlocked bundle. New `admin_bundles()` returns every bundle
  (passcode, label, provider, keys, admin, and `enabledModels` = the effective
  allowed list via the extracted `_allowed_for()` helper) plus the provider
  presets for the admin editor; the docstring marks it as the one
  deliberately not-browser-safe view.
- `app.py` — `_is_admin()`: true when no bundles are configured at all (plain
  local install stays single-user), else only while the unlocked bundle has
  `admin`. `_admin_only()` returns a 403 used by **every** `/api/prompts*`
  route (get/save/reset/preview/demo/test) and by the new
  `GET /api/admin/bundles`. Thus hiding the tabs in the UI is not what
  enforces this.
- Settings UI: the **Prompts** tab is now hidden unless an admin key bundle is
  unlocked, alongside a new **Passkeys** tab (also admin-only). `settings-panel.js`
  gains `paintAdminTabs()`: reveals both tabs on unlock, coerces the active tab
  back to AI and fires `onAdminLost` → `passkeys-panel.resetPasskeys()` when
  admin is lost (so the keys it loaded don't linger in the page).
- **Passkeys tab** (`static/js/passkeys-panel.js`, new): dropdown of the
  configured passkeys (label · passcode · admin), New / Delete, editable
  label + passcode, default provider, **Admin** toggle, Gemini / DeepSeek /
  Pexels key fields (password, with "Show keys"), and a per-provider model
  checkbox tree (parent box = all models, indented model boxes, "1 of 4 models
  allowed" summary; none or all ticked = no restriction). **Generate key string**
  builds the one-line `REXTBOOKS_KEY_BUNDLES` JSON from the working copy, shown
  in a readonly box with a **Copy** button, plus warnings for the cases the
  server parser silently skips (passcode < 8 chars, duplicate passcode, no
  LLM key, default provider without a key, no admin passkey at all). Nothing is
  POSTed — the pasted env string is the change.
- `key_bundles.json` (local, gitignored): `rb-KIWI282` marked `"admin": true`.
  On Render the same flag has to be added to the env var's entry by hand once
  (chicken-and-egg: the tab can't reveal itself before an admin key exists).
- Verified: scratch server with an admin and a normal bundle — anonymous and
  normal-bundle sessions get 403 on `/api/prompts*` and `/api/admin/bundles`,
  the admin session gets 200 and the full bundle list; locking the admin bundle
  drops admin back to 403. In the browser: tabs hidden for anonymous and for
  the normal bundle, revealed on admin unlock; Passkeys tab loads the bundles,
  model tree shows Guest's 2-of-4 gemini restriction indeterminate, editing a
  tick and regenerating changes `models`, a new passkey gets a random `rk-…`
  and serialises with its key/models; warnings fire for a missing key; Copy
  copies; locking clears tabs, fields and generated output and returns to AI.
  Also fixed the Pexels/key placeholder so "Supplied by the … bundle" no longer
  lingers after locking or reopening Settings.

## 2026-12-23 (PDF export fixed; Settings tabs; prompt tester)

**1. PDF export was producing a one-page `{"error":"not found"}` file (reported
on Render; reproduced locally).**

- Cause: the preview-token check was broken for any book with an owner. The
  token was minted as `HMAC(secret, book_id:owner)` using the **requesting
  session's** owner; headless Chrome then loads `/api/books/<id>/preview` with
  no cookies, `before_request` mints a *brand-new random* `session["owner"]` for
  that request, so `_preview_token()` inside `export_preview` could never match
  → 404 JSON → Chrome printed that JSON into the PDF. (Book owner scoping went
  in on 2026-11-17; the earlier "PDF still works" check only verified `%PDF` +
  byte size, which the error page satisfies.)
- Fix (`app.py`): `_preview_token(book)` / `_preview_authorised(book)` now take
  the book and derive the token from its **stored** `owner` — never the
  session. `export_preview` reads the book (unfiltered when a token is
  supplied) and then verifies the token against it; wrong/absent tokens still
  404 for everyone else.
- Guard (`export._assert_rendered_book`): a rendered PDF whose first page text
  starts with `{` and contains `"error"` is rejected with a clear error, so a
  future broken preview can never again be handed back as a "successful" export.
- Verified locally: export.pdf returned 3 pages, 88 KB, real content plus a
  Mermaid diagram; no-token preview still 404s; other browsers still cannot read
  the book; forcing a bad token now raises the guard's error.

**2. Settings modal split into three tabs** (`templates/index.html`,
`settings-panel.js`, `style.css`): **AI & keys** (status, provider, model, API
key, Pexels, "In use"), **Book** (title, author, blurb) and **Prompts** (the
prompt editor, no longer a collapsed `<details>`). Show/hide only — all panels
stay in the DOM so typed-but-unsaved values survive a tab switch. The footer
follows the tab (Remove/Test key only on AI & keys; Save on AI & keys + Book;
Prompts has its own Save/Reset). Modal is a little wider (`modal-settings`,
680px) to suit the prompt editor.

**3. Prompt editor: group sub-tabs + a prompt tester.**

- The group `<select>` is now a strip of sub-tabs (Content, Tone & depth,
  Outline & subheadings, Context & task, Shared, Spark, Spark modes, Image
  search (internal)); the filter box searches within the active group. The
  prompt list loads lazily the first time the Prompts tab is opened.
- Each testable block has a **🧪 Test** button opening a new dialog with, side
  by side: the golden prompt + a fixed sample output (left, read-only) and an
  editable copy of the current prompt + its own generated output (right). The
  sample request is fixed (`Urban ecology` / "Why city bees thrive", a short
  Low-length section with Summary + Terminology on, or a 3-heading outline /
  subheadings request) and built through the real `prompts.build_messages`.
  Closing the dialog copies the edited text back into the card (not saved —
  `Save prompts` still does that).
- `prompt_demo.py` (new): `spec_for(key)` maps a block to its sample scenario;
  `build_messages(key, text)` swaps just that block for the call using a new
  thread-local `prompt_store.temporary()` context manager; `run()` generates
  with the active model (temperature 0.4, **no** max_tokens cap — a cap starved
  Gemini's hidden thinking and produced mid-sentence cut-offs) and retries on
  `stream_chat`'s `incomplete`/`truncated` flag (Gemini drops a stream
  mid-word occasionally); `golden_output()` caches the golden sample per
  block + provider + model so re-opening a test is instant.
- Endpoints: `POST /api/prompts/demo` `{key}` → golden text/output/scenario
  (cached), `POST /api/prompts/test` `{key, text}` → candidate output; both
  refuse non-testable keys with 400. `GET /api/prompts` (and save/reset) now
  attach `testable` + `demoScenario` per block.
- Testable set: 37 of 102 blocks — the safe-tier prose defaults whose effect a
  single ordinary generation shows (content intro/defaults incl. frequency +
  length + summary/terminology variants, tone and depth hints,
  outline/subheadings intros and defaults, `list.rules.short_titles`). Every
  `tier: "careful"` block is excluded on purpose (they're parsed), as are
  shared glue, templates, Spark rules/modes and image-judge prompts. A script
  confirmed each testable block's golden text — and a sentinel candidate —
  really lands in the assembled messages.
- Verified end to end in the browser: open Settings → Prompts → Test on
  `content.defaults.terminology`; golden sample (3.2k chars, includes `##
  Summary` + `## Terminology`) loads from cache, editing the prompt with
  “Please use a table.” and pressing Generate returns a table-based sample;
  closing carries the edit into the card; Escape closes the tester without
  closing Settings; tabs and dialog stack cleanly at 390px.

## 2026-11-20 (bundle config: added the restricted "Guest" bundle)

- `key_bundles.json` (gitignored) now holds three passcodes: **Mom** and
  **Kiwi** (deepseek + gemini + pexels, no model limit, unchanged) and a new
  **Guest** (gemini + pexels only — no DeepSeek key at all — with
  `"models": ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]`).
- No code changed; the same JSON is what goes into `REXTBOOKS_KEY_BUNDLES` on
  Render. The field is the allow-list spelling from the previous entry.
- Verified on the dev server (which picks `key_bundles.json` up on its mtime, no
  restart needed): unlocking Guest offers only Google Gemini (switching to
  DeepSeek is refused with "has no DeepSeek key"), offers exactly the two models
  and rejects any other with a 400. **Lock** then drops the limit entirely — a
  guest can save their own DeepSeek key, switch provider and pick any model —
  and re-unlocking the Guest passcode puts the Gemini-only, two-model limit back.
- Reminder recorded in the same session: the passcodes in this file follow the
  `rb-NAME282` pattern, which is guessable; anyone guessing Mom's or Kiwi's
  passcode gets the unrestricted keys, so those should be rotated to random
  values before the guest is given their passcode.

## 2026-11-20 (bundle model limits: optional, and a deny-list spelling)

Follow-up to the model restriction: "could the restriction field not be
mandatory … and if it's in, say which models are restricted rather than which
are enabled?"

- Every model field stays **optional** — that was already true, but the docs and
  the example read as though `models` were expected. Leaving all of
  `models` / `excludeModels` / `model` out means every model is allowed (verified
  end to end: `allowedModels: []`, the full preset list offered, any model
  accepted).
- New `"excludeModels": [...]` — the models that are **not** allowed, measured
  against the provider's own preset list. This is the spelling the user asked
  for: `"excludeModels": ["gemini-3.8-flash"]` blocks that one and leaves the
  rest selectable. `models` (only these) and `model` (exactly one) still work,
  and each accepts a per-provider `{provider: [...]}` map.
- `_parse_allowed_models` became `_parse_model_map`, used for both fields;
  `bundle_allowed_models()` now resolves the effective list (allow-list first,
  then exclusions removed from it). A deny-list that happens to cover *every*
  preset model is treated as a typo: it collapses to the provider's default
  model rather than silently lifting the restriction.
- `get_llm_model` / `set_llm_model` now call `bundle_allowed_models()` rather
  than reading the raw allow-list, so an excluded model is refused with a 400
  just like a non-listed one. `key_bundle_info()` reports the effective `models`
  *and* the raw `excludeModels`, so Settings can say "disallows X — you can use
  Y" instead of showing an unexplained shorter list.
- Settings model note and the 🔑 popover both state the exclusions.
- Verified: deny bundle offers the two remaining models, refuses an excluded one
  (400), accepts an allowed one; per-provider deny map only affects its own
  provider; unrestricted bundle unchanged; `local_settings.json` still
  byte-identical.

## 2026-11-20 (mobile outline layout + ⋮ topbar menu; key bundles can restrict models)

**1. Mobile: outline rows and the topbar.** Reported with a phone screenshot of
the Render site: a heading rendered as one letter per line, and the topbar
wrapped "New book / Import / Export / Delete / ⚙ / ◑" into a crowded stack.

- Cause of the vertical text: `.block-row` is a single flex line. On touch the
  tool buttons are forced visible at 38px each (seven of them), so the buttons
  plus the kind label and drag handle consumed the whole row and `.b-title`
  shrank to roughly one character wide. `overflow-wrap: anywhere` then did
  exactly what it says.
- Fix (`static/css/style.css`, inside the existing `max-width: 900px` block):
  `.block-row` is a 3-column grid — chevron, then a title line and a tools line
  — so the title always gets the full row width regardless of its length or
  nesting depth; the drag handle and the "HEADING" label are hidden there (drag
  doesn't fire on touch anyway, and ↑/↓ buttons exist); child indentation was
  reduced from 32px to 18px per level; `.b-section-body` lost its 30px left
  margin. Verified at 390x844: titles 261–299px wide, long headings wrap to two
  lines, no horizontal overflow — and at 1280px the rows are still the original
  single flex line with hover tools.
- Topbar (`templates/index.html` + `static/js/mobile-menu.js`, new): below 900px
  the labelled buttons are hidden and the row is just the logo, **＋** (new
  book), 🎓 and **⋮**. The ⋮ panel holds Import, Export, Delete book, Settings
  and Light/dark mode (with the current Auto/Light/Dark state beside it); each
  item clicks the same hidden desktop button, so there is exactly one
  implementation of each action. Closes on outside click, Escape, or crossing
  back above 900px. New book's ＋ clicks the same handler as the labelled one.
- `combo.js` gained `setDisabled()` for the model picker below.

**2. Key bundles can now restrict which models a user may pick.** Asked for a
third bundle holding only a Gemini key, limited to certain models.

- `config.py`: new optional `"models"` per bundle — a list (applies to that
  bundle's provider) or a `{provider: [...]}` mapping. `"model": "…"` still
  works and is treated as a one-item list. Parsed by `_parse_allowed_models`
  into `bundle["models"]`; `bundle_allowed_models()` exposes it.
- Enforcement is server-side: `get_llm_model` clamps to the list (session
  choice → pinned → first allowed) and `set_llm_model` raises `RuntimeError` for
  anything else, which `api_save_settings` returns as a 400. A request that
  bypasses the UI is refused just the same.
- The model choice is now **per session** for every bundle (like the provider
  choice): `session["models"]`, applied by `config.set_request_models` in
  `before_request`, re-applied inside `_stream_chat_response`'s generator (same
  reason as the provider — teardown clears the thread-local), and cleared by
  `api_settings_lock`. Verified: two browsers on one bundle hold different
  models, `local_settings.json` stays byte-identical, and an SSE generation's
  first event reports the restricted model.
- Settings UI: when a bundle names models, the dropdown offers only those (no
  "Custom model…", text input hidden), a one-model bundle disables the control
  and shows what's in use, and both the model note and the 🔑 popover say why.
  Without `models`/`model` everything behaves exactly as before.
- `experiments/render/README.md` documents the JSON shape with a worked
  "Lite plan" bundle; README and CLAUDE.md updated for both changes.

## 2026-11-17 (Render deploy failed: `No module named 'bundle'`)

Deploy exited with status 3, `gunicorn` worker failing to boot at
`/srv/app.py` line 41 (`from bundle import book_to_bundle, read_bundle,
rebind_images`) — while the same code ran fine locally and in
`dist-portable/`.

Cause: `experiments/render/Dockerfile` copied the app's modules from an
**itemised** list (`COPY app.py config.py llm.py … palettes.py ./`). Adding
`bundle.py` for the new JSON+images export never touched that list, so the
image shipped `app.py` without the module it imports. Nothing else was wrong —
no missing dependency, no ignore rule.

- Fix: the COPY now globs the app's own modules
  (`COPY *.py prompts.defaults.json ./`), with a comment recording the
  failure. Every `.py` at the repo root is an app module (the portable build
  and any scratch work live in folders `.dockerignore` already drops), so a
  future new module can't be forgotten this way. `templates/` and `static/`
  are still copied explicitly.
- Verified by rebuilding the exact file set the Dockerfile now produces in a
  temp directory and importing `bundle` + `app` from it — image boot OK.
- **Remember:** `.dockerignore` is not the issue and needs no change; the
  Dockerfile is the only place with a file list.

## 2026-11-17 (JSON export carries its images; Summary/Terminology don't count towards Length)

**Two changes, both about a book's own words and pictures leaving and coming
back intact.**

1. **The Length target now means body-only.** Reported as: a "medium" section
   could hit its word floor while much of that was the closing Summary.
   - `prompts.defaults.json` — `content.defaults.summary` and the new
     `content.defaults.terminology` text both say the recap/glossary are extra,
     written *after* the body reaches the target; `content.defaults.length.low/
     medium/high` and `shared.length_extension` say the same thing at the point
     where the model is actually choosing a length.
   - `app.py` — new `_body_word_count()` (plus `_HEADING_LINE` / `_RECAP_TITLE`)
     strips a *trailing* run of recap headings (`summary`, `key takeaways`,
     `in summary`, `terminology`, `glossary`, `key terms`) before calling
     `_prose_word_count`, so the under-length check measures what the prompt
     describes rather than something the recap can pad. A recap heading in the
     middle of a section doesn't truncate anything, and a body that is *only* a
     recap is left alone instead of measuring 0. The extension round now asks
     for new sections *before* any existing closing Summary.
   - Verified with a snippet against 8 shapes (body only, body+Summary,
     body+Summary+Terminology, body+Terminology, mid-text "Summary of the
     argument", trailing "Glossary", all-summary, recap then a bullet list):
     the recap tail is excluded every time and mid-text headings still count.

2. **JSON export is now a `.zip` that includes the images.**
   - New module `bundle.py` (not `export.py`, which can't import `epub` at
     module level without an import cycle): `book_to_bundle()` reuses the EPUB
     path's `_AssetBag` (fetch/dedup/Lite-compress) and `pages._asset_prefix`,
     rewrites each section's `![alt](src)` to `Images/<name>`, and zips
     `<slug>/<slug>.json` + `<slug>/Images/*`. A single unfetchable image is left
     as its original reference rather than failing the export.
   - `/api/books/<id>/export.json` serves that zip (`application/zip`).
   - `POST /api/books/import` detects the format by magic bytes (`PK\x03\x04`),
     not the filename: `read_bundle()` takes the shallowest JSON that parses to
     a real book plus the images in *its own folder* (ignoring `__MACOSX`, stray
     top-level files, another bundle's folder), the book is created, each image
     is written to `books/assets/<new id>/`, and `rebind_images()` points the
     `Images/…` (and any legacy `/assets/<old id>/…`) references at the new id.
     A plain `.json` upload still imports exactly as before.
   - Frontend: the Export dialog's JSON tab reads **JSON + images** with a note
     about the zip; **Lite** now applies to it too (images are recompressed);
     the Import input accepts `.zip` as well as `.json`.
   - Verified on an isolated server: export → zip members
     `<title>/<title>.json` + `<title>/Images/<slug>-<id6>-img1.png`, owner
     stripped from the payload; zip import returns 201, the image lands in the
     *new* book's asset folder, the rewritten `/assets/<new id>/…` URL serves
     200 `image/png`, excluded nodes stay pruned, a junk zip 400s, a hand-made
     zip with nested folders + `__MACOSX` imports correctly, plain JSON still
     imports, and another owner still gets 404. Also driven through the real
     browser: Export dialog shows the new label/note, and importing a bundle
     opens the book with the image rendering from `/assets/<new id>/…`.

## 2026-11-17 (books are per-browser)

**A book created on one device no longer appears on another.** Reported as:
opening the Render site on a phone showed the books made on the desktop.

- `app.py` — `before_request` creates a random 32-hex `session["owner"]` on the
  first visit and keeps it in the signed cookie. `_owner()` feeds every book
  route; `POST /api/settings/unlock` now re-sets it after `session.clear()`, so
  unlocking a key bundle no longer orphans that browser's books.
- `store.py` — books carry an `owner` field; `list_books`, `get_book`,
  `save_book`, `delete_book`, `import_book` and `restore_book` all take an
  optional `owner` (`None` = unfiltered). A book with no owner (created before
  this change) stays visible to everyone: that keeps an existing local library
  working and can't leak on a hosted instance, whose disk is wiped on every
  deploy — every book created there is stamped.
- Exports had to be handled: the PDF path loads
  `/api/books/<id>/preview` in headless Chrome, which sends **no session
  cookie**, so an owner-only check would have 404'd every PDF export.
  `_preview_token()` (HMAC of book id + owner, keyed on `app.secret_key`) is
  appended to the render URL by `export.book_to_pdf(token=...)`, and the preview
  route accepts either that token or normal ownership.
- Verified with two separate cookie jars and two real browser contexts:
  A creates a book → A sees it after a reload, B (fresh browser, mobile size)
  does not, and B's GET/PUT/DELETE on A's book return 404/false. A's **PDF
  (11.9 KB, valid `%PDF`) and Pages exports still succeed** after the change;
  B exporting A's book is 404. Simulated redeploy (deleted A's file): A's list
  drops it, `POST /api/books/restore` re-creates it stamped with A's owner, and
  B still cannot see it.
- Consequence for the user: transferring a book between devices is now a
  deliberate Export → JSON / Import. Documented in README, CLAUDE.md and the
  Render notes.

## 2026-11-16 (night, CRITICAL: bundle keys not used when streaming)

**A key bundle was correct in Settings but the generation used the machine's own
keys instead** — reported as "Google Gemini 400: Please pass a valid API key"
(and the same failure on DeepSeek) for both people, on the hosted instance.

Cause: `_stream_chat_response` returns a generator whose body runs **after** the
view returns. Flask tears the request down at that point, so
`teardown_request`'s `config.clear_active_bundle()` had already run before the
first `llm.stream_chat()` — every streamed call therefore resolved keys without
the bundle and fell back to `local_settings.json`/env. The Settings dialog
(non-streaming) was unaffected, which is why unlocking "worked" and showed both
providers while generation still failed. It silently used whatever old
`GEMINI_API_KEY` / `DEEPSEEK_API_KEY` env vars the service had, so both providers
failed identically for both users.

- Fix: `_stream_chat_response` captures `session["bundle"]` and
  `session["provider"]` while the request is alive and re-applies them at the
  top of the generator (`set_active_bundle` / `set_request_provider`), clearing
  them in a `finally`. This also covers the post-stream work that needs keys —
  image-search judging and Pexels lookups.
- Reproduction (before the fix), with an empty `local_settings.json` and
  deliberately invalid env keys: Settings reported `provider=gemini,
  keySource=bundle`, the `start` event said Gemini, and the actual call failed
  with **"DeepSeek 401 … NOT-A-REAL-DEEPSEEK-KEY is invalid"** — proof the
  stream had fallen back to the environment. After the fix the same session
  generated 1,209 characters on DeepSeek through the bundle key, and the Gemini
  call reached Google (which returned a transient 503).
- Verified the reported keys themselves are fine: the Gemini key works on
  `/v1beta/models` and on the OpenAI-compatible endpoint, and both DeepSeek keys
  return 200 on `/models`. `gemini-3.8-flash` was returning **503 "high demand"**
  at the time while `gemini-3.6-flash`, `gemini-3.5-flash-lite` and
  `gemini-3.1-flash-lite` all returned 200 — so a 503 in that situation is the
  model, not the key; pick a different model in Settings → Model.

## 2026-11-16 (night, subtle key UI)

**The key bundle moved out of the Settings body and behind a 🔑 icon.**

It was a labelled field sitting above Provider, which drew every user's eye and
invited "what is this key for?" — exactly the wrong first impression for someone
who just wants to write a book.

- The whole block is gone from `.modal-body`; the header now has
  `<h2>⚙ Settings</h2>` on the left and a small `.modal-head-actions` group on
  the right holding 🔑 then ✕.
- `#settings-bundle-toggle` opens a small popover anchored under the header
  (`.kb-popover`): paste + **Unlock** when locked, `🔑 <label>` + **Lock** plus a
  one-line "Unlocks gemini, deepseek for this browser" when unlocked. Closes on
  outside click, `Esc` (which does not also close Settings), or the ✕ in the
  popover, and is always reset when Settings closes.
- The icon is **hidden entirely** unless `keyBundle.configured` is true, so an
  ordinary install never renders it. When a bundle is active the icon takes a
  quiet accent tint (`.is-unlocked`) instead of a banner — a hint, not an
  announcement.
- Verified on a configured server: icon present at 12px muted, popover closed on
  open, click opens it and focuses the input when locked, unlock switches to the
  label/Unlocks view and keeps the popover open, outside-click and `Esc` close
  only the popover, Lock returns it to the paste state, and the icon tints.
  On a server with no bundles the button is `hidden` and never appears.

## 2026-11-16 (night, bundles: switchable providers)

**A key bundle no longer locks you to one provider.** If a bundle holds both a
Gemini and a DeepSeek key, the Settings provider picker stays live and switches
between them.

- The choice is stored **in the session** (`session["provider"]`), not in
  `local_settings.json` — otherwise one person switching to Gemini would switch
  it for everyone else on the instance. `config.set_request_provider()` carries
  it on the request thread, and `get_llm_provider()` resolves:
  session choice (if the bundle has that key) → bundle's declared `provider` →
  first available → the normal global chain.
- `set_llm_provider()` inside a bundle now validates against
  `bundle_providers()` and pins the session instead of raising; asking for a
  provider the bundle has no key for still fails with a specific message
  ("… has no DeepSeek key — it can use: Google Gemini.").
- `key_bundle_info()` gained `availableProviders` and `modelProvider`, so the UI
  enables exactly the providers the bundle can serve, and stops claiming a
  pinned model once you've switched to the provider it doesn't apply to.
- Locking clears the session choice, so a bundle user's preference never leaks
  into the machine's own settings.
- Verified: bundle with both keys — switch deepseek → gemini → deepseek all 200,
  the gemini model resolved from the saved per-provider setting, key placeholder
  followed the provider; bundle with only Gemini — DeepSeek option disabled and a
  POST for it returns 400; two sessions on the same bundle sit on different
  providers independently; `local_settings.json` was byte-identical before and
  after a switch.

## 2026-11-16 (night, mobile + master keys)

**1. Pages export: unique image filenames (fixes two books overwriting each
other in one Obsidian vault).** `epub.py`'s `_AssetBag` takes an optional
`prefix`, and `pages.py` passes `_asset_prefix(book, root_name)` — the book's
title slug plus six characters of its id, e.g.
`the-brain-as-a-computer-3f2a91-img1.png`. Obsidian resolves `![[img1.png]]`
by filename across the whole vault, so two exports both starting at `img1`
silently replaced each other; now a re-export overwrites only its *own*
images. EPUB keeps the unprefixed `images/imgN.png` because those names live
inside the container.

**2. Key bundles ("master keys").** One passcode fills in several provider
keys at once.

- `config.py` — bundles are read from `REXTBOOKS_KEY_BUNDLES` (JSON env var,
  the hosted path) or `key_bundles.json` beside the app (gitignored); each
  top-level key is the passcode. Entries accept `{"label", "provider",
  "model", "keys": {...}}` or the flat shorthand `{"label", "gemini": "…"}`.
  `resolve_passcode()` compares ids in constant time; a bundle with no LLM key
  is ignored; malformed config is reported once and skipped rather than
  blocking boot.
- Resolution is **per request** via a `threading.local`: `get_llm_provider`,
  `get_llm_model`, `get_api_key`, `api_key_source` ("bundle") and
  `get_pexels_key` all consult the unlocked bundle first. Nothing is written to
  `local_settings.json`, so two people on the same instance cannot overwrite
  each other — the answer to "does the last master key win?" is **no**.
- Writes to anything a bundle supplies (`set_api_key`, `set_pexels_key`,
  `set_llm_provider`, and `set_llm_model` when the bundle pins a model) raise
  `RuntimeError`; `api_save_settings` turns that into a clear 400.
- `get_secret_key()` signs a session cookie that holds only an opaque bundle
  id — `REXTBOOKS_SECRET_KEY` when set (recommended on Render, so redeploys
  don't log everyone out), otherwise a value generated once into
  `local_settings.json`.
- `POST /api/settings/unlock` / `/lock`, rate-limited to 10 attempts per 5
  minutes per IP; wrong passcode 401, then 429. The passcode is never stored,
  echoed, or logged.
- Settings UI: a quiet **🔑 Key bundle** field (hidden unless the server has
  bundles configured) — passcode + Unlock when locked, `🔑 <label>` + Lock when
  unlocked, with managed controls disabled and a note saying so. The status
  line gained a `bundle` case.
- Verified over HTTP with two sessions: A unlocked "Mum" (Gemini + Pexels,
  provider forced to Gemini), B unlocked "Me" (DeepSeek + model), **A stayed on
  Mum after B unlocked**; apiKey/provider/Pexels writes from A were refused;
  lock fell back to DeepSeek's own saved key; bogus passcode 401; 11th attempt
  429. Then the same flow through the real Settings dialog.

**3. Mobile layout — a second presentation of the same DOM.** Everything is
inside the existing `max-width: 900px` query (plus `(hover: none)` rules), so
desktop is untouched.

- `.workspace` becomes a horizontal, scroll-snapping carousel of the two panes
  (native momentum, no gesture code); `static/js/mobile-view.js` (new) syncs the
  bottom tab bar with the scroll position, exposes `showMobileView()`, flips the
  carousel back to the outline if the window grows past the breakpoint, and
  delegates "tap anywhere on a `.block-row`" to the ordinary title click so the
  title text isn't the only hit target.
- Bottom tab bar (Outline | AI Assistant, 46px targets), a floating
  **✨ AI for this block** button that appears once a block is selected, and a
  collapsed "Tone, depth & context" toggle so the prompt + Generate stay above
  the fold. Generate is sticky at the bottom of the dock.
- The book switcher moves to its own full-width row on the topbar (it was
  hidden before — that would have left no way to change books on a phone).
- Touch rules under `(hover: none), (pointer: coarse)`: block tools/handles are
  always visible (they were `:hover`-only, so invisible on touch), 38–46px
  targets, and 16px inputs so iOS stops zooming on focus.
- `block.js` gained `.b-tool-mobile` **↑/↓ move buttons** — HTML5 drag-and-drop
  never fires on touch, so reordering had no path at all on a phone.
- `body` height uses `100dvh` (with `100vh` fallback) so phones don't lose the
  bottom of the layout to the collapsing toolbar.
- Verified: desktop at 1280px is still `display: grid` with the same two
  columns, no mobile chrome, block tools still hover-only and a row click still
  does *not* select; at 390×844 the workspace is a flex carousel (two 370px
  pages), the tab bar switches panes (scrollLeft 0 → 370) and syncs back,
  tapping a row selects + shows the AI shortcut which jumps to the dock with
  that block as the target, and the compact toggle expands the tone/depth group.

## 2026-11-16 (night, UI)

**Settings → Model is a proper dropdown now.**

It was an `<input list="…">` + `<datalist>`, and a datalist only shows its
options once the field is empty (typing/keeping a value filters the list to
nothing), so the arrow looked like a dead control. It also rendered in OS
chrome, unlike everything else in the app.

- **`static/js/combo.js` (new)** — a small reusable single-select combobox:
  button + themed listbox, ↑/↓/Enter/Space/Esc/Tab, click-outside to close,
  moved to `<body>` while open (containers using `backdrop-filter` trap fixed
  descendants), and it flips above the button when there's no room below.
  Exposes `setItems` / `setValue` / `getValue`, and a `CUSTOM` sentinel item
  that reports itself instead of becoming the selection.
- **`templates/index.html`** — the model field is now `<div class="combo">` +
  the same `#settings-model-input`, hidden, used only for a free-form name.
  So `onSave`/`onTest` still read one value, unchanged.
- **`static/js/settings-panel.js`** — the list is
  `default (gemini-3.8-flash)`, the provider's models, then **Custom model…**,
  which reveals the text input for any name the provider accepts (that
  capability was in the old helper text and still works). The button label
  follows typed text live.
- **`static/css/style.css`** — `.combo-*` shares the book-switcher's rules
  (`.book-picker-*`), so the two dropdowns are literally the same styling: the
  computed style of the two buttons is byte-identical (same background,
  border, radius, padding, 13px/600 type). The list needs `z-index: 70`
  (set inline at open) because the settings modal's backdrop is `z-index: 50`
  — at 40 the modal swallowed every click on the open list.
- Verified in the browser: opening shows 5 items with the saved model
  highlighted; a mouse click selects (`gemini-3.6-flash` in both the label and
  the hidden input, list closed); ↑/↓ + Enter selects too; "Custom model…"
  reveals and focuses the input, and typing updates the label
  (`gemini-9-experimental`), so Save still sends what the user sees.

## 2026-11-16 (night, later)

**Books now survive a redeploy: the browser keeps its own copy.**

The problem: books were never in the browser — only on the server's disk, which
a hosted instance wipes on every redeploy (and on free-tier spin-down), so a
book someone was working on simply disappeared with nothing to recover from.

- **`static/js/local-store.js` (new)** — a small IndexedDB store
  (`rextbooks-vault`) holding `{id, title, updatedAt, cachedAt, dirty, book}`
  per book. No dependency, and every operation degrades to a no-op when
  IndexedDB is unavailable (private mode), leaving the app exactly as before.
- **`static/js/store.js`** — `flush()` mirrors the book locally *before* the
  PUT, marked `dirty`, and re-mirrors the server's response as clean. So a save
  that never reaches the server (spin-down, dropped connection) still lands in
  the browser. The "Save failed" label became "Kept in this browser — server
  save failed", which is now true.
- **`static/js/main.js`** — on startup `restoreMissingBooks()` compares the
  vault with `/api/books`: a book the server no longer has is re-created with
  its **original id**, and a `dirty` copy is force-saved over an older server
  version (otherwise a failed save would silently revert on the next load).
  `openBook()` falls back to the vault if the server can't serve a book, and
  caching happens on open too, so unedited books survive as well. Delete removes
  both copies so nothing is resurrected; the startup path is wrapped so an
  unreachable server shows the empty state instead of an unhandled rejection.
- **`app.py` / `store.py`** — `POST /api/books/restore` →
  `store.restore_book(data)`: validates the id, **keeps the original id**, and
  only ever creates a missing book (an existing server copy is returned
  untouched), so this endpoint cannot roll back real work.
- **Verified against a scratch server with the book file deleted from disk**
  (exactly what a redeploy does): reload → `[vault] restored 1 book(s)`,
  `/api/books` lists it again, and the outline shows the original tree with its
  section text intact. A simulated failed save (`PUT` stubbed to reject) left
  `saveStatus: error` with a `dirty` vault record, and the next load pushed it
  back — server title became "Edited while offline", record clean. Deleting
  through the UI cleared server and vault (0 and 0) and the next reload did not
  bring it back.
- Known limits (documented in README/CLAUDE.md and the Render notes): the copy
  is per-browser, and uploaded files under `books/assets/` are not mirrored —
  remote images survive, local uploads may need re-adding. Server-side
  durability across devices would be a Render persistent disk (paid) or the
  stateless/BYOK variant.
- **The whole library is cached, not just the open book** (`mirrorLibrary` in
  `main.js`): after a book opens, any book this browser hasn't cached yet is
  fetched once in the background (fire-and-forget, skipped above 50 books), so a
  redeploy can't strand the books the user wasn't looking at. Verified on the
  real local library: 15 server books → 15 vault records, 0 dirty.
- **Fixed a real pre-existing bug found by that pass**: `store.list_books()`
  globbed `*.json` and so also returned the `<id>.usedimages.json` sidecars as
  phantom "books" (ids like `0596…usedimages`, title "Untitled") — they showed
  in the picker and made the vault try to download and restore them (HTTP 500).
  A real book must now have an `id` **and** a `nodes` list. The local library
  went from 20 listed to the 15 real books.
- Files synced to `dist-portable/Rextbooks/` including the new
  `static/js/local-store.js`.

## 2026-11-16 (later still)

**Export memory tuning for small hosted instances** (`pdfgen.py`,
`experiments/render/README.md`). No behaviour change locally beyond exports
queueing instead of running two browsers at once.

- `_MEMORY_FLAGS` are now passed to all three headless launches (PDF,
  `--dump-dom`, screenshot). The decisive one is `--disable-dev-shm-usage`:
  Docker's `/dev/shm` is 64 MB by default, which Chromium uses heavily, so
  exports on a 512 MB instance crash or get OOM-killed without it.
- `_BROWSER_LOCK` serialises browser launches, so a second export/preview
  waits instead of starting a second Chromium and doubling peak memory.
  Verified: two PDF exports requested concurrently complete in 4.0 s and
  7.6 s (wall 7.6 s) — one queued, exactly as intended. PDF (125 KB, `%PDF`),
  EPUB (valid zip) and the Pages zip (with a rasterized diagram) all still
  export correctly.
- `_run()` replaces the bare `subprocess.run(timeout=…)`: on POSIX the browser
  starts in its own session and the whole process group is SIGKILLed on
  timeout, because killing only the parent left zygote/renderer children
  holding their memory — one slow export could otherwise poison the instance.
  Windows keeps the plain path (no process-group equivalent).
- `experiments/render/README.md` gained a "Tuning a small instance" section:
  which symptom a longer timeout fixes (504/slow) versus one it can't (OOM),
  the serialisation and flags above, then Lite export → export chapters →
  `--threads 4` → bigger plan, and the optional `--max-requests` recycle.

## 2026-11-16 (night)

**Mermaid reliability: prompt rewritten as a format convention, and the
renderer made resilient to a single failure.**

- **`prompts.defaults.json` — `content.defaults.diagram_compact` rewritten.**
  It was a list of bans ("never use packet-beta, kanban, …", "never use ->-")
  that a small model obeys unreliably. It is now a *shape* to copy: one
  sentence of format (fence info string exactly `mermaid`, one type
  declaration, one indented statement per line), then two fully worked
  examples (`flowchart TD`, `mindmap`), then a condensed one-line skeleton
  for each of the other 15 verified types, then the shared rules (plain-word
  labels, `-->` / `->>` arrows only, ~10-12 items per diagram, vary the
  type), and finally — as a single factual sentence, not a block of
  prohibitions — the six type names that don't exist in Mermaid 10.9.1.
  `spark.defaults.diagram_size` got the same treatment in a shorter form.
- **Verified**: all 17 recommended types render under `mermaid@10.9.1` with
  the exact syntax the prompt now documents (17/17 OK). A real Gemini
  generation ("Supply chain risk", High length, High diagram frequency)
  produced **8 diagrams across 5 different types** (mindmap ×2,
  flowchart TD ×2, xychart-beta, sequenceDiagram ×2, quadrantChart) and
  **8/8 rendered** — previously this was the exact case that produced a
  mindmap error box.
- **`static/js/mermaid-render.js` — no failure caching, serialised renders,
  retries.** Root cause of "the same diagram renders on reload but not
  during generation": renders ran concurrently (`Promise.all` over blocks)
  and a failed render was cached as `svgCache.set(code, null)`, so one
  transient failure during streaming stayed broken for the life of the page
  even though the source was valid. Now: an `enqueue()` promise chain runs
  renders one at a time; only successes are cached; a failure logs
  `console.warn("[mermaid] render failed", …)` with the offending source,
  retries up to 2× after 700 ms, and leaves a click-to-retry box
  (`title` + `pre.dataset.mmdClick`) instead of a dead error.
- **Verified**: a section with one deliberately malformed `pie` plus one
  valid `flowchart` shows 1 error box + 1 rendered SVG (the failure no
  longer takes its neighbours with it), warns on each attempt, retries, and
  the click path re-attempts.
- **Layout clipping hardening** (`static/css/style.css`, `static/js/resize.js`).
  The AI pane's remembered drag width (up to 760px) was used as a *hard
  grid max*, so after dragging the divider wide the two columns could be
  wider than the window — and because `body` is `height:100vh;
  overflow:hidden` there was no scrollbar to reach the rest, which clips the
  right-hand panel at any zoom level. The track is now
  `minmax(280px, min(var(--ai-pane-w, 384px), 46vw))` and
  `mountPaneResizer()` clamps the stored width on startup. Verified at
  1400/1100/950/860px with a deliberately over-wide stored value: no
  horizontal overflow at any of them (860px folds to the stacked layout).
- **The "app cuts short while generating" bug — root cause found and fixed**
  (`static/js/mermaid-render.js`). Mermaid mounts each render in a temporary
  `<div id="dmmd-…">` appended to `<body>` and normally removes it again; a
  render that *throws* (or two that overlap) leaves it behind. Those leftovers
  are ordinary in-flow elements, so they stacked **below** `.workspace` inside
  the `body` flex column and squeezed the workspace: measured on a real book,
  three leftovers took 338px and the panes shrank from ~765px to 427px tall.
  Every diagram rendered therefore made the UI shorter, and because the page
  can't scroll there was no way to reach the rest — which is why zooming
  didn't help. `sweepStrayRenderings()` now removes any `body > div[id^="dmmd-"]`
  / `mmd-` after every render (success or failure) and at the start of a pass.
  Verified: strays 3 → 0, `.workspace` bottom 522 → 860 (full window), pane
  heights 427 → 713/765, with 3 diagrams rendered and 0 errors.
- **`xychart-beta` axis repair** (`rendering.py`, `_clean_xychart_axis`).
  A real saved diagram in the user's own book failed with "Lexical error …
  Unrecognized text" because its axis was `x-axis [0%, 20%, 40%]` — the
  bracket form is a band scale and rejects `%`. The symbols are never
  meaningful to Mermaid, so `_repair_mermaid_source` now strips punctuation
  from `x-axis [...]` labels (quoting anything with a space) for
  `xychart-beta`. That diagram now renders without being edited; verified the
  repaired form plus a currency-label variant both render under 10.9.1.
- Synced `prompts.defaults.json`, `rendering.py`, `static/js/mermaid-render.js`,
  `static/js/resize.js` and `static/css/style.css` into
  `dist-portable/Rextbooks/`.

## 2026-11-16 (late)

**Added an isolated Render deployment experiment (no application code touched).**
Purpose: answer "does full functionality fit on Render's free 512 MB tier?"
before committing to any hosting or stateless-port work.

- **`experiments/render/Dockerfile`** — python:3.12-slim + Debian `chromium`
  (so `pdfgen.find_browser()` finds `/usr/bin/chromium` by name, no
  `REXTBOOKS_CHROME` needed) + Liberation/DejaVu fonts; installs the project's
  own `requirements.txt` plus gunicorn (deployment-only, so `requirements.txt`
  is unchanged); `COPY`s only runtime files; `BOOKS_DIR=/data/books`; runs
  `gunicorn app:app` with `--worker-class gthread --threads 8 --timeout 1200
  --forwarded-allow-ips="*"` (gthread so an SSE generation can stream while
  other requests are answered; forwarded-ips so Flask builds `https://` preview
  URLs for Chromium).
- **`.dockerignore`** (repo root, additive) — the Render service uses Root
  Directory = repo root so the Dockerfile can copy the app from there, which
  makes the whole repo the build context. This keeps `.venv/`, `dist-portable/`,
  `docs/`, `books/`, `.env`, `local_settings.json` and `prompts.local.json` out
  of both the upload and the image.
- **`experiments/render/README.md`** — exact Render dashboard values (Root
  Directory blank, Runtime Docker, Dockerfile Path, build context blank, health
  check `/health`, free instance), env vars, the test checklist, how to read an
  OOM, and an optional `render.yaml` blueprint snippet.
- **Validated locally**: gunicorn cannot run on Windows at all (`fcntl` import
  fails — worth recording), so the same WSGI shape was exercised with waitress
  (`app:app`, 8 threads, temp `BOOKS_DIR`): `/health` ok, `/render` produced
  MathML + bold, **PDF export 200 / 81 KB valid `%PDF`**, **EPUB 200 / valid
  zip**, and an SSE generation streamed `start` + deltas to `done` through the
  production server with no errors. gunicorn flags themselves are standard and
  will be exercised by the first Render build.
- The venv was used for the waitress/gunicorn check only; both were uninstalled
  again, so nothing was added to `requirements.txt`.

## 2026-11-16 (evening)

**Feature: LaTeX math now renders (was showing raw `$…$`).** Reported with a
generated section whose formulas ("`$CY = \frac{V \times S}{T}$`") appeared as
plain text.

- **What already existed:** only `md.ESCAPED_CHARS.append("$")` in
  `rendering.py`, which consumes `\$42`-style escapes so a stray backslash
  doesn't leak through. There was no MathJax/KaTeX anywhere (the `katex` hits in
  `docs/` are Mermaid's own stylesheet).
- **Approach: server-side LaTeX → MathML** in `rendering.py`, not a client-side
  KaTeX/MathJax. Reason: `render_markdown` is the single render used by the live
  preview, PDF, Pages and (via `book_to_html`) EPUB, and Chromium renders MathML
  Core natively while EPUB3 supports MathML — so there is no CDN dependency, no
  script-timing problem in the headless export passes, and exports match the
  preview exactly. New dependency: **`latex2mathml`** (pure Python).
- **Delimiters**: `$…$`, `$$…$$`, `\(…\)`, `\[…\]`. Guards: a `$` must not be
  backslash-escaped, no space just inside the pair, inline math stays on one
  line, and the body must contain a letter or a TeX command — that last rule is
  what keeps currency out ("$5 and $7", "$5-$7" are left alone). Fenced blocks
  and inline code spans are split out first and never touched, so `$x$` inside
  code stays literal. Invalid TeX raises inside `latex2mathml` and the source is
  left exactly as written (no worse than before). Missing package degrades to
  the same pass-through.
- **Styling**: `.math-block` (centred, overflow-x) and `.math-inline`
  (nowrap) added to `style.css`, `export.py`'s print CSS and `epub.py`'s
  `_epub_css`. Display math is wrapped in its own `<div>` so it can't be split
  across a PDF page (`break-inside: avoid`).
- Verified: 10 render cases (inline, `$$`, paren/bracket, code fence, inline
  code, currency, escaped dollar, invalid TeX, table cell) all behave; in a real
  browser 9 `<math>` elements render with real dimensions and the currency/code
  text is untouched (screenshot checked); EPUB contains `<math>`/`<mfrac>` in
  the chapter XHTML plus the new CSS; a PDF exported from a scratch server
  contains the formula as real MathML glyphs (𝑪𝒀 = 𝑽 × 𝑺 over 𝑻 in the
  extracted text, no raw `\frac`), and the print stylesheet rasterised through
  headless Chromium shows a correctly stacked fraction.
- `rendering.py`, `export.py`, `epub.py`, `requirements.txt` and
  `static/css/style.css` synced to `dist-portable/Rextbooks/`; `latex2mathml`
  installed into `dist-portable/Rextbooks/pylibs` from the main `.venv`. Server
  restarted.

## 2026-11-16 (later)

**Fix: "⚠ diagram could not be rendered" — the model invented an arrow token.**
Reported with a generated `sequenceDiagram` whose messages used `A->-B: …`.
Mermaid's parser rejected it ("Trying to inactivate an inactive participant"),
so the reader got the error box and the raw source instead of a diagram.

- **Reproduced against mermaid@10.9.1** (the client's pinned build): in a
  sequenceDiagram `->` and `-->` are tolerated, but `->-` is a parse error; in
  `flowchart` / `graph` / `stateDiagram` / `classDiagram` a bare `->` is a parse
  error while `-->` is valid. `-->`, `-->>`, `-.->`, `==>` are all fine.
- **`rendering.py` now repairs Mermaid source at render time**
  (`_repair_mermaid_source` / `_repair_mermaid_blocks`): `->-` → `->>`,
  `--->` → `-->>` in sequence diagrams, and a bare `->` (with or without
  spaces) → `-->` in flowchart/graph/state/class diagrams. Lines containing
  quotes are skipped so a literal label like `A["a -> b"]` is never rewritten.
  Running it on every render (not just at generation) also heals diagrams
  already saved to books, and covers PDF/EPUB/Pages, which all share
  `render_markdown`. It runs after the text-fence rescue, so a diagram that
  arrived in a ```text fence is repaired too.
- **Prompt guardrail** (`prompts.defaults.json`, `content.defaults.diagram_compact`):
  "Use real Mermaid arrows only: --> in flowcharts, graphs and state diagrams;
  ->> or -->> in sequence diagrams — never ->-, a bare -> in a flowchart, or =>."
- Verified offline (broken sequence repaired; valid sequence untouched;
  flowchart/state arrows fixed; `-.->` and `==>` preserved; quoted labels
  untouched; text-fenced diagram rescued and repaired) and end to end: the
  broken markdown through the live `/render` endpoint comes back as `->>`, and
  that exact served source parses and renders in the browser against
  mermaid@10.9.1.
- `rendering.py` + `prompts.defaults.json` re-synced to
  `dist-portable/Rextbooks/`; server restarted.

## 2026-11-16 (morning)

**Fix: Gemini still wrote ~40% of DeepSeek's length at Length = High.** Reported
with two generated files of the same section: Gemini 763 words total / 618 prose
/ 3 `##` sections vs DeepSeek 1,782 / 1,702 / 7. Not a context-window limit —
the same model produced 2,500-word sections in testing — it simply ignored the
word-count instruction, and run-to-run variance is large.

- **Measured first.** Five prompt variants of the High-length text, each run
  live on both providers. Adding a *structural* quota (number of `##`
  subsections × paragraphs each) moved Gemini from 618 prose words to 1,100-2,600
  depending on wording — Prose-vs-total, tables and code fences excluded.
- **Chosen wording** (`content.defaults.length.high` in the golden file): "write
  at least 1,500 words (1,600-2,000 is the sweet spot) across at least five `##`
  subsections, each 2-4 substantial paragraphs", plus a six-angle coverage list
  (mechanism, deployment, worked example with numbers, failure modes,
  counter-arguments, where it pays off) and "if you covered the ground early, add
  another section instead of stopping".
- **Mechanical floor** (`app.py`): a prompt cannot guarantee this, so a finished
  section under `_LENGTH_MIN_WORDS` (Low 0, Medium 500, High 1,700 prose words)
  is extended once via `shared.length_extension` — the text so far is sent as the
  assistant turn and the model is asked to add new sections at the end, never to
  repeat. `MAX_LENGTH_EXTENSIONS = 1`; the overlap trimmer from the truncation
  path also guards against restated text. Refines are excluded (`min_words=0`),
  since a revision should not silently grow the draft, and list modes
  (outline/subheadings/spark) never get a floor.
- **Measured after**: Gemini 1,886 / 2,563 prose words (both extended from
  ~1,400), DeepSeek 2,026 (no extension) — same band for the first time.
  Offline tests cover: short→one extension, already-long→no extension,
  still-short→stops after one, `min_words=0`→never extends, and the prose
  counter ignoring fences/table rows. UI shows "N words so far — extending to
  the requested length…" while the second round runs; generation at High now
  sometimes makes two API calls (~20-40s).
- `app.py` + `prompts.defaults.json` re-synced to `dist-portable/Rextbooks/`;
  server restarted (102 prompt blocks now, `shared.length_extension` added).

## 2026-11-16 (early)

**Fix: every Gemini diagram came out as `flowchart LR`.** Reported from real
generation: the diagram guidance ordered a left-to-right flow for long chains,
and the model generalised that to *always* using `LR`, so every section got the
same shape regardless of content.

- **First, what the app can actually draw.** The client loads Mermaid **10.9.1**
  (`mermaid-render.js`), so the menu has to be limited to that version. Rendered
  a probe page in a real browser against the same CDN build: **17 types render**
  (flowchart/graph, sequenceDiagram, stateDiagram-v2, classDiagram, erDiagram,
  journey, gantt, pie, quadrantChart, mindmap, timeline, xychart-beta,
  sankey-beta, block-beta, requirementDiagram, gitGraph, C4Context/C4Container)
  and **six do not exist there** (`packet-beta`, `kanban`, `architecture-beta`,
  `radar-beta`, `treemap-beta`, `zenuml`). The rest of the list that prompted
  this (swimlanes, Wardley maps, Ishikawa, Venn, Cynefin, use-case diagrams) are
  not Mermaid diagram types at all. `block-beta` only parsed once each block was
  on its own line — noted in the help text.
- **Golden prompt updated** (`prompts.defaults.json`, the single source of
  truth): `content.defaults.diagram_compact` is now a per-type menu with when to
  use each type, the explicit do-not-use list, a "match Mermaid's exact syntax —
  malformed syntax shows an error box" warning with safe fallbacks, "vary the
  type across subsections", and the same page-size limits as before (10-12
  nodes, short labels, no LaTeX/HTML). `content.rules.diagram.on` gained a
  RULE-level sentence to pick a fitting type rather than defaulting to a
  left-to-right flowchart. `spark.defaults.diagram_size` got the same treatment
  (it had the identical LR bias).
- Verified live on `gemini-3.5-flash-lite` with Diagram frequency = High, three
  different sections: **timeline, sequenceDiagram, pie, flowchart, mindmap** —
  no more all-LR — and all **10 generated diagrams parse and render** in
  Mermaid 10.9.1 (checked in the browser against the exact CDN build the app
  uses). Prompt preview on the running server confirms the new text is live.
- `prompts.defaults.json` re-synced to `dist-portable/Rextbooks/`; server
  restarted (the golden file is read at import).
- Note for later: if a `prompts.local.json` override exists for
  `content.defaults.diagram_compact`, it shadows this golden change until that
  block is reset in Settings → Advanced.

## 2026-11-15 (late night)

**Feature: prompt text moved out of code into a golden JSON file, editable from
Settings → Advanced.** Requested by the user: one authoritative file the app is
"injected" from, a UI to tweak it (e.g. what "Beginner" or "Technical" mean),
and a reset that reverts to the *current* golden text — so a later prompt fix in
the repo also flows into a reset.

- **`prompts.defaults.json`** (repo root, committed) now holds every prompt
  string the app sends: 101 blocks across 8 groups (Shared, Outline &
  subheadings, Content, Tone & depth, Context & task, Spark, Spark modes, Image
  search). Each block carries `group`, `label`, `help`, `tier` and `text`.
  Blocks with `"tier": "careful"` are parsed by the app (the `1. ` list format,
  the `mermaid` fence info string, ```image-search blocks, Spark's `# ` title
  line, the image judge's one-word verdict) and the panel shows ⚠ for those.
- **`prompt_store.py`** loads the golden file at import (missing/invalid =
  clear RuntimeError, since a silent fallback would mean running prompts nobody
  can find) and resolves `get(key)` against **`prompts.local.json`** (sparse
  overrides, gitignored, mtime-cached). `blocks()`, `set_overrides()`,
  `reset()` and `check_placeholders()` back the API; writes are atomic
  (tmp + replace) and UTF-8.
- **Reset semantics are exactly as asked**: an override is *deleted*, never
  snapshotted, so reset always yields whatever `prompts.defaults.json` says at
  that moment. Verified by mutating the golden text in-process and confirming
  the reset prompt picked it up.
- **Refactor with no behaviour change**: `prompts.py`, `sparks.py` and
  `images.py` now only choose and assemble blocks. `SYSTEM_PROMPTS`,
  `_TONE_HINT`, `_DEPTH_HINT`, `OVERRIDE_NOTE`, `CONTINUATION_PROMPT`,
  `DEFAULT_TEMPLATES`, Spark mode text and the image judge/rewrite prompts are
  gone from code; `style_line()`, `override_note()` and `continuation_prompt()`
  read live (overrides apply on the next generation, no restart).
  **Golden test: captured 60 assembled prompt sets before the refactor
  (3 modes × length × diagram/image frequency, no-images/no-diagrams,
  use-images, summary/terminology toggles, every tone and depth, refine,
  standing preference, em-dash ask, context + outline, all 10 Spark modes,
  both image utility prompts) and re-captured after — 60/60 byte-identical.**
  One character differed on the first pass (`("![...](...)")` vs `("![...]")`)
  and was fixed in the golden file; the diff is why the test exists.
- **API**: `GET /api/prompts`, `POST /api/prompts` (sparse updates, warn on
  dropped placeholders, reject unknown keys), `POST /api/prompts/reset`
  (`{keys:[…]}` or `{}` = all), `POST /api/prompts/preview` (assembles the real
  messages for a mode/tone/depth/length).
- **UI**: new *Advanced — prompt text* disclosure in ⚙ Settings
  (`static/js/prompts-panel.js`, markup + CSS): group selector, filter,
  per-block textarea, "edited" badge, ⚠ tier marker, per-block Reset, Save,
  Reset all (confirmed), and a Preview pane that renders the assembled
  system/user messages.
- Verified end to end on an isolated server (temp `BOOKS_DIR`, temp settings
  and temp `prompts.local.json`), driven in a real browser: 101 blocks render,
  groups populate, editing `tone.technical` + Save persists (`modified: true`),
  the Preview output contains the edit, per-block Reset restores the golden text
  and clears the badge, Reset all returns all 101 to unmodified. Placeholder
  validation flags a template that drops `{title}`; unknown keys are rejected
  with 400.
- `.gitignore` now ignores `prompts.local.json`. `CLAUDE.md` gained a "Prompts:
  the words are data" section and the portable-sync list now includes
  `prompt_store.py` + `prompts.defaults.json`; README documents the panel. All
  changed files (including the new golden JSON) synced to
  `dist-portable/Rextbooks/`.

## 2026-11-15 (night)

**Fix: Length = High produced roughly half the content on Gemini that it did on
DeepSeek.** Reported from a real Gemini section ("Nature", 791 words) generated
with Length set to High.

- The Length DEFAULTs were adjectives, not targets: High was just "Go deep —
  cover the subsection thoroughly, with more examples, nuance and supporting
  detail than a brief overview would." DeepSeek reads that as ~2,000 words;
  Gemini's lite models read it as ~800. Nothing in the prompt gave either model
  a number to hit, so the setting was effectively provider-dependent.
- `prompts.py` `_content_system_prompt` now gives concrete ranges — Low
  200-350 words, Medium 600-900, High 1,400-2,000 — plus "use '##' subheadings
  to structure it" and an explicit anti-padding clause ("reach that length with
  real content … never with padding, repetition or restating the same point")
  so the range can't be satisfied by waffle. Still DEFAULTS, so the user's own
  prompt (or the book's standing preference) can override them.
- Measured on the same section prompt with the same model: 3 runs of the new
  High setting produced **2,033 / 1,713 / 1,772 words** with 8-10 `##`
  headings, against 791 before. Wall-clock went from ~10s to ~27-32s per
  section, which is expected for ~2.5x the output.
- `prompts.py` re-synced to `dist-portable/Rextbooks/`; server restarted.

## 2026-11-15 (evening)

**Fix: sections still coming out cut off — Gemini sometimes ends the stream with
no `finish_reason` at all.** Reported after the continuation fix with a
Psychology section saved as 864 chars ending `- Mind: The private, internal`.

- **Diagnosis (not a model-size problem).** Reproduced against the live API with
  the user's own model (`gemini-3.5-flash-lite`) and the same prompt: one of
  three attempts returned **152 chars in 2.7 s with `finish_reason: None`** —
  the server just closed the SSE stream mid-sentence, no error chunk, no
  terminal chunk ("…consciousness, memory, and"). The other two completed
  normally (3.5k / 2.6k chars, `finish_reason: "stop"`). So it is an
  intermittent provider-side abort, not an output-token limit and not the model
  being too small. `meta["truncated"]` was false for it, which is why the
  continuation added earlier never fired — that path only keyed off
  `finish_reason` being "length"/"MAX_TOKENS".
- **`llm.stream_chat` now reports it** as `meta["incomplete"]`: a stream that
  ends without any terminal chunk never reported a finish reason.
- **`app.py` continues on that signal too**, but only when the text visibly
  stopped mid-thought (`_looks_unfinished`): an unterminated ``` fence, or a tail
  that doesn't end on terminal punctuation / a closing bracket / emphasis marker
  / a table row. The shape check is deliberately gated on "no finish_reason at
  all", so a normal reply is never second-guessed, and it only applies to prose
  modes (content, spark) — list modes rely on `truncated` alone, since a
  finished numbered list legitimately ends without punctuation. Status copy now
  distinguishes the two causes ("hit its output limit" vs "the reply stopped
  early"), and `done` still carries `truncated` for the client's warning.
- Verified offline (fake stream with `finish_reason=None` → one continuation,
  stitched text, `done: {truncated: False, continuations: 1}`; shape-check table
  including `- Mind: The private, internal` → unfinished, `**bold**` / `| a | b |`
  / closed fences → finished) and live: a real Gemini stream deliberately closed
  after 309 chars, no finish_reason → continued automatically, final text 7,362
  chars ending on a complete sentence. Four unmodified live runs of the same
  Psychology section completed cleanly at 6–10k chars.
- Also found **two processes listening on port 5000 at once** again (PIDs 10052
  and 20684, different parent shells). Both killed, one clean server started
  (detached, logging to `%TEMP%\rext-server.log`) — a stale server is exactly
  the kind of thing that makes a fix look like it "didn't work", since the
  browser may be talking to the copy with the old code.
- `app.py`, `llm.py` and `static/js/ai-dock.js` re-synced to
  `dist-portable/Rextbooks/`.

## 2026-11-15 (later still)

**Gemini model list in Settings, and a pasted API key now saves itself.**

- **More Gemini models to toggle between** (`config.PROVIDERS["gemini"]`).
  `models` was `["gemini-3.8-flash"]`; it is now
  `gemini-3.8-flash`, `gemini-3.6-flash`, `gemini-3.5-flash-lite`,
  `gemini-3.1-flash-lite` (newest first, default first). That list is what
  `/api/settings` returns as `models` and what `settings-panel.js` fills the
  `<datalist>` behind the Model field with, so the field is a dropdown of
  suggestions that still accepts any typed name. Requested by the user so they
  can switch models while comparing which one stops timing out.
- **A pasted key is saved without hunting for Save.** The key input had no
  Enter handler at all — the dialog isn't a `<form>`, so pasting a key and
  pressing Enter silently discarded it, and the key only persisted if the user
  then clicked Save. `settings-panel.js` now commits the key on Enter and on
  `change` (leaving the field), and "Test key" saves the key it just tested
  when the test passes. New `savePastedKey()` deliberately does *not* call
  `applyLlmState()`, which would repaint the model field from the server and
  throw away a model name typed but not yet saved; it only clears the key box,
  flips its placeholder to "saved — leave blank to keep", and updates the
  status line. Values under 20 characters are treated as a half-finished paste
  and left alone (Save still accepts anything).
- **Test key works on a saved key**: with the field empty it now tests the key
  already stored for that provider (the server already fell back to it) instead
  of demanding a re-paste.
- Settings copy and README updated to say the key saves on Enter and that the
  Model field is a dropdown of known names.
- Verified on an isolated scratch server (port 5099, temp `BOOKS_DIR` and
  temp `config._SETTINGS_FILE` so the real key was never touched), driven in a
  real browser: the dropdown lists all four Gemini models for both providers'
  fields; pasting a key + Enter gives "API key saved on this machine ✓",
  `/api/settings` reports `keySource: settings`, the temp settings file contains
  it; a later Save of author/model keeps the key; the blur path saves too; and
  reopening the dialog shows "saved — leave blank to keep". Already-correct
  behaviour confirmed beforehand with the test client: unrelated saves
  (author, model) preserve `providerKeys`.
- `config.py`, `static/js/settings-panel.js` and `templates/index.html`
  re-synced to `dist-portable/Rextbooks/`.

## 2026-11-15 (later)

**Fix: Gemini content generation stopping mid-sentence (silent output-limit
cut-off).** Reported by the user: sections generated with Gemini stop
mid-sentence and get saved that way.

- **Diagnosis (reproduced against the real API, on the user's own preset).**
  `gemini-3.5-flash-lite` via the OpenAI-compatible endpoint, no `max_tokens`
  sent, so the provider applies its own output cap — and on that endpoint the
  hidden thinking pass counts against the *same* budget. When it runs out, the
  stream simply ends with `finish_reason: "length"` and the text stops
  **mid-word** (confirmed: `max_tokens=150`/`400` both end `…depending on` /
  `…number of vert`). That matches the evidence in the saved book — the
  section "Deadlock Detection and Recovery — Content" ends `…If the vict`.
  `app.py` already emitted a "hit its output limit" status for that case, but
  `onDone` immediately overwrote it with "Content updated ✓", so the user had
  no way to tell a cut-off from a clean finish, and the partial text was saved
  as if complete.
- **Automatic continuation instead of a cut-off** (`app.py`
  `_stream_chat_response`, `prompts.CONTINUATION_PROMPT`). When a round ends
  truncated, the server now re-asks the model with the text written so far as
  the assistant turn and "continue from exactly where it stopped, output only
  the remainder" as the final user turn, then appends the result. Up to
  `MAX_CONTINUATIONS = 2` rounds; deltas keep streaming so the UI never goes
  quiet. `_trim_continuation_overlap` drops a repeated opening — it checks
  whether the start of the new text already appears in the tail of the old
  (10+ chars), not just exact prefix repeats, because a model resuming inside
  a word restarts at the start of that sentence (`…If the vict` → `If the
  victim is chosen…`); when it does trim, the corrected text is sent as a
  `revise` event so the client's buffer matches. Every truncation is logged to
  stderr with the finish reason and character count.
- **The cut is no longer reported as success.** The `done` event now carries
  `{truncated, continuations}`; `api.js` passes it to `onDone`, and
  `ai-dock.js` shows "Content saved, but the model hit its output limit — the
  ending may be missing…" (error styling) instead of "Content updated ✓" when
  even the continuation rounds ran out. Bulk generate counts and reports
  cut-short blocks in its final summary (`streamOnce` now resolves
  `{text, truncated}`).
- Verified: (1) offline, with a fake `llm.stream_chat` — clean continuation
  stitches correctly, an overlapping continuation is de-duplicated to one
  clean sentence, and a stream that is *always* truncated stops after 2
  continuations with `truncated: true` in the done payload; (2) live against
  Gemini, forcing round 1 to cut at `max_tokens=260` — round 1 reported
  `length`, round 2 finished `stop`, final text 9,964 chars ending on a
  complete sentence with no duplicated content, `done: {truncated: False,
  continuations: 1}`.
- `app.py`, `prompts.py`, `static/js/ai-dock.js` and `static/js/api.js`
  re-synced to `dist-portable/Rextbooks/`.
- Note: sections already saved truncated stay truncated — regenerating (or
  editing) that section is the only way to repair them.

## 2026-11-15

**Fix: Gemini diagrams still landing in ```text fences, and Gemini collapsing
bulleted lists onto one line.** Reported by the user with two screenshots from a
real Gemini section on management functions/roles: a management-cycle diagram
shown as a dark code block of raw `flowchart LR` source, and Mintzberg's roles
rendered as a paragraph of literal asterisks ("...organization: * **Figurehead:**
... * **Leader:** ...").

- **Renderer now recognises a diagram by its body, not just its fence label**
  (`rendering.py`). The previous entry added a prompt RULE forbidding a figure
  inside a ```text / ```plaintext fence; Gemini ignored it and did exactly that
  again, so the prompt alone clearly isn't authoritative. A new
  `_relabel_diagram_fences` pass treats a text/plain/mermaid/mmd/unlabelled
  fence as a diagram when its first non-blank line starts with a Mermaid diagram
  keyword (`flowchart`/`graph` + direction, `sequenceDiagram`, `erDiagram`, …) —
  the same `<figure class="mermaid-figure">` output as a ```mermaid fence, so
  the client, PDF and EPUB paths all pick it up unchanged. A text fence whose
  contents is genuinely literal text is still rendered as a code block.
- **Inline bullet runs reflowed into real lists** (`rendering.py`,
  `_reflow_inline_lists`). Markdown only starts a list item at the beginning of
  a line, so "lead-in: * item * item * item" on one line was rendering as
  literal asterisks. A conservative pre-`md.convert` pass now splits such a line
  into a proper `- ` list. Guardrails so prose can never be mangled: needs 2+
  separators, never matches inside a code fence, skips headings/quotes/tables/
  indented code/lines already starting with a list marker, never treats a lone
  ` *word* ` emphasis marker as a separator, requires each item to be 8+ chars
  and multi-word, and requires the lead-in to end with ":" unless there are 3+
  items.
- **Prompt** (`prompts.py` content RULES, and the same rule in `sparks.py`): a
  new invariant telling the model to write every list as a real Markdown list,
  one item per line, never inline `*` / `•` separated. RULE rather than DEFAULT
  because the renderer's line-based parsing is what depends on it.
- Verified: rendering the exact reported text through `render_markdown` (and
  through the live `/render` endpoint via Flask's test client, with `BOOKS_DIR`
  and `config._SETTINGS_FILE` pointed at temp dirs and the real `./books`
  untouched) produces 2 mermaid figures, 3 `<li>` items, keeps a genuinely
  literal ```text block as a code block, and leaves `*emphasis*` in prose alone.
  No data migration needed — the fix is at render time, so already-saved broken
  sections display correctly after a server restart.
- `rendering.py`, `prompts.py` and `sparks.py` re-synced to `dist-portable/Rextbooks/`.

## 2026-11-14 (later still)

**Fix: mojibake in Gemini-generated text, and Gemini drawing diagrams as ASCII
art.** Reported from a real Gemini section: "product or serviceâ€"" instead of
"product or service—", plus a 2x2 efficiency/effectiveness diagram emitted as
a ```text block made of box-drawing characters.

- **Encoding (real bug, affected DeepSeek too).** `requests` falls back to
  ISO-8859-1 for any `text/*` response that doesn't declare a charset, and
  Gemini's SSE endpoint sends `text/event-stream` with no charset. So
  `iter_lines(decode_unicode=True)` was decoding perfectly good UTF-8 bytes as
  Latin-1: `—` (E2 80 94) became `â€"`, box-drawing characters became runs of
  `â`, and it was written into the book that way. `llm.stream_chat` now sets
  `resp.encoding = "utf-8"` before reading the stream — SSE is UTF-8 by spec,
  so the spec wins over the header. The non-streaming paths were already
  correct (`resp.json()` guesses UTF-8 from the bytes).
  Note: this only fixes *new* generations — sections already saved with
  mojibake keep it until regenerated (mapping is reversible if we want a
  repair pass).
- **Prompt (why Gemini drew ASCII art).** The diagram RULE said "every diagram
  must be a valid Mermaid fenced code block ... with plain-text labels" — the
  word "text" plus a model that likes to draw carried it into a ```text box.
  The rule now names the failure modes explicitly: only ```mermaid, short
  plain-word labels, no LaTeX/HTML, no ASCII art, no box-drawing characters,
  and never a figure inside a ```text / ```plaintext fence. It lives in RULES
  (an invariant the renderer depends on), not DEFAULTS, so it applies to every
  provider and is not user-overridable; DeepSeek already complied, so nothing
  changes for it.
- Verified: a fake SSE response that reproduces requests' Latin-1 fallback
  decodes cleanly (em dash + box-drawing intact, no `â`), the same text parses
  correctly out of the `/api/ai/generate` event stream, and the built system
  prompt contains the new prohibitions. `llm.py` + `prompts.py` re-synced to
  `dist-portable/Rextbooks/`.

---

## 2026-11-14 (later)

**Fix: Gemini preset pointed at retired model names; Test key too impatient.**
Reported from a real run: Test key on `gemini-2.5-flash` returned HTTP 404
("no longer available to new users … use models/gemini-3.8-flash"), and the
same test against `gemini-3.8-flash` died at
`Read timed out (read timeout=30)`.

- `config.PROVIDERS["gemini"]`: default/known model is now
  `gemini-3.8-flash` instead of `2.5-flash` / `2.5-pro` / `2.0-flash`, all of
  which Google has retired for new keys. `utility_model` is now `None` (reuse
  the content model) — the cheap non-thinking Flash models are precisely the
  ones that get retired first, so depending on one was a latent break; the
  hidden-thinking guard now rests on `llm.py`'s visible-output floor instead.
  Comment records that a retired name fails loudly with a suggested
  replacement, so the free-text Model field plus the Test-key message is the
  intended recovery path — no code change needed next time.
- `llm.py`: `_UTILITY_TOKEN_FLOOR` 256 → 1024 (a cap, not a cost), so a
  thinking model's hidden pass cannot starve a 50-token judge call.
  `test_key()` timeout was `(10, 30)` → `(10, 90)` — a cold first call to a
  thinking model legitimately exceeded 30s; a timeout now says so in plain
  language ("didn't answer within 90s … try Test key again, or choose a faster
  model") instead of dumping a `HTTPSConnectionPool` traceback. A 404 from
  Test key also appends "the model name may have been retired … paste that
  into Model".
- `_error_detail()` now unwraps Google's list-wrapped error body
  (`[{"error": {...}}]`) — that's why the raw JSON was being shown verbatim
  rather than just the message.
- README / `.env.example` examples updated; `config.py` + `llm.py` re-synced to
  `dist-portable/Rextbooks/`.
- Verified with a fake transport: new default, no retired names offered,
  utility call uses the content model with `max_tokens` 1024 and no
  `reasoning_effort`, list-wrapped errors parsed, 404 hint present, timeout
  wording correct, and DeepSeek's `reasoning_effort="none"` / `max_tokens=50`
  path untouched.

---

## 2026-11-14

**Selectable generation provider: DeepSeek ⇄ Google Gemini.** The app now talks
to any OpenAI-compatible chat endpoint through one client, and the provider +
model are a Settings choice rather than a hardcoded constant. Both providers
are built in; each keeps its own API key and model, so switching back and forth
never means re-entering anything, and the switch applies on the next request
with no restart.

- `config.py`: replaced `DEEPSEEK_MODEL` / `DEEPSEEK_BASE_URL` / `_ENV_API_KEY`
  with a `PROVIDERS` preset table (label, base URL, default/known models,
  utility model, context budget, env-var names, key placeholder) plus per-call
  accessors — `get_llm_provider()`, `get_llm_model()`, `get_llm_base_url()`,
  `get_api_key(provider)`, `llm_profile()` (server-only, has the key) and
  `llm_status()`/`llm_providers()` (browser-safe: key presence only). The old
  constants were import-time snapshots, which would have made a Settings switch
  require a restart; resolution is now per call, same reasoning as the existing
  `SEND_FILE_MAX_AGE_DEFAULT = 0`. `CONTEXT_CHAR_BUDGET` became
  `get_context_char_budget()`, so the budget is sized per provider.
- Keys are now stored per provider (`providerKeys` in `local_settings.json`).
  The old single `deepseekApiKey` field is still read, and the first write
  migrates it into `providerKeys.deepseek` — existing installs, including the
  portable copy, keep working untouched.
- New `llm.py` is the old `deepseek.py` body made provider-agnostic (base URL,
  model and key come from the active preset). `deepseek.py` is now a three-line
  alias so older imports keep working.
- DeepSeek-specific guardrails, and how they're expressed for Gemini without
  leaking into DeepSeek (all via preset capability flags, never `if provider`):
  - `reasoning_effort="none"` (skips DeepSeek's hidden reasoning pass, which
    otherwise eats a `max_tokens=50` judge call's whole budget and returns an
    empty reply) is only sent to a provider whose preset says it supports it.
    Gemini gets a non-thinking `utility_model` (`gemini-2.0-flash`) for those
    short internal calls instead, plus a 256-token visible-output floor if a
    caller explicitly asks for "none". `images.py` now passes `utility=True` and
    no longer names DeepSeek.
  - New provider-agnostic `finish_reason` handling in `llm.py`: a silent
    truncation (`length` / `MAX_TOKENS`) sets `meta["truncated"]` and the SSE
    wrapper emits a "response may be cut short" status instead of the stream
    just ending; a safety block with no content (`SAFETY`,
    `PROHIBITED_CONTENT`, `content_filter`, …) raises an error naming the
    provider instead of looking like "the model returned nothing". Error
    messages now include the provider's own `error.message`.
- `app.py`: `/health` and `/api/settings` report provider/label/model;
  `/api/settings` accepts `provider` + `model`; `/api/settings/test` tests the
  selected provider/model and explains a missing key by provider name; the SSE
  `start` payload carries provider/label/model.
- Settings dialog: new **Provider** select (applies immediately on change) and
  **Model** field (free text + per-provider suggestions, blank = default), both
  repainted from server state; the key field is relabelled per provider and
  shows "saved — leave blank to keep" like the Pexels field. "Remove key" is
  scoped to the provider on screen. `ai-dock.js` no longer says "Contacting
  DeepSeek".
- Docs: README (provider setup, env vars, file tables) and `.env.example`.
- **Verified** with a redirect-settings scratch instance + fake transport:
  both providers' URL/model/params, no `reasoning_effort` sent to Gemini, no
  utility-model override for DeepSeek, truncation/block/HTTP-error paths,
  per-provider model and key persistence, legacy-key migration, `/health`, and
  the real Settings UI driven in a browser (switch, save, reload, remove).
  Every changed file was then synced into `dist-portable/Rextbooks/`, and the
  embedded interpreter compiles them.

Gotcha hit during verification, worth remembering: the first scratch server
survived `kill_terminal` (the shell dies, the python child doesn't) and kept
holding port 5099, so a second server bound the same port and requests were
answered by the stale one — exactly the "two processes, one port" trap already
noted in CLAUDE.md. Also, bare `python` in a fresh terminal here is *not* the
interpreter that has the app's deps; use `.venv\Scripts\python.exe`.

---

## 2026-10-05

**EPUB validity investigation (no code changes).** User reported that every
EPUB from the app fails to upload to Google Play Books: it processes for a
long time, then fails. Exported their real "Business Management" book (a
read-only copy in a scratch `BOOKS_DIR`, settings file redirected): 20.3 MB
EPUB from 18.2 MB of images (69 files, largest 1.5 MB), 188 files, chapter
XHTML files at most ~65 KB. Size looks very unlikely to be the cause.

Ran W3C EPUBCheck 5.1.0 (with a portable JRE, both downloaded into the
scratchpad only): **0 fatal, 3 errors, 1 warning.**
- **ERROR RSC-005, duplicate IDs.** Each section's Markdown is rendered
  separately, and the `toc` extension slugs headings per section. When a
  chapter's sections are concatenated into one `chN.xhtml`, recurring
  headings collide: `id="summary"` had 59 extra copies and
  `what-this-means-for-you-as-a-strategist` had 22. Only heading IDs collide
  (no footnote IDs in this book). Nav links target node anchors, so
  navigation isn't broken; the file is just invalid. EPUBCheck reports it
  once per affected file, hence 3 errors.
- **WARNING OPF-085, invalid UUID.** `dc:identifier` is
  `urn:uuid:<32 hex chars>`, the raw book id with no dashes, but a `urn:uuid`
  must be 8-4-4-4-12 formatted.

Everything else passed: mimetype first and stored, manifest complete, no
broken references, no remote resources, image media types match the actual
bytes, and all XML is well-formed. A separate cosmetic issue spotted while
reading `epub.py`: `_xmlify`'s `&`-escaping turns any named HTML entity
(e.g. `&nbsp;`, which Chrome's DOM serialisation emits for U+00A0) into
visible literal text. Not present in this book.

Not fixed yet; reported to the user with the fixes (dedupe or prefix
heading IDs per chapter, and format the UUID properly) and a suggested
small-EPUB upload test to tell a file problem apart from a Play Books-side
one.

---

**Custom export colour palettes.** A dashed "+ New palette" tile now follows
the last palette in the Export dialog. It opens an inline editor: a name
field, one row per palette role (Background, Body text, Headings, Accent,
Muted — each with a short description of what it colours in the export), a
native colour picker plus a synced hex field per role, and a live mini-page
preview. The editor starts from whichever palette is currently selected.
Saving selects the new palette. Custom palettes get a red ✕ at their
top-right corner on hover (always visible on touch screens, where there's no
hover); built-ins never do. Deleting asks for confirmation, and if the
deleted palette was selected the book falls back to "Popular". Escape closes
the editor first, then the dialog.

- **Storage**: global, in `local_settings.json` under `customPalettes`
  (`config.get_custom_palettes` / `save_custom_palette` /
  `delete_custom_palette`), not per book, so a palette made once is
  available to every book. Keys are `custom-<10 hex>` so they can never
  collide with a built-in.
- **One integration point**: `palettes.get()` now resolves custom keys, and
  every export path already goes through it (PDF via the `/preview` render,
  EPUB, running-header and page-number stamping). No export code changed.
  An unknown or deleted custom key falls back to the default palette rather
  than erroring.
- **Validation** (`palettes._clean`): every role must be strict `#RRGGBB`.
  This is load-bearing: the values are interpolated straight into export CSS,
  and the exports append alpha suffixes like `{accent}22`, which a 3-digit
  hex would turn into invalid CSS. Labels are stripped and capped at 40
  chars; max 50 custom palettes. Stored palettes are re-validated on every
  read too, since `local_settings.json` is a hand-editable file.
- **XSS**: the old swatch renderer built tiles with `innerHTML` including
  `p.label`, harmless for hard-coded names but an injection hole once names
  are user-typed. Tiles are now built with `createElement`/`textContent`.
- **Ordering**: Flask sorts JSON object keys by default, so custom palettes
  would have landed alphabetically mid-grid. The API marks them
  `custom: true` with a `created` timestamp, and the client orders built-ins
  first, then customs oldest-first, then "+".
- Palettes are re-fetched each time the dialog opens, so one created in
  another tab shows up.
- **API**: `GET /api/palettes` (built-ins + customs), `POST /api/palettes`
  (201, or 400 with a readable reason), `DELETE /api/palettes/<key>` (400 for
  a built-in, 404 for unknown).

Verified on an isolated server (scratch `BOOKS_DIR`, and
`config._SETTINGS_FILE` redirected to a scratch file, because palettes live
in the settings file, not the books dir; the real `local_settings.json` hash
was confirmed unchanged afterwards). 17/17 API checks passed, including
rejecting a CSS-injection attempt, 3-digit hex, missing roles, a blank name,
and deletion of a built-in, plus custom colours (and alpha-suffixed variants)
appearing in the real export HTML. Headless-Chrome UI test: "+" is always
last; built-ins have no ✕; editor rows prefill from the selected palette;
hex ↔ picker ↔ preview stay in sync; invalid hex is flagged and reverts on
blur; Escape closes only the editor; a name containing `<b>` renders as
literal text; the ✕ is invisible until hover; two customs stay in creation
order; deleting the selected one falls back to Popular; deletion persists.
Screenshots checked in both dark and light themes. One fix came out of that:
role descriptions were truncated with an ellipsis, so they now wrap. A real
PDF export with a custom dark palette and page numbers rendered correctly
(3 pages, 4 outline entries, cover in the custom colours).

Synced all 8 changed files to `dist-portable/Rextbooks/` (hash-verified).
The production server on port 5000 was the user's own `python app.py`
terminal process, so it was left for the user to restart rather than killed.

---

## 2026-10-02

**Portable build verification (no code changes).** User asked to "recompile"
`dist-portable/Rextbooks/` and confirm it's current. Hash-compared every
root `.py` file plus everything under `static/js`, `static/css`, and
`templates/` against the main tree (byte-for-byte, via `hashlib.sha256` —
not a line-count/timestamp check) — all already identical, since this
session's fixes (the image-rendering saga's `ai-dock.js`/`block.js` changes,
and `app.py`/`images.py`/`prompts.py` for the hallucinated-image-tag fix)
were copied over incrementally as they were made. Confirmed `pylibs`
satisfies every `requirements.txt` pin (Flask 3.1.3, Markdown 3.10.3,
requests 2.34.2, python-dotenv 1.2.3, Pillow 12.3.0, pypdf 6.19.0, reportlab
5.0.1 — all well above the stated minimums). Then actually ran the portable
build's own embedded interpreter (`dist-portable/Rextbooks/python/python.exe`,
not the project's dev `.venv`) against a scratch `BOOKS_DIR`, and fetched
`/`, `/api/books`, and the two most-recently-fixed static files over real
HTTP — confirmed `block.js` serves the retry-before-placeholder logic and
`ai-dock.js` serves the `waitForBlockImages` fix, not stale copies. Portable
build is confirmed current; nothing needed copying this time.

(Mid-task note: the Bash tool's shell lost its PATH to Git-for-Windows'
Unix tools partway through this check — `diff`, `grep`, `mkdir`, `curl`,
`ls`, `sleep` all started failing with "command not found" for no apparent
reason, which **silently produced false-positive "DIFFERS" results** in an
early `diff`-based comparison loop, since `! diff -q ... > /dev/null 2>&1`
reports true both when files differ *and* when `diff` itself fails to run.
Caught by cross-checking with a `hashlib`-based Python comparison instead,
which gave a clean, trustworthy answer. Switched to the PowerShell tool for
the rest of the task once Bash's coreutils access proved unreliable —
worth remembering: an empty-diff result from a shell loop like that isn't
trustworthy on its own if the shell's own tool availability hasn't been
verified first.)

---

## 2026-09-29

**Actual root cause found — the three fixes below were chasing the wrong
layer entirely.** User sent the raw Markdown of a failing section, and it
showed the real answer immediately:
```
![The workforce: the only input that thinks back](/assets/placeholder)

test

![People are the only business input that can learn, choose, improve — or leave]
(/assets/0596599aeb074814b9a63ec7c0f59bae/6fb11a80c1b5415dace14ee9bc437dc7.jpg)
*Photo by Yan Krukau on Pexels*
```
The first image's `src` is the **literal string** `/assets/placeholder` —
not a race, not a timing bug, a genuinely, permanently dead link (confirmed
in the server log: repeated `GET /assets/placeholder` → 404, hammered
repeatedly by the session 3 retry logic, which correctly identified it as
broken every time because it *is* broken). The second image right next to
it is a real, correctly-resolved one. So in one single generation, the
model used the proper `\`\`\`image-search` mechanism for one image and, for
another, hand-wrote a raw Markdown image tag with a made-up path instead —
directly violating the explicit RULE in `prompts.py` that forbids this.

Root cause: `prompts.py`'s content-mode RULE already told the model "NEVER
write a Markdown image tag yourself... request one with a
\`\`\`image-search block instead" — but when "extra context" or "whole
book" context (added earlier this session) includes another
already-generated section, that context can contain a *real*, already-
resolved `![...](/assets/<hash>/<uuid>.jpg)` from the app's own past
resolution. The model sees that pattern in its own context and imitates it
for a new image it wants, producing a fake path since it has no real one —
confirmed as literally `/assets/placeholder`, a value that reads like a
lazy stand-in a model reaches for. This explains both "sometimes works,
sometimes doesn't" (only happens when context includes a prior resolved
image) and the user's own hunch that it traces back to whichever change
introduced heavier context ("Whole book" context, added in the same batch
as Pages export) — correct in spirit, even if Pages export itself wasn't
the mechanism.

Two-part fix:
- **Defense in depth (the real fix)**: new `images.strip_raw_image_tags()`
  — regex-strips any raw `![...](...)`  tag from the model's output.
  Wired into `app.py`'s `_stream_chat_response` to run *unconditionally*
  (whenever "Use images" is on) and *before* `resolve_image_placeholders`
  — at that point nothing has legitimately been resolved into a raw tag
  yet, so anything already in that shape is the hallucination. Runs even
  when no `\`\`\`image-search` block is present at all (the original bug:
  the hallucinated tag was the *only* image markup in that pass, so the old
  code's `if images._PLACEHOLDER_RE.search(full):` guard skipped resolution
  entirely and the raw dead link sailed straight through unprocessed).
  Emits a `revise` SSE event if stripping alone changed the text, same as a
  real resolution would. Logged server-side (`dropped N hand-written image
  tag(s)...`) whenever it fires.
- **Prompt reinforcement**: strengthened the RULE in `prompts.py` to name
  the exact failure mode — explicitly says a real `/assets/...` path seen in
  provided context is the app's own past resolution for a *different*
  section, not a template to imitate, and calls out `/assets/placeholder`
  as a specific example of what not to invent.

Verified: `images.strip_raw_image_tags` unit-tested against the user's
exact reported text (correctly identifies both raw tags when run on
already-resolved text — which is *why* it must only ever run pre-resolution,
never post-hoc); a staged test simulating raw model output with one
hallucinated tag + one legitimate `\`\`\`image-search` block confirmed the
fix drops only the hallucinated one and lets real resolution proceed
normally. 4 live end-to-end generations through the real `/api/ai/generate`
SSE endpoint, deliberately feeding an already-resolved image via context
(the exact trigger condition) — model didn't hallucinate in any of the 4
(expected; it's probabilistic), all four completed cleanly with no
regression. Synced `app.py`, `images.py`, `prompts.py` to
`dist-portable/Rextbooks/`. **This needed a full server restart** (unlike
the earlier JS-only fixes) — the old production process
(`python -c "import app; ..."` on port 5000, launched with the bare system
Python) was stopped and restarted with the project's venv Python (the
system Python lacks `requests` and failed to start — worth noting for next
time: the user's long-running production server apparently runs from an
environment with the dependencies available on `PYTHONPATH` some other way
than what a fresh `python -c "import app"` from the system interpreter
gets; the venv interpreter is the reliable way to relaunch it). Confirmed
the restarted server is serving the user's real `./books` directory (their
actual "Business Management" book, matching the asset hash from their
screenshot, is present via `/api/books`).

The client-side fixes below (retry-before-placeholder, event-listener-only
`watchImages`, deferred `store.setContent`) were not the actual cause of
this specific bug, but they're real, verified improvements in their own
right (a genuinely interrupted image load — from whatever cause — now
self-heals instead of permanently breaking) and are staying in place.

---

**Third follow-up — added self-healing retry; extensive stress-testing could
not reproduce the user's continued failure, so this makes the failure mode
recoverable regardless of its exact remaining cause.** User reported it
happening again after the previous fix, on an already-populated section,
and suspected it might relate to Mermaid diagram rendering (the one setting
they'd changed). Tested that combination specifically — 2 images + 1 diagram
together, in the same 55-block book, High frequency for both — 4 clean
runs. Then stress-tested harder: network throttled to ~200KB/s with 400ms
latency and browser cache disabled (forcing a real, slow Mermaid CDN
refetch) — 3 more clean runs. Then 3x repeated regeneration on an
already-populated section (matching "I even regenerated content") — 3 more
clean runs. 10/10 across every variation constructed, including the user's
specific diagram hypothesis; could not reproduce the failure to find a
further root cause. User confirmed testing in Chrome, ruling out a
browser-engine difference from the (also Chrome-based) headless testing.

Rather than keep guessing blindly, made the failure mode self-healing:
`watchImages()` in `block.js` now, on a genuine `error` event, probes the
exact same URL once more with a fresh `Image()` before permanently showing
the placeholder. Every resolved image this app produces is a same-origin
`/assets/` file already fully written to disk before its `<img>` tag ever
reaches the browser (confirmed repeatedly this session), so a load failure
is expected to be transient rather than a genuinely missing file — a retry
should succeed whatever the underlying cause (an interrupted request from
some other re-render path this session didn't specifically test, e.g.
`tree.js`'s `forceRender()` via the edit-lock/focusout mechanism, a one-off
network hiccup, etc.). If the retry succeeds, the `<img>` is reloaded with a
cache-busting query param (forcing an actual reload rather than a same-value
no-op `src` assignment) instead of showing a placeholder; a `console.warn`
either way makes a genuine remaining failure immediately diagnosable from
the browser console without digging through the Network tab. Verified
end-to-end against the *actual* `block.js` code (not a reimplementation): a
real image was resolved and saved to disk via `images.resolve_image_placeholders`,
embedded in a real book, and CDP's `Fetch` domain was used to deterministically
fail the *first* request for that exact URL (a genuine, forced network-level
failure — not a simulated detection bug) — the app recovered automatically:
`naturalWidth: 1280`, zero `.fig-placeholder` elements, and the expected
`[image] load failed once but a retry succeeded…` message in the console.
Synced to `dist-portable/Rextbooks/static/js/block.js`.

---

**Second follow-up — the `waitForBlockImages` fix (below) was still
incomplete; the actual root cause is now fixed.** User confirmed the hard
refresh fixed previously-broken images (expected — a plain, single render of
already-saved content never hits this race) but a *new* generation on a
real, sizeable book still produced one broken placeholder among two images.
Root-caused for real this time: `static/js/block.js`'s `watchImages()` used
a synchronous (well, one-frame-deferred, per the first attempt below)
`img.complete && img.naturalWidth === 0` check to catch "already known bad"
images fast, on top of the `error` event listener. Verified empirically via
a focused CDP test (`data:` URL images, since they load fast enough to
control precisely): recreating a fresh `<img>` with a `src` the browser has
already loaded once *can* resolve `complete`/`naturalWidth` **synchronously**,
immediately after insertion — contrary to the assumption behind the earlier
rAF-deferred version. That's exactly the shape of `renderTree`'s teardown+
rebuild: a fresh `<img>` for a just-loaded URL, checked essentially
immediately. If that synchronous resolution ever lands mid-way through a
re-decode (a genuinely separate browser-internal race, still not fully
pinned down at the browser-implementation level, but irrelevant to the fix),
it reports a false `naturalWidth: 0` and `replaceBrokenImg` permanently
swaps in the placeholder — no retry, ever.

The actual, complete fix: removed the proactive check entirely. Per the
HTML spec, setting an `<img>`'s `src` always queues its `load`/`error`
dispatch as a **later task**, never synchronously within the script turn
that set it — so an `error` listener attached immediately after insertion
(which `watchImages` already does) can never miss the real event, cached or
not. Confirmed this directly too: a garbage `data:` URL image reports
`complete: false` synchronously every time, and its `error` event still
fires reliably moments later. So the "catch it instantly" shortcut was
solving a problem that didn't exist, while causing the one that did.
`watchImages` now does nothing but attach the `error` listener — no
`complete`/`naturalWidth` check anywhere, synchronous or deferred.

Verified with a live CDP test against a **55-block, 25-subheading seeded
book** (closer to real-book scale than the earlier small test books) — real
generation, 2 images, High image frequency, through the actual AI dock UI —
run 4 times, zero broken placeholders every time. Synced to
`dist-portable/Rextbooks/static/js/block.js`.

---

**Follow-up — the first fix (`waitForBlockImages`) below was incomplete.** User hard-refreshed,
regenerated, and still saw a broken placeholder (one of two images in the
same section; the other rendered fine) — same signature as before (caption
is alt text, not a "Photo by X" attribution, confirming it's the client-side
placeholder swap, not a genuinely unresolved image). The first fix only
addressed `ai-dock.js`'s own redundant `onRevise`+`onDone` double-render; it
did nothing about the *real* remaining destroyer: `store.setContent()`
(called from `onDone`) always triggers `store`'s `emit()`, which `main.js`'s
`store.subscribe` callback turns into `tree.js`'s `renderTree()` — and
`renderTree` does an unconditional `container.innerHTML = ""` + full rebuild
on *every* store change (this is documented, intentional architecture, see
CLAUDE.md — "full re-render on every store change... simpler than
diffing"). So immediately after `onRevise` renders the resolved image and
its `<img>` starts loading, `onDone`'s `store.setContent()` tears down and
recreates that exact block (and its `<img>`) again via `renderTree`,
regardless of the first fix — confirmed with a `MutationObserver`-
instrumented live CDP test showing a destroy+recreate pair a few ms after
the image's first insertion.

Rather than touching `tree.js`'s render strategy (deliberately simple,
touching it risks the rest of the app), added a scoped wait in `ai-dock.js`:
a new `waitForBlockImages(sectionId, timeoutMs = 4000)` finds that section's
current `<img>` elements and returns a promise that resolves once every one
has fired `load` or `error` (or the 4s cap elapses, so one hung request
can't stall saving indefinitely). Both `onDone` handlers (`run()` and the
bulk-generate `streamOnce()`) now `await` it *before* calling
`store.setContent()`. This doesn't prevent `renderTree`'s teardown — it just
guarantees the teardown always happens *after* the browser has already
resolved that URL, so the recreated `<img>` is a fast, correct cache hit
instead of a fresh in-flight request getting interrupted. Verified with 5
consecutive live CDP runs through the real AI dock UI (1–2 images each,
High image frequency) — all landed at `complete: true` with a real
`naturalWidth` and zero `.fig-placeholder` elements. Synced to
`dist-portable/Rextbooks/static/js/ai-dock.js`.

---

**Fixed: images showing as broken placeholders right after content
generation.** User reported (with a screenshot) that a resolved image —
valid src, valid caption — rendered as a broken-image placeholder box
immediately after generation, "for all images." Extensive backend testing
(image search/resolve/save/serve, `rendering.render_markdown` on the exact
resolved markdown, a full real SSE `/api/ai/generate` run, the live
`/render` HTTP endpoint) all produced correct output — ruled out anything
server-side. Root cause was client-side, in `static/js/block.js`'s
`watchImages()`: after a fresh `<img>` element is inserted, it synchronously
checks `img.complete && img.naturalWidth === 0` to catch already-known-bad
cached images, and swaps in a permanent placeholder (`replaceBrokenImg`) if
so — a one-way swap with no retry. Two things could make that synchronous
check false-positive on a perfectly good, still-loading image:

1. `static/js/ai-dock.js`'s `onRevise` and `onDone` handlers both called
   `renderSection(sectionId, full)` with (in the image-resolution case)
   identical text moments apart — destroying and recreating the `<img>`
   element a second time right as its first load was starting.
2. Independently, `main.js`'s `store.subscribe` callback calls
   `renderTree(state)` on *every* state change, so `store.setContent()`
   (called from `onDone`) triggers its own additional re-render/recreation
   of the block regardless of (1).

Confirmed via a `MutationObserver`-instrumented live CDP test (real
generation through the actual AI dock UI, `BOOKS_DIR` pointed at an isolated
test dir) that the image `<img>` element was being destroyed and recreated
2–3 times within ~100ms of first insertion.

Fix (two parts, both low-risk):
- `ai-dock.js` (`run()` and `streamOnce()`): track `lastRendered`, the text
  `onRevise` last rendered; `onDone` now only calls `renderSection` again if
  `full !== lastRendered`, eliminating the redundant explicit re-render.
  This is safe even if `stripUnresolvedPlaceholders` changes `full` in
  `onDone` — the comparison still catches genuine differences and re-renders
  then.
- `block.js` (`watchImages`): the `error` listener is still attached
  synchronously (always reliable), but the "already complete and broken"
  check is now deferred one `requestAnimationFrame` tick (`img.isConnected`
  guarded), giving the browser a chance to settle a freshly-(re)inserted
  image's true load state before it's judged — closes the remaining race
  from the unavoidable `renderTree` re-render in (2) above without weakening
  real-failure detection at all (a genuinely dead image still gets caught,
  just one frame later).

Verified with a live CDP test driving the real AI-dock UI end-to-end
(select subheading → fill prompt → enable images → Generate → poll status →
inspect final DOM): image ends at `complete: true, naturalWidth: 1280`, zero
`.fig-placeholder` elements, and the mutation log shows the churn reduced
from 3 insertion cycles to 1 clean insertion + 1 harmless already-connected
recreate (down from what would have been up to 3 destroy/recreate cycles
pre-fix). Synced to `dist-portable/Rextbooks/static/js/{ai-dock,block}.js`.
Static-JS-only change — no server restart needed, just a browser reload
(`SEND_FILE_MAX_AGE_DEFAULT = 0` already forces revalidation).

---

## 2026-09-26

**08:06 SAST** — A large batch of features requested together:

- **"Whole book" context select** — `store.selectAllContext()` + a new
  "📖 Whole book" button next to "＋ Add context" adds every node in the
  book as context in one click (still excludes whatever's actually being
  generated, same as ticking manually would).
- **Pages export: "Diagrams as images"** toggle — rasterizes Mermaid
  diagrams (reusing `epub._rasterize_all_mermaid` as-is) instead of leaving
  them as live ```mermaid``` fences, for Obsidian HTML-export plugins whose
  live-diagram rendering overflows. Implemented via one whole-book headless-
  Chrome render pass (`pages._rasterize_book_mermaid`), then correlating the
  resulting rasterized images to each section's own fences *by position* —
  both traversals visit the same filtered node set in the same left-to-
  right, depth-first order, so the Nth diagram found rendering the book
  is always the Nth ```mermaid``` fence encountered walking the tree.
- **Settings: "Blurb"** — the "A textbook on {topic}." line under the title
  on export covers/TOC notes is now a configurable global template
  (`config.get_blurb_template`/`set_blurb_template`, defaulting to the
  original text) with a Reset button, replacing the hardcoded string in
  all five places it appeared (`export.py` ×2, `epub.py` ×2, `pages.py`).
- **Settings: "Textbook title"** — editable per-book title field, updates
  the book itself (`store.setBookTitle`) and the topbar book-picker's label
  immediately (`book-picker.updateCurrentTitle`), without a full book-list
  refetch.
- **PDF: "Page numbers"** toggle — a footer number on every page except the
  cover, and each contents-page entry gets its own page number backfilled
  at the right margin, aligned to that entry's own line. The hard part:
  finding *where* each contents-page entry actually sits — solved with
  pypdf's `extract_text(visitor_text=...)`, composing the text-drawing
  operation's `cm`/`tm` matrices (pypdf hands them back un-composed) to get
  real page-space coordinates, matched against the outline-derived "first
  page" for each chapter/major-heading title (same title set the running-
  header feature already classifies). While building this, found and fixed
  a real pre-existing bug: the running-header stamper's page-by-page
  `writer.add_page()` loop silently drops the PDF's own outline/bookmarks
  (confirmed empirically: 6 entries → 0) — every running-header export has
  been quietly destroying the PDF's navigation pane the whole time it's
  existed. Fixed by switching both stampers to `writer.append(reader)`,
  which preserves it (confirmed: 6 → 6), so bookmarks now survive
  regardless of which optional stamps are turned on, and the two features
  compose safely in either order.
- **Export dialog decluttered** — Author, Diagrams as images, Lite export,
  Number headings, and Page numbers moved into a collapsible "Advanced"
  disclosure (same pattern as the AI dock's own Advanced section), each
  still only shown when relevant to the selected format. The Author field
  doubles as a shortcut to the same global Settings value — editing it here
  saves back to Settings before the export downloads.

Verified: the page-numbers feature end-to-end with a real multi-chapter
book (screenshot-confirmed the contents page's numbers exactly match where
each chapter/major heading actually starts, footer numbers sequential,
outline intact in all three toggle combinations); the Pages
diagrams-as-images correlation directly; Settings title-rename updating
both the store and the book-picker label live; and every Advanced field's
per-format visibility in a real browser. Synced to the portable build and
restarted the production server.

**Deferred (discussion only, no code):** the user asked about eventually
letting DeepSeek write cross-chapter hyperlinks (Obsidian-style
`[[#heading]]`) and whether links could stay valid automatically if a
heading's title changes later — answered in conversation, not implemented.

---

## 2026-09-25 (continued)

**10:11 SAST** — Fixed two related image-placeholder bugs, both reported by
the user with screenshots of raw internal syntax leaking into rendered
content:

1. **Unresolved ` ```image-search ` request blocks shown raw to the
   reader.** These fenced blocks are an internal signal the model emits
   (only when "Use images" is on) for the server to resolve into a real
   photo after the stream finishes (`images.resolve_image_placeholders`);
   traced the resolution code path in full and found it structurally sound
   (every match is always replaced with either a real image or an empty
   string, never left raw) — so the likely cause is either a crash outside
   the per-placeholder guard, or the model echoing a stray unresolved block
   it saw in picked "extra context" from an earlier, differently-configured
   generation. Rather than chase one specific trigger, added a
   defense-in-depth fix that closes the gap regardless of cause: a new
   `rendering.strip_unresolved_image_placeholders` (mirroring
   `images._PLACEHOLDER_RE`) now runs inside `render_markdown` itself
   (covering the live preview, PDF, and EPUB — all three already routed
   through it), plus in `export.book_to_markdown` and `pages.py` (the two
   consumers that pass raw Markdown straight through without ever calling
   `render_markdown`). Also added the equivalent regex client-side in
   `ai-dock.js`, applied to the generated text right before
   `store.setContent` in both the single- and bulk-generation paths, so a
   stray placeholder can no longer even be *saved* into a book's content
   going forward, not just hidden at render/export time.
2. **A broken/placeholder image's caption left orphaned below it,
   disconnected.** Root cause: `rendering.py`'s `render_markdown` ran the
   "swap a broken image for a dashed-box placeholder" pass
   (`_IMG_TAG`/`_fix_image`) *before* the "wrap an image+caption paragraph
   into one `<figure>`" pass (`_IMG_ONLY_P`/`_wrap_image_figure`) — once an
   `<img>` tag was replaced with a `<figure class="fig-placeholder">`, the
   `<p><img>...<em>caption</em></p>` pattern the second pass looks for no
   longer matched (no `<img>` left inside the `<p>`), leaving the caption
   as a disconnected floating paragraph below the placeholder box instead
   of attached to it. Fixed by reordering the two passes — wrap first, fix
   second — so a broken image's placeholder now nests inside the same
   `<figure class="img-figure">` as its caption, exactly like a working
   image does.

Verified both via direct Python calls (`rendering.render_markdown`,
`export.book_to_markdown`, `pages.book_to_pages`), a Node-based test of the
client-side strip regex, the live `/render` endpoint through the restarted
production server, and a real-browser screenshot of the fixed
placeholder+caption grouping (visually matches the intended "grouped, not
orphaned" result) — plus a regression check confirming a normal working
image+caption pair still renders exactly as before. Synced to the portable
build and confirmed importable there too.

---

## 2026-09-25

**09:54 SAST** — Investigated a reported "stuck prompt" bug in the AI dock
(clearing the prompt box and asking for something different still produced
the same result) — audited `ai-dock.js`'s `promptDirty`/`refreshPrompt`
logic and `api.js`'s `streamGenerate` fetch call; found no caching/memoization
bug (every generation reads the prompt box live at click-time and POSTs a
fresh, never-cached request). Likely explanation reported back to the user:
the **Reset** button (tooltip: "Restore the default prompt") does exactly
that — restores the same deterministic auto-template for a given
target/mode, which is indistinguishable from "stuck" if interpreted as a
plain clear button; separately, output style can legitimately stay
consistent with sibling sections because of the book-outline-context
feature (2026-09-19) and picked Extra Context, both of which explicitly
instruct the model to stay stylistically consistent with the rest of the
book. No code change made for this part — reported findings instead of
guessing at a fix for a bug that didn't reproduce in the code.

Added three small AI-dock usability improvements (`ai-dock.js`, `main.js`,
`templates/index.html`, `style.css`):
- **"Clear all"** for the Extra Context chip row — previously only
  per-chip removal existed; now a link appears alongside the "N blocks ·
  ~Nk chars" hint (only when context is picked) that calls the
  already-existing `store.clearContext()`.
- **"Clear"** for the Bulk-generate queue — same idea, empties the queue
  (`store.clearBulk()`) without touching the book itself.
- **"🗑 Delete"** for the Bulk-generate queue — a new `deleteBulkSelection`
  in `ai-dock.js` that deletes every currently-queued block (and its
  subtree) from the book, confirming first with a singular/plural-aware
  message, distinct from "Clear" (which only empties the picker, never
  touches the tree). Reuses the existing `store.removeNode`, one call per
  queued id.

Verified all three via a real browser (CDP): picking 2 context blocks then
clicking "Clear all" empties the chip row and hides it; picking 2 bulk
blocks then "Clear" empties the queue while leaving both nodes in the tree;
picking 2 bulk blocks then "Delete" (confirm dialog intercepted and
accepted) removes both from the tree and empties the queue, while a
sibling not in the selection is left untouched; separately confirmed
declining the confirm dialog leaves both the node and the queue exactly as
they were.

## 2026-09-20

**13:45 SAST** — Added an optional **"Number headings" toggle** to the Pages
export (`pages.py`, `app.py`'s `_parse_numbered`, and the matching checkbox
in the Export dialog): prefixes every note's title *and* filename/foldername
with its outline position — "1", "1-1", "1-2", "2-1"... — using a hyphen
rather than the conventional dot, since a "." in a filename is a real risk
on some filesystems/tools. This exists because a static host (GitHub Pages
via an Obsidian export, specifically) generally loses the outline's actual
ordering and falls back to sorting notes alphabetically; a numeric prefix
makes that fallback sort land correctly instead of scrambled. Numbers are
zero-padded to whatever width each level actually needs (e.g. "01".."12"
for 12 siblings) — caught and fixed this myself before shipping, since a
bare "1".."12" sorts "10" before "2" alphabetically, which would have
silently reintroduced the exact ordering bug the feature exists to fix.
Verified against both a small book (stays unpadded: "1", "2") and a
12-chapter book (pads to "01".."12", confirmed alphabetical-sort order
matches outline order) on both the dev server and the portable build.

**13:20 SAST** — Added a **"Pages" export mode**: a new `pages.py` module
producing a `.zip` of Markdown notes mirroring the book's outline, shaped
for dropping straight into an Obsidian vault. Each container level (a
heading, or a subheading with its own nested subheadings) becomes a folder
with a same-named overview note; each leaf subheading becomes one note
holding its section's content. Notes link to each other via full-vault-path
Obsidian wikilinks (`[[Chapter 1/Some Subheading|Some Subheading]]`, not
bare titles) so two subheadings anywhere in the book can share a title
without colliding; images are copied into one shared `assets/` folder at
the book's root and referenced via `![[filename]]` embeds, matching
Obsidian's filename-based link resolution (confirmed against the user's own
vault/plugin setup) so no relative-path math is needed regardless of
nesting depth. Mermaid code fences pass through completely untouched —
Obsidian renders them natively, so unlike the EPUB path this needs no
headless-browser rasterization step at all. Reuses `epub._AssetBag` for
image fetching/dedup, `export.filter_book_nodes` for the existing "Content
to include" picker, and `compress.shrink_image_bytes` for the existing Lite
toggle (now offered for Pages too). Wired up as a new "Pages" button in the
Export dialog's format selector (`app.py`'s `_parse_lite`/`_parse_exclude`
threaded through a new `/api/books/<id>/export.pages` route;
`static/js/api.js`, `static/js/export-panel.js`, `templates/index.html`).
Verified: folder/file structure, wikilink correctness, image embed syntax,
mermaid passthrough, sibling title-collision handling, special-character
title sanitization, the exclude-content picker, and Lite-mode image
compression (text identical, only the image bytes differ) — via a test
book built specifically to exercise all of those at once, run against both
the main dev server and the portable build.

**12:23 SAST** — Added `CLAUDE.md` (architecture/workflow guide for future
Claude Code sessions in this repo) and this `Change_Log.md`, populated with
the history below. Later the same day, added a standing policy section to
`CLAUDE.md` instructing future sessions to keep this file updated
unprompted for every change (including reverted ones), for continuity
across context compaction.

---

## 2026-09-19 (afternoon/evening)

- **Lite export toggle for PDF/EPUB.** New `compress.py` module (pure
  Pillow, no external binaries): `shrink_image_bytes` resizes+re-encodes an
  already-fetched image in place for EPUB embedding, `compress_pdf_images`
  post-processes a finished PDF's already-embedded raster images via
  `pypdf`. Wired through `export.book_to_pdf(..., lite=...)` and
  `epub.book_to_epub(..., lite=...)`, a new `lite` query param in
  `app.py`'s export routes, and a "📦 Lite export" checkbox in the Export
  dialog (`templates/index.html`, `static/js/export-panel.js`,
  `static/js/api.js`). EPUB's Mermaid-diagram rasterization also drops from
  2x to 1.3x scale and PNG-optimizes when Lite is on. Verified ~62–68% size
  reduction on a mixed test book (photo + tall image + diagram) with page
  count, running headers, and the tall-image overflow fix all unaffected
  between default and Lite output.
- **Static-file caching fix.** `app.py`: `SEND_FILE_MAX_AGE_DEFAULT = 0`.
  Root cause of an earlier debugging dead-end — Flask's default static-file
  caching could let a browser keep serving a stale JS/CSS file across an
  *ordinary* reload for a long time after it changed on disk, previously
  requiring a hard refresh (or not helping at all if the browser's cache
  logic didn't revalidate). Discovered mid-investigation of the fullscreen
  editor toolbar bug below.
- **Fullscreen Markdown editor: header collapsing to a sliver in Preview
  view.** Root cause: `.b-edit-head` (the toolbar) had no explicit
  `flex-shrink`, so as a flex item next to a much-taller rendered preview
  pane in Preview mode, flexbox's proportional shrink distribution squeezed
  it down toward zero height. Fixed with `flex-shrink: 0` in
  `static/css/style.css` so the toolbar always holds its natural height;
  the preview pane (which already scrolls internally) absorbs the
  difference instead.
- **Fullscreen Markdown editor: toolbar rendering above the box, cut off.**
  Root cause: entering fullscreen reparents the editor to `<body>`, so
  `.b-edit-head`'s `position: sticky` (added for the sticky-toolbar feature
  below) resolved against the viewport instead of the fixed-position editor
  box, which sits 4vh down from the true page top. Fixed by disabling
  sticky specifically in fullscreen (`static/css/style.css`) — unneeded
  there anyway, since the flex-column layout already keeps the toolbar
  permanently visible.
- **Sticky Markdown toolbar + adjustable fullscreen split + view modes.**
  `static/js/block.js` / `static/css/style.css`: the editor's top bar and
  formatting toolbar now stay pinned while scrolling a long section, in
  both normal and fullscreen editing (`.b-edit-head`, `position: sticky`).
  In fullscreen, the existing drag handle between editor/preview now
  actually works (previously disabled there), resizing the split as a
  remembered percentage; a new **Split / Raw / Preview** segmented toggle
  lets the editor or the rendered preview take the full height instead.
- **Book-structure context for generation.** `app.py` (`_book_outline`,
  `_titled_id`) / `prompts.py`: every "content"/"subheadings" generation
  now includes a titles-only outline of the *entire* book, with the node
  being written and any manually-picked extra context flagged in place —
  so the model can see which chapter it's in and what's around it, not
  just the direct ancestor breadcrumb it already had.
- **Bulk-generate: select a parent to select all its children.**
  `static/js/store.js` (`isBulkContainer`, `toggleBulkChildren`) /
  `static/js/tree.js` / `static/js/block.js`: ticking a heading (or a
  subheading whose children are further subheadings) in the bulk-generate
  picker now ticks every one of its children in one click instead of
  requiring each to be ticked by hand — still constrained to one level, one
  kind. A subheading that already holds its own content still ticks
  itself, so bulk-*regenerating* several already-written sections keeps
  working. Added a matching indeterminate checkbox state.
- **Export bug: "Content to include" could silently export nothing.**
  `static/js/export-panel.js`: the exclude-list builder was including a
  partially-selected *ancestor's* id whenever only some of its descendants
  were checked; the backend prunes a listed id's entire subtree, so ticking
  just one deep subheading under an otherwise-unticked chapter produced a
  cover-page-and-empty-TOC PDF/EPUB with no content at all. Fixed by only
  excluding a node when its whole subtree has zero included descendants.

## 2026-09-17

- **PDF running headers.** `export.py` (`_major_heading_titles`,
  `_running_headers`, `_stamp_running_headers`): a post-processing pass —
  Chrome doesn't support CSS running headers in `--print-to-pdf` — that
  reads the generated PDF's own bookmark outline via `pypdf`, matches it
  against the book's real chapter/major-heading titles (filtering out the
  cover/TOC's incidental headings), and draws `"Chapter — Subheading"` into
  each page's existing top margin with `reportlab`. New dependencies:
  `pypdf`, `reportlab` (added to `requirements.txt`). While building this,
  found and fixed a real `pdfgen.py` bug: plain `--headless` (old headless
  mode) never populates a PDF's bookmark outline regardless of
  `--generate-pdf-document-outline` — switched the PDF-export Chrome
  invocation to `--headless=new`.
- **Image overflow across PDF pages, second attempt.** `export.py`:
  `break-inside: avoid` alone can't stop a page break inside an image
  that's taller than a full printable page — added `max-height: 200mm` to
  the print CSS's `img` rule so an image always shrinks to fit one page,
  making the break-avoidance hint actually effective. (A same-day earlier
  attempt had only added the `break-inside: avoid` figure-wrapping, which
  turned out to be necessary but not sufficient.)
- **PDF export timeout guardrails.** `config.py`
  (`PDF_RENDER_TIMEOUT`), `pdfgen.py` (`_run_with_retry` — one automatic
  retry with a fresh temp profile dir for every headless-Chrome subprocess
  call), `app.py` (`export_pdf`/`export_epub` now catch
  `subprocess.TimeoutExpired` specifically and return an actionable 504
  instead of a raw traceback).
- **Prevent DeepSeek reusing the same image twice in one book.**
  `images.py`: used image URLs are recorded per-book in a sidecar file
  (`books/<id>.usedimages.json`, kept separate from the book's own JSON so
  the browser's autosave can't clobber it mid-request) and filtered out of
  future search results. `store.py`: clean up the sidecar file on book
  delete.
- **TOC indentation fix** — nested subheadings weren't indenting under
  their parent in the exported table of contents.
- **Force a page break before every major heading** (level-1 and level-2
  headings) so a new chapter/major section always starts cleanly on a new
  PDF page.
- All of the above were also synced into `dist-portable/Rextbooks/` (the
  hand-maintained portable-build copy) and verified there separately.
