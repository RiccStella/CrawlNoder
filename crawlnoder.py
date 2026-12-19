"""CrawlNoder command-line entry point."""

import argparse
import math
from pathlib import Path

from crawler import CrawlConfig, Crawler
from reports import output_folder, write_reports


def main():
    parser = argparse.ArgumentParser(description="Build an XML sitemap and explore internal links.")
    parser.add_argument("site", nargs="?", help="Domain or full URL (defaults to HTTPS)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--web", action="store_true", help="Open the local browser app")
    mode.add_argument("--demo", action="store_true", help="Generate a sample report offline")
    parser.add_argument(
        "-o", "--output", type=Path, help="Output directory (default: reports/<site>-<time>)"
    )
    parser.add_argument("--max-pages", type=int, default=2500)
    parser.add_argument("--max-depth", type=int, default=7)
    parser.add_argument("--delay", type=float, default=0.15, help="Seconds between requests")
    parser.add_argument(
        "--links-only", action="store_true", help="Skip sitemap discovery and comparison"
    )
    parser.add_argument(
        "--keep-query", action="store_true", help="Treat query strings as distinct URLs"
    )
    parser.add_argument("--include-subdomains", action="store_true", help="Also audit subdomains")
    args = parser.parse_args()
    if args.site and (args.demo or args.web):
        parser.error("Use either a site URL, --demo or --web.")
    if args.web:
        from local_app import serve

        serve()
        return
    if (
        not 1 <= args.max_pages <= 50000
        or args.max_depth < 0
        or not math.isfinite(args.delay)
        or args.delay < 0
    ):
        parser.error("Use 1–50000 pages, a nonnegative depth and a nonnegative delay.")
    try:
        if args.demo:
            from demo import DemoCrawler

            crawler = DemoCrawler()
        else:
            site = args.site or input("Domain or starting URL: ")
            crawler = Crawler(
                CrawlConfig(
                    site,
                    max_pages=args.max_pages,
                    max_depth=args.max_depth,
                    delay=args.delay,
                    use_sitemaps=not args.links_only,
                    keep_query=args.keep_query,
                    include_subdomains=args.include_subdomains,
                )
            )
        for message in crawler.run():
            print(message, flush=True)
        result = crawler.result
        folder = output_folder(result.start, args.output)
        dashboard = write_reports(result, folder, demo=args.demo)
    except (ValueError, OSError, EOFError) as exc:
        parser.exit(1, f"Could not complete crawl. {exc}\n")
    print(
        f"{len(result.visited)} crawled · {len(result.edges)} links · {len(result.broken)} failed"
    )
    if result.sources:
        print(
            f"{len(result.found - result.listed)} missing from sitemap · {len(result.listed - result.found)} sitemap only"
        )
    else:
        print(f"Published sitemap: {result.sitemap_state}")
    for warning in sorted(result.warnings):
        print(f"Note: {warning}")
    if result.eligible:
        print(f"XML ({len(result.eligible)} URLs): {(folder / 'sitemap.xml').resolve()}")
    print(f"Report: {dashboard.resolve().as_uri()}")


if __name__ == "__main__":
    main()
