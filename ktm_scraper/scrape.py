"""Scrape phase: render every URL from `urls.json`, parse it, and cache the
result on disk so the export phase (and re-runs) don't have to refetch."""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlparse

from tenacity import RetryError, retry, stop_after_attempt, wait_exponential
from tqdm import tqdm

if TYPE_CHECKING:
    from .browser import BrowserSession

from .models import ModelRecord
from .parse import parse_model

log = logging.getLogger(__name__)

_SAFE = re.compile(r"[^a-zA-Z0-9._-]+")


def _slug_for(url: str) -> tuple[str, str]:
    """Return (category_dir, file_stem) used for cache paths.

    Mirror the URL structure so files are easy to find: a model at
    /en-gb/travel/1390-super-adventure-s.html maps to
    travel/1390-super-adventure-s.
    """
    path = urlparse(url).path
    parts = [p for p in path.split("/") if p]
    # parts[0] == "en-gb"
    if len(parts) >= 3:
        category = _SAFE.sub("-", parts[1]).strip("-")
        stem = parts[-1]
        if stem.endswith(".html"):
            stem = stem[:-5]
        stem = _SAFE.sub("-", stem).strip("-")
    else:
        category = "uncategorised"
        stem = _SAFE.sub("-", path).strip("-") or "page"
    return category, stem


def _paths_for(url: str, raw_dir: Path, data_dir: Path) -> tuple[Path, Path]:
    cat, stem = _slug_for(url)
    return raw_dir / cat / f"{stem}.html", data_dir / cat / f"{stem}.json"


def scrape(
    urls: list[dict],
    raw_dir: Path,
    data_dir: Path,
    browser: "BrowserSession",
    *,
    force: bool = False,
    limit: int | None = None,
) -> list[ModelRecord]:
    if limit:
        urls = urls[:limit]

    records: list[ModelRecord] = []
    for entry in tqdm(urls, desc="scrape", unit="model"):
        url = entry["url"]
        category_hint = entry.get("category", "")
        raw_path, data_path = _paths_for(url, raw_dir, data_dir)

        if data_path.exists() and not force:
            try:
                records.append(ModelRecord.from_dict(json.loads(data_path.read_text("utf-8"))))
                continue
            except Exception as e:
                log.warning("cached %s unreadable, refetching: %s", data_path, e)

        try:
            html = _fetch_with_retry(browser, url)
        except RetryError as e:
            log.error("scrape: gave up on %s: %s", url, e)
            continue
        except Exception as e:
            log.error("scrape: error on %s: %s", url, e)
            continue

        raw_path.parent.mkdir(parents=True, exist_ok=True)
        raw_path.write_text(html, encoding="utf-8")

        record = parse_model(html, url, category_hint=category_hint)
        data_path.parent.mkdir(parents=True, exist_ok=True)
        data_path.write_text(json.dumps(record.to_dict(), indent=2, ensure_ascii=False), "utf-8")
        records.append(record)

    return records


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=2, min=2, max=20))
def _fetch_with_retry(browser: "BrowserSession", url: str) -> str:
    return browser.fetch_html(url)


def load_records(data_dir: Path) -> list[ModelRecord]:
    """Read every JSON cache file under `data_dir` into ModelRecord objects."""
    out: list[ModelRecord] = []
    for path in sorted(data_dir.rglob("*.json")):
        try:
            out.append(ModelRecord.from_dict(json.loads(path.read_text("utf-8"))))
        except Exception as e:
            log.warning("skipping %s: %s", path, e)
    return out
