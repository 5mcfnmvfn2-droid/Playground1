# Configuration

There are two places things are configured: CLI flags (per-run) and
`ktm_scraper/config.py` (durable defaults). No environment variables.

## CLI flags

### Common flags (every subcommand)

| Flag          | Default     | Effect                                              |
| ------------- | ----------- | --------------------------------------------------- |
| `--out DIR`   | `out`       | Where `urls.json`, raw HTML, and parsed JSON live.  |
| `--headful`   | off         | Show the Chromium window (debugging).               |
| `--delay S`   | `1.5`       | Seconds between requests. Lower = ruder.            |
| `--limit N`   | unlimited   | Stop after N items. Cheap for iteration.            |
| `-v`, `--verbose` | off     | DEBUG logging (Playwright stays at WARNING).        |

### `discover`

No extra flags. Walks `SEED_URLS`, persists `<out>/urls.json`.

### `scrape`

| Flag        | Effect                                                            |
| ----------- | ----------------------------------------------------------------- |
| `--force`   | Re-render even if `<out>/data/<cat>/<slug>.json` already exists.  |

### `export`

| Flag               | Default                  | Effect                                  |
| ------------------ | ------------------------ | --------------------------------------- |
| `--output`, `-o`   | `ktm-uk-models.xlsx`     | Path to write the workbook to.          |

### `run`

Combines all three. Accepts `--force` (forwarded to scrape) and `--output`
(forwarded to export).

## Durable defaults — `ktm_scraper/config.py`

| Constant                  | Default                                                       | Notes                                  |
| ------------------------- | ------------------------------------------------------------- | -------------------------------------- |
| `BASE_URL`                | `https://www.ktm.com`                                         |                                        |
| `LOCALE_PATH`             | `/en-gb/`                                                     | Change to scrape a different locale.   |
| `SEED_URLS`               | homepage + `/motorcycles/`                                    | BFS roots for discover.                |
| `MODEL_URL_INCLUDES`      | `("/en-gb/",)`                                                | Substrings that must be in a model URL. |
| `MODEL_URL_EXCLUDES`      | dealer/accessor/parts/clothing/news/event/service/finance/contact/legal/privacy/cookie/sitemap/search/login/register/configurator/compare/wishlist/cart | Path substrings that disqualify a URL. |
| `DEFAULT_REQUEST_DELAY_S` | `1.5`                                                         | CLI default for `--delay`.             |
| `DEFAULT_NAV_TIMEOUT_MS`  | `45_000`                                                      | Per-page navigation cap.               |
| `DEFAULT_USER_AGENT`      | a current Chrome on macOS                                     | Used by Playwright context.            |

### Scraping a different locale

Two changes:

```python
# config.py
LOCALE_PATH = "/en-de/"
LOCALE_URL  = BASE_URL + LOCALE_PATH
SEED_URLS = (LOCALE_URL, LOCALE_URL + "motorcycles/")
```

The price regex in `parse.py` (`£\s?[\d,]+(?:\.\d{2})?`) won't match euros —
add a strategy or update the regex.

### Adjusting the politeness floor

Defaults are 1 page concurrently with 1.5 s between requests. If you have
explicit permission to crawl harder, lower `--delay`. Don't add concurrency
without first verifying KTM's TOS allows it; the browser session is single
context by design.

### Cache layout

`config.cache_paths(root)` returns the canonical paths:

```python
{"root":     root,
 "urls_json": root / "urls.json",
 "raw_dir":   root / "raw",
 "data_dir":  root / "data"}
```

Edit the helper if you want a different on-disk shape (e.g. flat directory,
SQLite cache).

## Logging

Logging config is in `cli.py::_setup_logging`. INFO by default, DEBUG with
`-v`. Playwright's logger is forced to WARNING because it's noisy.

To see what the parser is doing on a single page, the cleanest pattern is
to instrument `parse_model` directly with `print` calls or a temporary
`log.debug` — don't add a verbose flag to the parser, it's small enough
that targeted prints win.

## Retry policy

`scrape._fetch_with_retry` is decorated with tenacity:

```python
stop_after_attempt(3)
wait_exponential(multiplier=2, min=2, max=20)
```

So a failing URL is retried at +2s, +4s, then given up on. Adjust in
`scrape.py` if you're seeing transient failures hammer a particular page.
