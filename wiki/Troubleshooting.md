# Troubleshooting

Field-tested fixes for the things that go wrong.

## Install / startup

### `ModuleNotFoundError: No module named 'playwright'`

You skipped the install step. Run:

```bash
pip install -r requirements.txt
playwright install chromium
```

Note: `pip install playwright` only installs the Python bindings; you also
need `playwright install chromium` to download the browser binary itself.

### `BrowserType.launch: Executable doesn't exist at ...`

The Python bindings are installed but the browser isn't. Run
`playwright install chromium` (or `playwright install` for all browsers).

### `playwright._impl._errors.TargetClosedError` immediately on launch

Usually a sandboxing issue on Linux. Try `--headful` once to confirm
Chromium can launch at all. On servers without `seccomp`, you may need to
add `args=["--no-sandbox"]` to `chromium.launch()` in `browser.py`.

## Crawling

### Discover returns 0 model URLs

The seed pages probably 403'd or returned a bot-challenge page. Verify by
running with `--headful -v`:

```bash
python -m ktm_scraper discover --headful -v --limit 5
```

If you see a Cloudflare/PerimeterX challenge, your IP is being challenged —
try a different network, or step the request rate way down (`--delay 5`).

### Discover returns way too many URLs

Likely an exclusion miss. Inspect the harvested links in `out/urls.json`
and add new substrings to `MODEL_URL_EXCLUDES` in `config.py`.

### Scrape hangs on a particular page

`networkidle` is best-effort but the navigation timeout
(`DEFAULT_NAV_TIMEOUT_MS = 45_000`) will eventually fire. If it's a
specific page that always hangs:

```bash
python -m ktm_scraper scrape --headful -v --limit 1
```

Watch what the page is doing. If it's stuck on a third-party widget, you
can lower the network-idle expectation in `browser.py::fetch_html` (the
DOM is usually loaded long before networkidle).

## Parsing

### A spec/feature/image cell I expect is empty

Standard loop:

1. Open `out/raw/<category>/<slug>.html` and find the value you want.
2. Note the surrounding markup — the tag, classes, position.
3. Edit the matching `_from_*` function in `parse.py`.
4. Delete the affected JSON: `rm out/data/<category>/<slug>.json`.
5. Re-run `python -m ktm_scraper scrape --limit 1` (re-uses the cached HTML).
6. Inspect the new JSON.

See [Parser Internals](Parser-Internals.md) for which function owns which field.

### `name` shows as the page title with extra fluff (`"… | KTM"`)

The `og:title` strategy beat JSON-LD. Either delete the OneTrust-injected
suffix in `_from_meta`, or move the JSON-LD strategy to overwrite (remove
the `record.name or` guard) for `name` specifically.

### Specs are coming through as `spec_1`, `spec_2` instead of named keys

The two-column heuristic in `_from_specs` mis-classified some unrelated
content. Tighten the parent selector — instead of `[class*='spec']`, find
the actual container class on the rendered page and target that.

### Image columns include logos / decorations

Add the noisy URL substrings to a deny-list in `_from_images`. Quick fix:

```python
NOISY = ("/logo", "/icon", "/sprite")
def _add(url):
    absu = _absolute(url, base_url)
    if not absu or absu in seen:
        return
    if any(n in absu.lower() for n in NOISY):
        return
    if not _IMAGE_EXT.search(absu):
        return
    ...
```

### Image columns are sparse — only 1 or 2 images per model

Galleries on KTM are often lazy-loaded. The accordion expander in
`browser.py::_expand_accordions` doesn't scroll the page. Add a simple
scroll-to-bottom step before serialising HTML:

```python
page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
page.wait_for_timeout(500)
```

This forces lazy-loaded `<img>` tags to populate their real `src`.

## Export

### `No records to export — run scrape first.`

There's nothing in `out/data/`. Either you didn't run `scrape`, or every
URL failed. Check the log output for retry exhaustion errors.

### Excel opens with `#####` in numeric-looking columns

Auto-sized column widths cap at 60 characters. Drag the column wider, or
adjust the cap in `_autosize` in `export.py`.

### A spec value contains a literal `#REF!` or other Excel-looking string

Excel is interpreting strings starting with `=`, `+`, `-`, `@` as formulas.
The exporter doesn't currently prefix with `'` to force string mode. If
you hit this in practice, add this to `_row_for`:

```python
def _safe(v: str) -> str:
    return f"'{v}" if v and v[0] in "=+-@" else v
```

and run every cell through it.

### The workbook is huge

Most weight is in image-URL cells. If you don't need them all, slice in
`export.py::_build_schema` to cap `max_images` at e.g. 8.

## Performance

### Scrape is slow

Defaults are 1 page at a time + 1.5 s delay = ~2 s/page. For ~50 models
that's about 2 minutes, which is fine. If you want faster:

- `--delay 0.5` is still polite.
- Adding concurrency means refactoring `BrowserSession` to manage a page
  pool. Don't do this without checking KTM's TOS first.

### Parser is slow

It shouldn't be — it's pure Python on already-loaded HTML. If parsing a
single record takes more than a fraction of a second, profile with
`cProfile`; usually the culprit is a runaway BeautifulSoup `find_all`
without a tag filter.

## State / cleanup

### Reset everything

```bash
rm -rf out/ ktm-uk-models.xlsx
```

### Reset only parsed JSON (keep raw HTML)

```bash
rm -rf out/data/
python -m ktm_scraper scrape   # re-parses from cached HTML
```

This is the right move after editing `parse.py`.

### Reset only one category

```bash
rm -rf out/raw/travel out/data/travel
python -m ktm_scraper scrape
```
