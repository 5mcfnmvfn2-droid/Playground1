# Architecture

The tool is deliberately split into three phases that read and write only
through the filesystem. Each phase is independently runnable, resumable, and
cheap to iterate on.

```
   seeds            urls.json           out/raw/**.html         out/data/**.json
     │                 ▲                      │                      ▲
     ▼                 │                      ▼                      │
┌──────────┐      ┌──────────┐           ┌──────────┐           ┌──────────┐
│ discover │ ───▶ │  store   │ ─── ──▶  │  scrape  │ ──── ──▶ │  store   │
└──────────┘                             └──────────┘           └──────────┘
                                              │                      │
                                              │  parse_model()       │
                                              ▼                      ▼
                                         ModelRecord            ┌──────────┐
                                                                │  export  │
                                                                └──────────┘
                                                                     │
                                                                     ▼
                                                          ktm-uk-models.xlsx
```

## Why three phases?

KTM's HTML structure isn't documented and the parser will need tweaks as you
iterate. Splitting the pipeline means:

- You re-render pages once (slow, network-bound) and re-parse them many times (fast, local).
- You can change selectors in `parse.py`, re-run `scrape` (which sees the cached HTML and only re-parses), and immediately re-export — without hitting KTM again.
- A failure in one phase doesn't lose work from the others.

## Phase 1 — discover (`ktm_scraper/discover.py`)

BFS crawl starting from `SEED_URLS` (homepage + `/motorcycles/`). Each
rendered page is scanned for links, partitioned into:

- **Model URLs** (`/en-gb/<cat>/<slug>.html`, depth ≥ 1, not in exclusion list) — collected.
- **Category URLs** (path under `/en-gb/`, no `.html`, not in exclusion list) — added to the BFS queue.
- Everything else — dropped.

URLs are normalised (scheme + host + path; query strings and fragments
stripped) and de-duplicated. Output: `out/urls.json` with one entry per model:

```json
[{"url": "https://www.ktm.com/en-gb/travel/1390-super-adventure-s.html",
  "category": "travel"}]
```

The `category` field here is a *hint* derived from the URL path. The parse
phase prefers the page's own breadcrumb / JSON-LD value when available.

## Phase 2 — scrape (`ktm_scraper/scrape.py` + `ktm_scraper/parse.py`)

For each entry in `urls.json`:

1. Skip if `out/data/<cat>/<slug>.json` already exists (unless `--force`).
2. Render the page in Chromium via `BrowserSession.fetch_html()`:
   - waits for `domcontentloaded`, then best-effort `networkidle`
   - dismisses the OneTrust cookie banner if present
   - clicks every `[aria-expanded=false]` and closed `<details>` so the spec accordion is in the DOM
3. Save raw HTML to `out/raw/<cat>/<slug>.html` (preserved for debugging).
4. Run `parse_model(html, url)` to produce a `ModelRecord`.
5. Save the record to `out/data/<cat>/<slug>.json`.

Failures retry with exponential backoff (tenacity, max 3 attempts). A URL
that ultimately fails is logged and skipped — partial output is fine.

## Phase 3 — export (`ktm_scraper/export.py`)

No network. Reads every `out/data/**.json`, builds a `ModelRecord` per file,
then:

1. **Schema pass:** computes the union of every spec key seen, plus the max
   feature count and max image count across all records.
2. **Write pass:** emits one row per record. Cells for keys a record doesn't
   have come out blank.

Result: `ktm-uk-models.xlsx` with one sheet (`Models`). See [Output Schema](Output-Schema.md).

## On-disk layout

```
out/
├── urls.json
├── raw/
│   └── <category>/
│       └── <slug>.html         # rendered HTML, exactly as Chromium serialised it
└── data/
    └── <category>/
        └── <slug>.json         # ModelRecord serialised
```

`<category>` mirrors the URL path; `<slug>` is the page's filename without
`.html`. Safe characters only — `_SAFE = re.compile(r"[^a-zA-Z0-9._-]+")`.

## Module map

| Module           | Responsibility                                         |
| ---------------- | ------------------------------------------------------ |
| `__main__.py`    | `python -m ktm_scraper` entry point                    |
| `cli.py`         | Argparse subcommands; lazy-imports Playwright          |
| `config.py`      | URLs, exclusion lists, defaults, cache-path helper     |
| `models.py`      | `ModelRecord` dataclass + JSON round-trip              |
| `browser.py`     | Playwright lifecycle, cookie banner, accordion expand  |
| `discover.py`    | BFS crawl, URL classification, `urls.json` writer      |
| `parse.py`       | Layered field extraction (JSON-LD → meta → DOM)        |
| `scrape.py`      | Per-URL fetch + parse + cache, retry policy            |
| `export.py`      | Schema union, openpyxl workbook writer                 |

`browser.py` is imported lazily so `export` and `--help` work without
Playwright installed.
