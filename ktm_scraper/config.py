"""Static configuration for the scraper.

Values are intentionally module-level constants rather than env vars — this is a
single-purpose tool, not a service. Override by editing this file or by passing
flags to the CLI where applicable.
"""

from __future__ import annotations

from pathlib import Path

BASE_URL = "https://www.ktm.com"
LOCALE_PATH = "/en-gb/"
LOCALE_URL = BASE_URL + LOCALE_PATH

# Pages we crawl during the discover phase to find model links. KTM exposes
# category landing pages under /en-gb/<category>/ and a top-level overview at
# /en-gb/. The discover phase walks both and de-duplicates.
SEED_URLS: tuple[str, ...] = (
    LOCALE_URL,
    LOCALE_URL + "motorcycles/",
)

# A model URL on ktm.com/en-gb looks like:
#   /en-gb/<category>/<slug>.html        (canonical)
#   /en-gb/<category>/<sub>/<slug>.html  (some sub-categories)
# It must end in .html and live under /en-gb/. We also reject obvious
# non-model paths (accessories, dealers, etc.).
MODEL_URL_INCLUDES: tuple[str, ...] = ("/en-gb/",)
MODEL_URL_EXCLUDES: tuple[str, ...] = (
    "/dealer",
    "/accessor",
    "/parts",
    "/clothing",
    "/news",
    "/event",
    "/service",
    "/finance",
    "/contact",
    "/legal",
    "/privacy",
    "/cookie",
    "/sitemap",
    "/search",
    "/login",
    "/register",
    "/configurator",
    "/compare",
    "/wishlist",
    "/cart",
)

# Polite defaults. The CLI exposes overrides.
DEFAULT_REQUEST_DELAY_S = 1.5
DEFAULT_NAV_TIMEOUT_MS = 45_000
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 13_5) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

# On-disk layout under --out (default ./out).
def cache_paths(root: Path) -> dict[str, Path]:
    return {
        "root": root,
        "urls_json": root / "urls.json",
        "raw_dir": root / "raw",
        "data_dir": root / "data",
    }
