# Published book skin — static sample

A design prototype for the "Publish to GitHub Pages" workflow: static,
interactive HTML books that keep Rextbooks' look and feel (glass panels, custom
book picker, collapsible outline tree) without the AI assistant, with each
book's export colour palette baked in as its own skin.

## View it

The generated site is in `site/`:

- **Library:** `site/index.html`
- **The Mind as a Machine** (`popular` skin): `site/books/the-mind-as-a-machine/index.html`
- **Business Management** (`exclusive` skin): `site/books/business-management/index.html`
- **Herbs and Healing** (`midnight` dark skin): `site/books/herbs-and-healing/index.html`

Open `site/index.html` directly, or serve the folder:

```powershell
.venv\Scripts\python.exe -m http.server 5098 --directory experiments\publish-sample\site
```

Then open <http://127.0.0.1:5098/>.

## What it demonstrates

- Same topbar + custom **book picker**; choosing another book loads its page and
  switches the entire colour skin with it.
- Same **collapsible outline** tree (chevrons, expand/collapse-all) as the app;
  the AI pane is gone, so the reader takes the remaining width.
- Reading pane with scroll-spy highlight, breadcrumb, reading progress, and
  smooth links from the outline to each section.
- Full enrichment styling: callouts, structured `stats`/`steps`/`compare`
  blocks, images with credit captions, tables, math, and Mermaid diagrams themed
  from the book's skin (Vega-Lite support is included in `publish.js` too).
- Click a diagram/image to open the figure lightbox.
- Mobile layout: outline becomes a drawer opened by the `☰` button.
- Three different skins from the existing `palettes.py` registry:
  `popular` (light mint/teal), `exclusive` (warm terracotta/cream), and
  `midnight` (dark navy).

Each book page inlines its palette as CSS variables at the top of `<head>`, so
the skin is **baked at publish time** — no runtime palette lookup and no risk
of an old book changing when a palette is edited later. `site/books.json` is the
publish manifest (slug, title, palette key/roles, counts, path); the library page
and book-picker options are generated from it.

Only partial excerpts of real books are included so the sample stays small
(~1.9 MB total); the generated page structure is the same for a full book.

## Rebuild

From the repo root:

```powershell
.venv\Scripts\python.exe experiments\publish-sample\build.py
```

`build.py` uses the app's own `rendering.render_markdown` for content, resizes/
copies the selected local images, and writes `site/`. The shared published-book
skin now lives in `static/publish/publish.css` and `static/publish/publish.js`
(also used by the production publisher); edit those for skin changes, or
`SAMPLE_BOOKS` in `build.py` to pick other chapters/blocks.
