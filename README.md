# KTM UK Model Scraper

Scrapes every motorcycle model on [ktm.com/en-gb](https://www.ktm.com/en-gb/) and
writes a single Excel workbook where each row is one model and every spec /
feature / image URL is its own column.

## Install

Requires Python 3.10+.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium
```

## Usage

The pipeline has three phases. Each is resumable — re-running skips files that
are already cached on disk.

```bash
# 1. Crawl the site and collect every model URL into out/urls.json
python -m ktm_scraper discover

# 2. Render each model page and save raw HTML + parsed JSON under out/
python -m ktm_scraper scrape

# 3. Roll all per-model JSON into a single Excel workbook
python -m ktm_scraper export --output ktm-uk-models.xlsx
```

Or run all three end-to-end:

```bash
python -m ktm_scraper run --output ktm-uk-models.xlsx
```

### Useful flags

- `--limit N` (discover/scrape) — only process N URLs, handy while iterating
- `--force` (scrape) — re-render pages even if a JSON cache exists
- `--headful` — show the browser window (debugging)
- `--delay 2.0` — seconds between requests (default 1.5, be polite)
- `--out DIR` — change cache directory (default `./out`)

## Output schema

Every model becomes one row. Columns are built from the **union** of fields
seen across all pages, in this order:

1. `url`, `name`, `category`, `sub_category`, `model_year`, `price`, `description`
2. `spec_<key>` — one column per spec sheet entry (e.g. `spec_engine_type`,
   `spec_displacement`). Keys are normalised to lowercase snake_case.
3. `feature_1` … `feature_N` — bullets from the model's feature list.
4. `image_1` … `image_M` — absolute image URLs in DOM order.

Cells are blank when a model doesn't have that field.

## Tuning the parser

KTM's HTML structure isn't documented and they change it occasionally. If
`scrape` runs but the resulting JSON is missing fields, look at the cached raw
HTML alongside it:

```
out/raw/<category>/<slug>.html       # rendered HTML
out/data/<category>/<slug>.json      # what the parser extracted
```

Then edit the selectors in `ktm_scraper/parse.py`. The parser is intentionally
small — every extraction strategy lives in its own function and falls back
gracefully when a selector misses.

## Notes

- Scraping commercial sites may violate their terms of service. Check
  `https://www.ktm.com/robots.txt` and KTM's TOS before running at scale.
- Default settings render one page at a time with a 1.5s delay. Don't crank
  these without a good reason.
- Image URLs are kept absolute (resolved against the page URL).
