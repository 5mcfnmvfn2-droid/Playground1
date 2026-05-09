# Parser Internals

`ktm_scraper/parse.py` is the file you'll edit when KTM changes their HTML
or when you discover a field that isn't being extracted. This page documents
how it's structured so changes are surgical.

## The contract

```python
parse_model(html: str, url: str, *, category_hint: str = "") -> ModelRecord
```

Pure function. No I/O. Given the rendered HTML of a model page and its URL,
return a populated `ModelRecord`. Idempotent — calling it twice on the same
HTML returns equal records.

## Strategy ordering

For every field, the parser tries strategies in this order, cheapest first:

1. **JSON-LD** (`_from_jsonld`) — structured data in `<script type="application/ld+json">`. KTM emits `Motorcycle`/`Product` blocks; this is the most reliable source for `name`, `description`, `category`, `price`, and a base set of `image` URLs.
2. **Meta tags** (`_from_meta`) — `og:title`, `og:description`, `og:image`, `meta[name=description]`.
3. **DOM** — heading text, breadcrumbs, spec tables, feature lists, gallery `<img>` tags, inline styles.
4. **URL fallback** — for `category`, the first path segment after `/en-gb/`.

Each strategy only sets a field if it isn't already populated. So adding a
new strategy at the end is safe — it acts as a fallback. Editing a strategy
high in the chain affects everything downstream.

## Per-field map

| Field          | Strategies (in order)                                                  | Function(s)                |
| -------------- | ---------------------------------------------------------------------- | -------------------------- |
| `name`         | JSON-LD `name` → `og:title` → first `<h1>`                              | `_from_jsonld`, `_from_meta`, `_from_headings` |
| `description`  | JSON-LD `description` → `og:description` → meta description            | `_from_jsonld`, `_from_meta` |
| `category`     | JSON-LD `category` → breadcrumb (penultimate) → URL segment            | `_from_jsonld`, `_from_headings`, fallback in `parse_model` |
| `sub_category` | Last breadcrumb entry                                                  | `_from_headings`           |
| `model_year`   | `20\d\d` substring of `name`                                           | `_from_headings`           |
| `price`        | JSON-LD `offers.price` (+ currency) → `£N,NNN.NN` regex on body text    | `_from_jsonld`, `_from_price` |
| `specs`        | `<table>` → `<dl>` → two-column rows in `class*="spec\|tech\|datasheet"` | `_from_specs`              |
| `features`     | bullet `<li>` in `class*="highlight\|feature\|usp\|benefit"` → card heading+body in `class*="feature\|card"` | `_from_features` |
| `images`       | JSON-LD `image` → `og:image` → `<img>` attrs/srcset → `<source>` → inline `background-image` | `_from_jsonld`, `_from_meta`, `_from_images` |

## Key normalisation

Spec labels are aggressively flattened so case/whitespace/punctuation
variants merge into the same column:

```python
"Engine Type"   → "engine_type"
"engine-type"   → "engine_type"
"Bore × Stroke" → "bore_stroke"
"   POWER  "    → "power"
```

Implementation: lowercase, replace any non-`[a-z0-9]` run with `_`, strip
leading/trailing underscores. See `_snake()` in `parse.py`.

## Image absolutisation

Every image URL goes through `urljoin(page_url, src)` so relative paths
become absolute. `data:` URIs are dropped. URLs without an obvious image
extension (`.jpg/.jpeg/.png/.webp/.avif`, optionally with `?query`) are also
dropped — this filters out tracking pixels and SVG icon sprites.

## When a field is empty

The standard debugging loop:

```bash
# Re-scrape the one model with verbose logging.
rm out/data/<category>/<slug>.json
python -m ktm_scraper scrape --limit 1 -v

# Inspect the cached HTML.
$EDITOR out/raw/<category>/<slug>.html
```

Then in `parse.py`, find the relevant `_from_*` function and add a strategy
or adjust a selector. The parser is intentionally a flat list of small
functions; selectors live as string literals in CSS or as BeautifulSoup
filter calls — no abstraction layer to fight.

After editing, re-run *only* the parse step against the cached HTML by
re-running `scrape` (it re-uses the raw HTML on disk; you don't need
`--force` because the JSON cache miss triggers a re-parse if the JSON has
been deleted, but the HTML cache hit avoids re-fetching). Then re-export.

## Adding a new field

1. Add a typed attribute to `ModelRecord` in `models.py` with a sensible default.
2. Write a `_from_xxx(record, soup, base_url)` function in `parse.py`.
3. Call it from `parse_model()` after `_from_meta` and before fallbacks.
4. Add it to `META_COLUMNS` in `export.py` if it should appear before the spec union.

`ModelRecord.from_dict` uses `.get(...)` for every field so old cached JSON
without the new key still loads (the new field defaults).

## Limits and caps

- Spec labels longer than 60 characters are skipped (heuristic — almost
  always means the row was misclassified as label/value).
- Feature bullets must be 3–400 characters; cards 3–600.
- Image URLs must match `\.(jpe?g|png|webp|avif)(\?|$)` (case-insensitive).

These thresholds are inline literals in `parse.py` — adjust freely.

## Anti-patterns to avoid

- **Don't tighten selectors.** KTM's class names look generated (`s_8c7a4`-style). Prefer attribute selectors (`[class*="spec"]`) over exact-class matches.
- **Don't write per-category branches.** Each model page is templated; a fix that needs `if category == 'travel'` is almost certainly working around a real bug in a generic strategy.
- **Don't lose the raw HTML.** It's the only thing standing between you and a re-fetch when a strategy regresses six months from now.
