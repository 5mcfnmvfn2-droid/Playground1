# KTM UK Model Scraper — Wiki

A small Python tool that crawls [ktm.com/en-gb](https://www.ktm.com/en-gb/),
renders each motorcycle model page in a real browser, and rolls every
model into a single Excel workbook — one row per model, one column per
field, image URLs kept absolute.

## Pages

- **[Quick Start](Quick-Start.md)** — install, run, get an `.xlsx` in ~10 minutes.
- **[Architecture](Architecture.md)** — the three-phase pipeline (discover → scrape → export), data flow, on-disk cache layout.
- **[Configuration](Configuration.md)** — every CLI flag and the constants in `config.py`.
- **[Output Schema](Output-Schema.md)** — column-by-column reference for the workbook the exporter produces.
- **[Parser Internals](Parser-Internals.md)** — how each field is extracted, the order strategies fire in, where to edit when KTM changes their HTML.
- **[Troubleshooting](Troubleshooting.md)** — Playwright install, 403s, empty cells, accordions, encoding.

## At a glance

| Phase    | Reads                | Writes                           | Needs Playwright? |
| -------- | -------------------- | -------------------------------- | ----------------- |
| discover | seed URLs            | `out/urls.json`                  | yes               |
| scrape   | `out/urls.json`      | `out/raw/**.html`, `out/data/**.json` | yes          |
| export   | `out/data/**.json`   | `ktm-uk-models.xlsx`             | no                |

Each phase is resumable. Re-running `scrape` skips models whose JSON is already
on disk; pass `--force` to re-render.

## Status

The pipeline scaffolding, caching, and exporter are verified by an offline
smoke test against synthetic HTML. The parser selectors are educated guesses
against KTM's likely page structure (JSON-LD + spec table + highlights list +
`<img>`/`srcset`); they're designed to be tuned once you've run `scrape`
against the live site. See [Parser Internals](Parser-Internals.md) for where
to edit.

## Caveat

KTM's terms of service likely restrict automated scraping. Check
`https://www.ktm.com/robots.txt` and the site's TOS before running this at
scale. Defaults are deliberately polite (one page at a time, 1.5 s delay).
