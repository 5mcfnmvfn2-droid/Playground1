"""CLI dispatcher: `python -m ktm_scraper <command> [opts]`."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from .config import DEFAULT_REQUEST_DELAY_S, cache_paths
from .discover import load_urls
from .export import export
from .scrape import load_records


def _add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--out", type=Path, default=Path("out"), help="Cache directory (default: ./out)")
    parser.add_argument("--headful", action="store_true", help="Show the browser (debugging)")
    parser.add_argument(
        "--delay",
        type=float,
        default=DEFAULT_REQUEST_DELAY_S,
        help=f"Seconds between requests (default: {DEFAULT_REQUEST_DELAY_S})",
    )
    parser.add_argument("--limit", type=int, default=None, help="Cap on number of models processed")
    parser.add_argument("-v", "--verbose", action="store_true")


def _setup_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    # Playwright is noisy at INFO.
    logging.getLogger("playwright").setLevel(logging.WARNING)


def cmd_discover(args: argparse.Namespace) -> int:
    from .browser import session
    from .discover import discover

    paths = cache_paths(args.out)
    with session(headful=args.headful, delay_s=args.delay) as browser:
        discover(paths["urls_json"], browser, limit=args.limit)
    return 0


def cmd_scrape(args: argparse.Namespace) -> int:
    from .browser import session
    from .scrape import scrape

    paths = cache_paths(args.out)
    urls = load_urls(paths["urls_json"])
    with session(headful=args.headful, delay_s=args.delay) as browser:
        scrape(
            urls,
            paths["raw_dir"],
            paths["data_dir"],
            browser,
            force=args.force,
            limit=args.limit,
        )
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    paths = cache_paths(args.out)
    records = load_records(paths["data_dir"])
    if not records:
        print(f"No cached records under {paths['data_dir']}; run `scrape` first.", file=sys.stderr)
        return 1
    export(records, args.output)
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    from .browser import session
    from .discover import discover
    from .scrape import scrape

    paths = cache_paths(args.out)
    with session(headful=args.headful, delay_s=args.delay) as browser:
        urls = discover(paths["urls_json"], browser, limit=args.limit)
        scrape(
            urls,
            paths["raw_dir"],
            paths["data_dir"],
            browser,
            force=args.force,
            limit=args.limit,
        )
    records = load_records(paths["data_dir"])
    export(records, args.output)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ktm_scraper", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_discover = sub.add_parser("discover", help="Crawl ktm.com/en-gb to collect every model URL.")
    _add_common(p_discover)
    p_discover.set_defaults(func=cmd_discover)

    p_scrape = sub.add_parser("scrape", help="Render each model URL and parse it.")
    _add_common(p_scrape)
    p_scrape.add_argument("--force", action="store_true", help="Re-fetch even if cached.")
    p_scrape.set_defaults(func=cmd_scrape)

    p_export = sub.add_parser("export", help="Combine cached JSON into one Excel workbook.")
    _add_common(p_export)
    p_export.add_argument(
        "--output", "-o", type=Path, default=Path("ktm-uk-models.xlsx"), help="Output .xlsx path."
    )
    p_export.set_defaults(func=cmd_export)

    p_run = sub.add_parser("run", help="Run discover → scrape → export end-to-end.")
    _add_common(p_run)
    p_run.add_argument("--force", action="store_true", help="Re-fetch even if cached.")
    p_run.add_argument(
        "--output", "-o", type=Path, default=Path("ktm-uk-models.xlsx"), help="Output .xlsx path."
    )
    p_run.set_defaults(func=cmd_run)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    _setup_logging(args.verbose)
    return args.func(args)
