# Quick Start

End-to-end in three commands once dependencies are installed.

## Prerequisites

- Python 3.10 or newer
- ~250 MB free disk for the Chromium browser Playwright will download

## Install

```bash
git clone <this repo>
cd <this repo>
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium
```

## First run (small)

Start with a 3-model dry run so you can sanity-check the parser output before
scraping the whole site.

```bash
python -m ktm_scraper discover --limit 3
python -m ktm_scraper scrape   --limit 3 -v
python -m ktm_scraper export   -o sample.xlsx
```

Then open `sample.xlsx` and check that:

- `name`, `category`, `model_year`, `price` are populated
- `spec_*` columns hold real values (engine type, displacement, etc.)
- `feature_1..N` and `image_1..M` contain the right kind of data
- All `image_*` cells start with `https://`

If any of these are empty, see [Parser Internals](Parser-Internals.md) — the
fix is almost always a selector tweak.

## Full run

```bash
python -m ktm_scraper run -o ktm-uk-models.xlsx
```

This runs all three phases. With ~30–50 models on the UK site and the default
1.5 s delay, allow 2–5 minutes for the scrape phase. Re-running re-uses the
JSON cache under `out/data/`, so a second `export` is instant.

## Refreshing the data

```bash
python -m ktm_scraper scrape --force        # re-render all pages
python -m ktm_scraper export -o latest.xlsx
```

`--force` ignores the JSON cache and re-fetches every URL.

## Refreshing one model

Delete its cached JSON (and optionally HTML) and re-run `scrape`:

```bash
rm out/data/naked-bike/1390-super-duke-r.json
python -m ktm_scraper scrape
```
