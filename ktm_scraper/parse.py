"""Parse a rendered KTM model page into a `ModelRecord`.

We cannot rely on KTM keeping any one selector stable, so each field has
multiple extraction strategies and falls back gracefully. The strategies are
ordered cheapest-first (JSON-LD, meta tags) before resorting to DOM scraping.

If a field comes out empty against a real page, inspect the cached HTML at
`out/raw/<category>/<slug>.html` and add a new strategy here.
"""

from __future__ import annotations

import json
import logging
import re
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup, Tag

from .models import ModelRecord

log = logging.getLogger(__name__)


# --- helpers ----------------------------------------------------------------

_WHITESPACE = re.compile(r"\s+")
_KEY_NORMALISE = re.compile(r"[^a-z0-9]+")


def _clean(text: str | None) -> str:
    if not text:
        return ""
    return _WHITESPACE.sub(" ", text).strip()


def _snake(label: str) -> str:
    label = label.lower().strip()
    label = _KEY_NORMALISE.sub("_", label).strip("_")
    return label


def _absolute(url: str | None, base: str) -> str:
    if not url:
        return ""
    url = url.strip()
    if url.startswith("data:"):
        return ""
    return urljoin(base, url)


# --- JSON-LD ----------------------------------------------------------------


def _jsonld_blocks(soup: BeautifulSoup) -> list[dict]:
    out: list[dict] = []
    for tag in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw = tag.string or tag.get_text() or ""
        if not raw.strip():
            continue
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if isinstance(data, list):
            out.extend(d for d in data if isinstance(d, dict))
        elif isinstance(data, dict):
            # Some sites wrap in @graph.
            if isinstance(data.get("@graph"), list):
                out.extend(d for d in data["@graph"] if isinstance(d, dict))
            else:
                out.append(data)
    return out


def _from_jsonld(record: ModelRecord, soup: BeautifulSoup, base_url: str) -> None:
    for block in _jsonld_blocks(soup):
        t = block.get("@type")
        types = t if isinstance(t, list) else [t]
        if any(x in {"Product", "Vehicle", "Motorcycle"} for x in types if x):
            record.name = record.name or _clean(block.get("name"))
            record.description = record.description or _clean(block.get("description"))
            cat = block.get("category")
            if isinstance(cat, str):
                record.category = record.category or _clean(cat)
            offers = block.get("offers")
            if isinstance(offers, dict):
                price = offers.get("price")
                cur = offers.get("priceCurrency", "")
                if price:
                    record.price = record.price or f"{price} {cur}".strip()
            img = block.get("image")
            if isinstance(img, str):
                record.images.append(_absolute(img, base_url))
            elif isinstance(img, list):
                for u in img:
                    if isinstance(u, str):
                        record.images.append(_absolute(u, base_url))


# --- meta tags --------------------------------------------------------------


def _from_meta(record: ModelRecord, soup: BeautifulSoup, base_url: str) -> None:
    def meta(prop: str) -> str:
        tag = soup.find("meta", attrs={"property": prop}) or soup.find(
            "meta", attrs={"name": prop}
        )
        return _clean(tag.get("content")) if isinstance(tag, Tag) else ""

    record.name = record.name or meta("og:title") or meta("twitter:title")
    record.description = record.description or meta("og:description") or meta("description")
    og_image = meta("og:image")
    if og_image:
        record.images.append(_absolute(og_image, base_url))


# --- headings / breadcrumbs -------------------------------------------------


def _from_headings(record: ModelRecord, soup: BeautifulSoup) -> None:
    if not record.name:
        h1 = soup.find("h1")
        if h1:
            record.name = _clean(h1.get_text())

    # Year is often part of the title or a model badge: "1390 SUPER DUKE R 2025".
    if not record.model_year and record.name:
        m = re.search(r"(20\d{2})", record.name)
        if m:
            record.model_year = m.group(1)

    # Breadcrumb-like nav: <nav>…<a>Travel</a> › <a>1390 Super Adventure</a>…
    if not record.category:
        for nav in soup.find_all(["nav", "ol", "ul"]):
            classes = " ".join(nav.get("class") or []).lower()
            if "breadcrumb" not in classes and "breadcrumb" not in (nav.get("aria-label") or "").lower():
                continue
            crumbs = [_clean(a.get_text()) for a in nav.find_all("a")]
            crumbs = [c for c in crumbs if c]
            if crumbs:
                record.category = crumbs[-1] if len(crumbs) == 1 else crumbs[-2]
                if len(crumbs) >= 1:
                    record.sub_category = crumbs[-1]
                break


# --- specs ------------------------------------------------------------------


def _from_specs(record: ModelRecord, soup: BeautifulSoup) -> None:
    """Pull every key/value row from the model's spec section.

    We try three shapes in order:
      1. <table> with <th>/<td> pairs.
      2. <dl> with <dt>/<dd> pairs.
      3. Generic two-column rows: any container whose direct children alternate
         a label-ish element and a value-ish element. KTM frequently uses
         <div class="...row..."><div>Label</div><div>Value</div></div>.
    """

    # 1) tables
    for table in soup.find_all("table"):
        for row in table.find_all("tr"):
            cells = row.find_all(["th", "td"])
            if len(cells) >= 2:
                key = _snake(_clean(cells[0].get_text()))
                val = _clean(cells[1].get_text())
                if key and val and key not in record.specs:
                    record.specs[key] = val

    # 2) definition lists
    for dl in soup.find_all("dl"):
        dts = dl.find_all("dt")
        dds = dl.find_all("dd")
        for dt, dd in zip(dts, dds):
            key = _snake(_clean(dt.get_text()))
            val = _clean(dd.get_text())
            if key and val and key not in record.specs:
                record.specs[key] = val

    # 3) two-column rows. Heuristic: a parent whose visible children are
    # exactly two text-bearing nodes, where the first looks like a label
    # (short, no digits-only) and the second has a value.
    for container in soup.select("[class*='spec'], [class*='tech'], [class*='datasheet']"):
        for row in container.find_all(recursive=True):
            kids = [c for c in row.find_all(recursive=False) if isinstance(c, Tag)]
            if len(kids) != 2:
                continue
            label = _clean(kids[0].get_text())
            value = _clean(kids[1].get_text())
            if not label or not value or label == value:
                continue
            if len(label) > 60:
                continue
            key = _snake(label)
            if key and key not in record.specs:
                record.specs[key] = value


# --- features ---------------------------------------------------------------


def _from_features(record: ModelRecord, soup: BeautifulSoup) -> None:
    """KTM model pages typically have either a 'Highlights' bullet list or a
    grid of feature cards (each with a heading + short blurb)."""

    seen: set[str] = set()

    # bullet lists inside obvious feature/highlight containers
    for container in soup.select(
        "[class*='highlight'], [class*='feature'], [class*='usp'], [class*='benefit']"
    ):
        for li in container.find_all("li"):
            text = _clean(li.get_text())
            if text and text not in seen and 3 <= len(text) <= 400:
                record.features.append(text)
                seen.add(text)

    # feature cards: heading + paragraph
    if not record.features:
        for card in soup.select("[class*='feature'], [class*='card']"):
            heading = card.find(["h2", "h3", "h4"])
            if not heading:
                continue
            title = _clean(heading.get_text())
            body = _clean(card.get_text()).replace(title, "", 1).strip()
            blob = f"{title}: {body}" if body else title
            if blob and blob not in seen and 3 <= len(blob) <= 600:
                record.features.append(blob)
                seen.add(blob)


# --- images -----------------------------------------------------------------

_IMAGE_EXT = re.compile(r"\.(jpe?g|png|webp|avif)(?:\?|$)", re.IGNORECASE)


def _from_images(record: ModelRecord, soup: BeautifulSoup, base_url: str) -> None:
    """Collect every image referenced from <img>, <source>, and inline
    background-image styles. URLs are resolved against the page URL.
    Existing images (e.g. og:image already collected) are preserved in order
    and de-duplicated."""

    seen: set[str] = set(record.images)
    ordered = list(record.images)

    def _add(url: str) -> None:
        absu = _absolute(url, base_url)
        if not absu or absu in seen:
            return
        if not _IMAGE_EXT.search(absu):
            return
        ordered.append(absu)
        seen.add(absu)

    for img in soup.find_all("img"):
        for attr in ("src", "data-src", "data-lazy-src", "data-original"):
            val = img.get(attr)
            if val:
                _add(val)
        srcset = img.get("srcset") or img.get("data-srcset")
        if srcset:
            # take the highest-resolution candidate (last entry per spec, but
            # we just add them all and let dedupe sort it)
            for part in srcset.split(","):
                url = part.strip().split(" ")[0]
                _add(url)

    for src in soup.find_all("source"):
        srcset = src.get("srcset") or src.get("data-srcset")
        if srcset:
            for part in srcset.split(","):
                _add(part.strip().split(" ")[0])

    for el in soup.find_all(style=True):
        m = re.search(r"url\((['\"]?)(.*?)\1\)", el.get("style", ""))
        if m:
            _add(m.group(2))

    record.images = ordered


# --- price ------------------------------------------------------------------

_PRICE = re.compile(r"£\s?[\d,]+(?:\.\d{2})?")


def _from_price(record: ModelRecord, soup: BeautifulSoup) -> None:
    if record.price:
        return
    text = soup.get_text(" ", strip=True)
    m = _PRICE.search(text)
    if m:
        record.price = m.group(0).replace(" ", "")


# --- entry point ------------------------------------------------------------


def parse_model(html: str, url: str, *, category_hint: str = "") -> ModelRecord:
    soup = BeautifulSoup(html, "lxml")
    rec = ModelRecord(url=url, category=category_hint)
    _from_jsonld(rec, soup, base_url=url)
    _from_meta(rec, soup, base_url=url)
    _from_headings(rec, soup)
    _from_specs(rec, soup)
    _from_features(rec, soup)
    _from_images(rec, soup, base_url=url)
    _from_price(rec, soup)

    # Path-based category fallback: /en-gb/<category>/<slug>.html
    if not rec.category:
        parts = [p for p in urlparse(url).path.split("/") if p]
        if len(parts) >= 3 and parts[0] == "en-gb":
            rec.category = parts[1].replace("-", " ").title()

    return rec
