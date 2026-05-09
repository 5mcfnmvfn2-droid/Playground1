"""Discover phase: find every model URL on ktm.com/en-gb.

Strategy:
  1. Render each seed page (homepage, /motorcycles/) and harvest every
     in-locale link.
  2. Filter to URLs that look like model pages (`.html` under `/en-gb/`,
     not in the exclusion list).
  3. For any link that looks like a *category* landing (no trailing `.html`),
     render it too and harvest from there.
  4. De-duplicate, sort, persist to `out/urls.json`.

Returns a list of dicts: `{"url": ..., "category": ...}` — `category` is the
first path segment after `/en-gb/` and is only a hint; the parse phase will
read the page's own breadcrumbs / metadata for the authoritative value.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

if TYPE_CHECKING:
    from .browser import BrowserSession

from .config import (
    BASE_URL,
    LOCALE_PATH,
    MODEL_URL_EXCLUDES,
    MODEL_URL_INCLUDES,
    SEED_URLS,
)

log = logging.getLogger(__name__)


def _normalise(href: str, base: str) -> str | None:
    if not href:
        return None
    href = href.strip()
    if href.startswith(("mailto:", "tel:", "javascript:", "#")):
        return None
    absolute = urljoin(base, href)
    parsed = urlparse(absolute)
    if parsed.scheme not in ("http", "https"):
        return None
    if parsed.netloc and "ktm.com" not in parsed.netloc:
        return None
    # Strip query strings + fragments — model pages are canonical without them.
    return f"{parsed.scheme}://{parsed.netloc}{parsed.path}"


def _looks_like_model(url: str) -> bool:
    path = urlparse(url).path
    if not all(inc in path for inc in MODEL_URL_INCLUDES):
        return False
    if any(exc in path for exc in MODEL_URL_EXCLUDES):
        return False
    if not path.endswith(".html"):
        return False
    # /en-gb/foo.html is not a model — model pages live at depth >= 2 below
    # the locale (i.e. /en-gb/<category>/<slug>.html minimum).
    depth = path[len(LOCALE_PATH):].count("/")
    return depth >= 1


def _looks_like_category(url: str) -> bool:
    path = urlparse(url).path
    if not path.startswith(LOCALE_PATH):
        return False
    if any(exc in path for exc in MODEL_URL_EXCLUDES):
        return False
    if path.endswith(".html"):
        return False
    # A category page lives one level under the locale, e.g. /en-gb/travel/.
    rel = path[len(LOCALE_PATH):].strip("/")
    return rel.count("/") in (0, 1) and bool(rel)


def _category_of(url: str) -> str:
    rel = urlparse(url).path[len(LOCALE_PATH):].strip("/")
    return rel.split("/")[0] if rel else ""


def _harvest(html: str, base: str) -> set[str]:
    soup = BeautifulSoup(html, "lxml")
    out: set[str] = set()
    for a in soup.find_all("a", href=True):
        norm = _normalise(a["href"], base)
        if norm:
            out.add(norm)
    return out


def discover(out_path: Path, browser: "BrowserSession", *, limit: int | None = None) -> list[dict]:
    seen_pages: set[str] = set()
    queue: list[str] = list(SEED_URLS)
    model_urls: set[str] = set()

    while queue:
        url = queue.pop(0)
        if url in seen_pages:
            continue
        seen_pages.add(url)
        try:
            html = browser.fetch_html(url)
        except Exception as e:
            log.warning("discover: failed to fetch %s: %s", url, e)
            continue
        links = _harvest(html, base=url)
        for link in links:
            if _looks_like_model(link):
                model_urls.add(link)
            elif _looks_like_category(link) and link not in seen_pages:
                queue.append(link)
        log.info("discover: %s → %d links (cumulative models: %d)", url, len(links), len(model_urls))
        if limit and len(model_urls) >= limit:
            break

    records = sorted(
        ({"url": u, "category": _category_of(u)} for u in model_urls),
        key=lambda r: (r["category"], r["url"]),
    )
    if limit:
        records = records[:limit]

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(records, indent=2) + "\n", encoding="utf-8")
    log.info("discover: wrote %d model URLs to %s", len(records), out_path)
    return records


def load_urls(path: Path) -> list[dict]:
    if not path.exists():
        raise FileNotFoundError(
            f"{path} not found. Run `python -m ktm_scraper discover` first."
        )
    return json.loads(path.read_text(encoding="utf-8"))


__all__ = ["discover", "load_urls", "BASE_URL"]
