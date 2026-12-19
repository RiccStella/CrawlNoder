# CrawlNoder

A local Python sitemap generator and internal link checker. Enter a domain in your browser or terminal to build a `sitemap.xml`, explore the links between pages and find the source of each broken link. CrawlNoder works even if the site has no sitemap.

![CrawlNoder showing five sections of a sample site, with a searchable list of pages ranked by incoming links](docs/link-map.png)

## Quick start

Install Python 3.10 or newer, download or clone this repository and open a terminal in its folder.

**macOS or Linux**

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python crawlnoder.py --web
```

**Windows PowerShell**

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe crawlnoder.py --web
```

A browser tab opens on `127.0.0.1`. If it doesn't open, follow the address printed in the terminal. Choose **Explore a sample report** to try the offline example, or enter a domain you have permission to crawl.

Keep the terminal open during a crawl. Press **Ctrl+C** to stop the local app. To reopen it later, run the last command again in the same environment. On macOS, you can also double-click `CrawlNoder.command` after setup.

![CrawlNoder's local browser form with a website address field and crawl settings](docs/start.png)

## Run from the terminal

Use a bare domain for HTTPS or supply a full HTTP or HTTPS URL. Running without arguments prompts for a site.

```sh
python crawlnoder.py example.com
python crawlnoder.py https://example.com/docs/ --links-only --max-pages 100
python crawlnoder.py --demo
```

The second command starts at `/docs/`. The crawler can follow internal links beyond that path.

| Option | Default | Effect |
| --- | --- | --- |
| `--web` | Off | Open the local browser interface. |
| `--demo` | Off | Run the crawler against the built-in example without network access. |
| `--max-pages N` | 2,500 | Limit page visits to between 1 and 50,000. |
| `--max-depth N` | 7 | Limit link hops from the start page or a sitemap seed. |
| `--links-only` | Off | Skip published sitemaps and follow links only. |
| `--keep-query` | Off | Preserve query strings. This can multiply the number of URLs. |
| `--include-subdomains` | Off | Include subdomains in link analysis. The XML output stays on one origin. |
| `--delay SECONDS` | 0.15 | Minimum interval between requests. |
| `-o PATH` | `reports/` | Use an empty output directory or create a dated subfolder in a nonempty one. |

## Read the report

Each run has its own folder under `reports/` by default. Open `site_link_graph_dashboard.html` directly in a browser, even after stopping Python. Keep the neighboring files with it for downloads.

- **Link map** opens in **Context**. It hides menu, header, footer and sidebar links to destinations linked from at least 60% of crawled pages. Links in page content stay visible. **All links** restores the full graph. **Sections** groups paths by their first segment. The map shows up to 400 nodes. The data exports retain all recorded links.
- **Global** shows destinations linked from every crawled page (100%). **Semi-global** includes destinations linked from at least 60% of crawled pages, including all Global destinations. Both require at least two source pages. Each source counts once per destination. These filters leave the XML unchanged.
- **Map controls** offer explanations on hover or keyboard focus. Select a page to inspect its links or double-click a URL node to open it. **Play** animates the layout and **Pause** freezes it. Use **Reset layout** beside Play or Pause to stop motion and restore every node’s starting position, the original zoom and the center of the selected view. **Fit** centers the current arrangement.
- **Sitemap comparison** separates URLs missing from the published sitemap, URLs found only in the sitemap and URLs in both. The comparison uses the start URL plus the actual targets of internal HTML links. A sitemap entry alone never counts as a link. Check the crawl notes before treating a page as orphaned. If no published sitemap was readable, comparison is unavailable.
- **Broken links** lists HTTP errors and failed requests with their referring pages and final URLs. Search by URL, referring page or status. A timeout or a 403 can be temporary. Blocked and unchecked URLs are reported separately.
- **Exports** contains the XML sitemap, `broken_links.csv` with one row per source and failed URL, `sitemap_comparison.csv`, graph and status JSON files, and the full, contextual and repeated-link CSV files.

## What goes into sitemap.xml?

CrawlNoder starts at the URL you enter. By default it also checks `robots.txt` and common sitemap locations, including nested indexes and gzip files. It follows HTML links breadth-first before using the remaining page budget for sitemap entries it hasn't visited. It checks additional discovered link targets beyond the depth or page limit, up to a further `--max-pages` status checks.

The [XML sitemap](https://www.sitemaps.org/protocol.html) contains unique final URLs of successfully retrieved HTML pages on the starting page's final scheme and host. CrawlNoder omits pages marked `noindex`, pages that declare a different canonical URL, and unverified or failed URLs. It preserves trailing slashes and drops fragments. If no pages qualify, the report explains why there is no XML download. Review the file before [publishing a sitemap](https://developers.google.com/search/docs/crawling-indexing/sitemaps/build-sitemap) on your site.

### Scope and privacy

- The Python process makes requests directly from your computer. The interface listens only on loopback. No hosted crawler, extension, analytics service or external graph CDN is needed. A live crawl still contacts the site being inspected.
- Only run this tool locally. Do not expose the browser app as a public crawling service. Generated files can contain sensitive paths and query strings. Keep them private and review them before sharing.
- The default scope includes the starting hostname and its bare or `www` counterpart. Other domains and common asset types are skipped. The crawler reads static HTML and does not execute page JavaScript or log in.
- CrawlNoder checks `robots.txt` using Python's robot parser. Responses are limited to 8 MiB and discovery to 100 sitemap files. Limits, inaccessible pages and JavaScript-only links can leave gaps.
- The generator writes one XML file. For large sites, stay within the [sitemap size limits](https://www.sitemaps.org/protocol.html) of 50,000 URLs and 50 MiB.

## Development

```sh
python -m unittest discover -v
```

The tests use an in-memory example and a temporary site on loopback. They make no requests to public websites. The crawler lives in `crawler.py`, the exports in `reports.py` and the HTML, CSS and JavaScript in `report/`.

## License

[MIT](LICENSE). Interactive reports embed [vis-network](https://github.com/visjs/vis-network) from the installed PyVis package, with its own copyright and license notice.
